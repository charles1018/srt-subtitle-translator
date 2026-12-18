import asyncio
import json
import os
import re
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any, ClassVar, Optional, TypeVar

import pysrt

# 嘗試匯入相依模組
try:
    from srt_translator.core.config import ConfigManager, get_config
except ImportError as e:
    raise ImportError("請先實現 config_manager.py") from e

# 從現有模組匯入必要的類和函數
from srt_translator.core.cache import CacheManager
from srt_translator.core.models import ModelManager
from srt_translator.core.prompt import PromptManager
from srt_translator.file_handling.handler import FileHandler
from srt_translator.translation.client import TranslationClient
from srt_translator.utils.errors import FileError, ModelError, TranslationError
from srt_translator.utils.logging_config import setup_logger

# 使用集中化日誌配置
logger = setup_logger(__name__, "services.log")

_OPENCC_S2TW_CONVERTER: Any = None


def _get_s2tw_converter() -> Any:
    """惰性建立 OpenCC s2twp 轉換器（簡中 → 台灣繁中，含詞彙轉換）。冪等於繁中/非中文輸入。"""
    global _OPENCC_S2TW_CONVERTER
    if _OPENCC_S2TW_CONVERTER is None:
        from opencc import OpenCC

        _OPENCC_S2TW_CONVERTER = OpenCC("s2twp")
    return _OPENCC_S2TW_CONVERTER


# 定義服務類型變數
T = TypeVar("T")


# 服務工廠類 - 統一管理所有服務的創建和訪問
class ServiceFactory:
    """服務工廠類，管理所有服務實例並提供統一的訪問方式"""

    # 儲存所有建立的服務實例
    _instances: ClassVar[dict[str, Any]] = {}

    @classmethod
    def get_translation_service(cls) -> "TranslationService":
        """獲取翻譯服務實例"""
        return cls._get_service_instance(TranslationService)

    @classmethod
    def get_model_service(cls) -> "ModelService":
        """獲取模型服務實例"""
        return cls._get_service_instance(ModelService)

    @classmethod
    def get_cache_service(cls) -> "CacheService":
        """獲取快取服務實例"""
        return cls._get_service_instance(CacheService)

    @classmethod
    def get_file_service(cls) -> "FileService":
        """獲取檔案服務實例"""
        return cls._get_service_instance(FileService)

    @classmethod
    def get_progress_service(cls) -> "ProgressService":
        """獲取進度追蹤服務實例"""
        return cls._get_service_instance(ProgressService)

    @classmethod
    def _get_service_instance(cls, service_class: type[T]) -> T:
        """獲取指定服務類的實例（單例模式）"""
        service_name = service_class.__name__
        if service_name not in cls._instances:
            cls._instances[service_name] = service_class()
        instance = cls._instances[service_name]
        return instance  # type: ignore[no-any-return]

    @classmethod
    def reset_services(cls) -> None:
        """重置所有服務實例（主要用於測試）"""
        for service_name in list(cls._instances.keys()):
            if hasattr(cls._instances[service_name], "cleanup"):
                try:
                    result = cls._instances[service_name].cleanup()
                    # 若 cleanup 是 async method，需要在 event loop 中執行
                    if asyncio.iscoroutine(result):
                        try:
                            loop = asyncio.get_running_loop()
                            # 已在 event loop 中，排程執行但不阻塞
                            cleanup_task = loop.create_task(result)
                            cleanup_task.add_done_callback(lambda _: None)
                        except RuntimeError:
                            # 不在 event loop 中，建立新 loop 同步執行
                            loop = asyncio.new_event_loop()
                            try:
                                loop.run_until_complete(result)
                            finally:
                                loop.close()
                except Exception as e:
                    logger.error(f"清理服務 {service_name} 時發生錯誤: {e!s}")
        cls._instances.clear()


# 翻譯服務 - 處理翻譯相關的功能
class TranslationService:
    """翻譯服務，提供統一的翻譯介面"""

    ASCII_ENGLISH_SOURCE_RATIO_MIN: ClassVar[float] = 0.6
    DEFAULT_MAX_CONTEXT_ITEMS: ClassVar[int] = 3
    MAX_STRUCTURED_BATCH_SIZE: ClassVar[int] = 30

    # 成員變數型別宣告
    prompt_manager: PromptManager | None
    model_service: Optional["ModelService"]
    cache_service: Optional["CacheService"]
    file_service: Optional["FileService"]
    config_manager: ConfigManager
    stats: dict[str, int | float | None]
    key_terms_dict: dict[str, str]

    def __init__(self) -> None:
        """初始化翻譯服務"""
        self.prompt_manager = None
        self.model_service = None
        self.cache_service = None
        self.file_service = None
        self.config_manager = ConfigManager.get_instance("user")

        # 初始化成員
        self._initialize_members()

        # 統計資訊
        self.stats = {
            "total_translations": 0,
            "cached_translations": 0,
            "failed_translations": 0,
            "processing_time": 0.0,
            "start_time": None,
            "end_time": None,
        }
        # 最近一次 translate_subtitle_file 的逐句結果（呼叫端用來分辨部分失敗）
        self.last_file_counts = {"total": 0, "successful": 0, "failed": 0}

        # 專有名詞詞典 (用於統一翻譯)
        self.key_terms_dict = {}

        logger.info("翻譯服務初始化完成")

    def _get_stat_int(self, key: str, default: int = 0) -> int:
        """安全地獲取整數型統計值"""
        val = self.stats.get(key, default)
        if val is None:
            return default
        return int(val)

    def _get_stat_float(self, key: str, default: float = 0.0) -> float:
        """安全地獲取浮點數型統計值"""
        val = self.stats.get(key, default)
        if val is None:
            return default
        return float(val)

    def _incr_stat(self, key: str, amount: int | float = 1) -> None:
        """安全地增加統計值"""
        current = self.stats.get(key, 0)
        if current is None:
            current = 0
        self.stats[key] = current + amount

    def _is_failed_translation_result(self, translation: str) -> bool:
        """判斷翻譯結果是否代表失敗。"""
        return not translation or translation.startswith("[翻譯錯誤")

    def _get_source_text_from_snapshot(self, source_text_snapshot: list[str], subs: list[Any], index: int) -> str:
        """優先從原文快照取得指定索引的原始字幕文字。"""
        if 0 <= index < len(source_text_snapshot):
            return source_text_snapshot[index]
        return str(subs[index].text)

    def _get_context_from_snapshot(
        self,
        source_text_snapshot: list[str],
        subs: list[Any],
        index: int,
        context_window: int,
    ) -> tuple[list[str], int]:
        """使用原文快照建立上下文，避免已翻譯字幕污染後續快取鍵。"""
        total = len(subs)
        ctx_start = max(0, index - context_window)
        ctx_end = min(total, index + context_window + 1)
        if len(source_text_snapshot) == total:
            context_texts = source_text_snapshot[ctx_start:ctx_end]
        else:
            context_texts = [str(s.text) for s in subs[ctx_start:ctx_end]]
        return context_texts, index - ctx_start

    def _get_bool_config_option(self, key: str, default: bool) -> bool:
        """安全地讀取布林設定，測試中的 MagicMock 也會回退到預設值。"""
        value = self.config_manager.get_value(key, default=default)
        return value if isinstance(value, bool) else default

    def _get_int_config_option(self, key: str, default: int, minimum: int = 0, maximum: int | None = None) -> int:
        """安全地讀取整數設定並限制範圍。"""
        value = self.config_manager.get_value(key, default=default)
        if type(value) is not int:
            return default

        clamped = max(minimum, value)
        if maximum is not None:
            clamped = min(clamped, maximum)
        return clamped

    def _get_translation_runtime_settings(self) -> dict[str, bool | int]:
        """讀取本次翻譯流程使用的可配置優化參數。"""
        return {
            "batch_size": self._get_int_config_option(
                "translation.batch_size",
                10,
                minimum=1,
                maximum=self.MAX_STRUCTURED_BATCH_SIZE,
            ),
            "max_context_items": self._get_int_config_option(
                "translation.max_context_items",
                self.DEFAULT_MAX_CONTEXT_ITEMS,
                minimum=0,
                maximum=7,
            ),
            "smart_context_enabled": self._get_bool_config_option("translation.smart_context_enabled", True),
            "compact_prompt_enabled": self._get_bool_config_option("translation.compact_prompt_enabled", True),
            "terminology_enabled": self._get_bool_config_option("translation.terminology_enabled", True),
        }

    @staticmethod
    def _ascii_letter_ratio(text: str) -> float:
        """計算文字中 ASCII 英文字母占所有字母的比例。"""
        letters = [char for char in text if char.isalpha()]
        if not letters:
            return 1.0

        ascii_letters = sum(1 for char in letters if ("a" <= char <= "z") or ("A" <= char <= "Z"))
        return ascii_letters / len(letters)

    @staticmethod
    def _is_english_source_lang(source_lang: str | None) -> bool:
        """判斷來源語言設定是否明確為英文。"""
        normalized = (source_lang or "").strip().lower()
        return normalized in {"英文", "english", "en", "en-us", "en_us", "en-gb", "en_gb"}

    def _allows_english_short_text_heuristics(self, text: str, source_lang: str | None = None) -> bool:
        """判斷是否允許套用英文短句上下文/批次啟發式。"""
        if source_lang and not self._is_english_source_lang(source_lang):
            return False
        return self._ascii_letter_ratio(text) >= self.ASCII_ENGLISH_SOURCE_RATIO_MIN

    def _text_needs_context(self, text: str) -> bool:
        """用保守啟發式判斷句子是否依賴前後文。"""
        stripped = text.strip()
        if not stripped:
            return False
        if "\n" in stripped:
            return True
        if stripped and stripped[0].islower():
            return True

        normalized = stripped.lower()
        leading_linkers = (
            "and",
            "but",
            "so",
            "then",
            "because",
            "if",
            "when",
            "while",
            "before",
            "after",
            "unless",
            "though",
            "since",
            "until",
            "as",
            "also",
            "still",
            "meanwhile",
            "besides",
            "plus",
            "or",
            "nor",
            "yet",
        )
        trailing_linkers = (
            "when",
            "if",
            "because",
            "although",
            "while",
            "before",
            "after",
            "unless",
            "though",
            "since",
            "until",
            "as",
            "where",
            "whereas",
        )
        ambiguous_pronouns = {
            "he",
            "she",
            "it",
            "they",
            "them",
            "this",
            "that",
            "these",
            "those",
            "his",
            "her",
            "hers",
            "their",
            "theirs",
            "its",
            "him",
            "himself",
            "herself",
            "themselves",
            "there",
            "here",
        }

        if re.match(rf"^({'|'.join(leading_linkers)})\b", normalized):
            return True
        if any(normalized.endswith(f" {linker}") for linker in trailing_linkers):
            return True
        if stripped.endswith((",", ";", ":", "-", "—", "–", "...", "…")):
            return True

        word_tokens = re.findall(r"[A-Za-z']+", normalized)
        if ("?" in stripped or "？" in stripped) and 0 < len(word_tokens) <= 4:
            short_question_starters = {
                "do",
                "does",
                "did",
                "is",
                "are",
                "was",
                "were",
                "have",
                "has",
                "had",
                "can",
                "could",
                "would",
                "will",
                "should",
            }
            if any(token in ambiguous_pronouns for token in word_tokens) or word_tokens[0] in short_question_starters:
                return True

        return 0 < len(word_tokens) <= 6 and any(token in ambiguous_pronouns for token in word_tokens)

    def _is_context_free_short_text(self, text: str) -> bool:
        """判斷是否為可安全獨立翻譯的短句。"""
        stripped = text.strip()
        if not stripped:
            return False

        if re.fullmatch(r"[\d\s:./,\-APMapm]+", stripped):
            return True

        compact = re.sub(r"\s+", "", stripped)
        return len(compact) <= 24 and not self._text_needs_context(stripped)

    def _is_batch_safe_short_text(self, text: str, source_lang: str | None = None) -> bool:
        """判斷短句是否適合進入智慧批次，避免短問答與碎片句錯配。"""
        stripped = text.strip()
        if not self._allows_english_short_text_heuristics(stripped, source_lang=source_lang):
            return False

        if not self._is_context_free_short_text(stripped):
            return False

        if any(mark in stripped for mark in ("?", "？", "!", "！")):
            return False

        if re.fullmatch(r"[\d\s:./,\-APMapm]+", stripped):
            return True

        word_tokens = re.findall(r"[A-Za-z']+", stripped.lower())
        if not word_tokens:
            return False

        if len(word_tokens) <= 3:
            if any("'" in token for token in word_tokens):
                return False

            safe_short_starters = {
                "a",
                "an",
                "the",
                "this",
                "that",
                "these",
                "those",
                "my",
                "your",
                "his",
                "her",
                "their",
                "our",
                "its",
                "no",
            }
            return word_tokens[0] in safe_short_starters

        return True

    @staticmethod
    def _uses_question_mood(text: str) -> bool:
        """判斷句子是否為疑問句。"""
        stripped = text.strip()
        return "?" in stripped or "？" in stripped

    @staticmethod
    def _uses_exclamation_mood(text: str) -> bool:
        """判斷句子是否帶驚嘆語氣。"""
        stripped = text.strip()
        return "!" in stripped or "！" in stripped

    def _batch_translation_preserves_sentence_mood(
        self,
        source_texts: list[str],
        translated_texts: list[str],
    ) -> bool:
        """檢查批次翻譯是否保留每一行的基本句型。"""
        if len(source_texts) != len(translated_texts):
            logger.warning(
                "智慧批次翻譯句型對齊檢查失敗，行數不符: expected=%d actual=%d",
                len(source_texts),
                len(translated_texts),
            )
            return False

        mismatched_lines = []
        for index, (source_text, translated_text) in enumerate(zip(source_texts, translated_texts, strict=True)):
            question_mismatch = self._uses_question_mood(source_text) != self._uses_question_mood(translated_text)
            exclamation_mismatch = self._uses_exclamation_mood(source_text) != self._uses_exclamation_mood(
                translated_text
            )
            if question_mismatch or exclamation_mismatch:
                mismatched_lines.append(f"{index + 1}: {source_text[:40]!r} -> {translated_text[:40]!r}")

        if mismatched_lines:
            logger.warning("智慧批次翻譯句型對齊檢查失敗，問題行: %s", mismatched_lines)
            return False
        return True

    def _get_context_window_for_text(
        self,
        text: str,
        runtime_settings: dict[str, bool | int],
        source_lang: str | None = None,
    ) -> int:
        """依句子特徵決定上下文視窗大小。"""
        max_context_items = int(runtime_settings["max_context_items"])
        if max_context_items <= 0 or not text.strip():
            return 0
        if not bool(runtime_settings["smart_context_enabled"]):
            return max_context_items
        if not self._allows_english_short_text_heuristics(text, source_lang=source_lang):
            return max_context_items
        if self._text_needs_context(text):
            return max_context_items
        if self._is_context_free_short_text(text):
            return 0
        return min(1, max_context_items)

    def _count_consecutive_batchable(
        self,
        start_index: int,
        batchable_flags: list[bool],
        max_batch_size: int,
    ) -> int:
        """計算從指定位置開始、可合併為智慧批次的連續字幕數。"""
        length = 0
        cursor = start_index
        while cursor < len(batchable_flags) and batchable_flags[cursor] and length < max_batch_size:
            length += 1
            cursor += 1
        return length

    def _initialize_members(self) -> None:
        """初始化服務成員"""
        try:
            # 取得其他服務實例
            self.model_service = ServiceFactory.get_model_service()
            self.cache_service = ServiceFactory.get_cache_service()
            self.file_service = ServiceFactory.get_file_service()

            # 初始化提示詞管理器
            self.prompt_manager = PromptManager()
        except Exception as e:
            logger.error(f"初始化翻譯服務成員時發生錯誤: {e!s}")
            raise

    async def translate_text(
        self,
        text: str,
        context_texts: list[str],
        llm_type: str,
        model_name: str,
        current_index: int | None = None,
        use_cache: bool = True,
    ) -> str:
        """翻譯單一文本

        參數:
            text: 要翻譯的文本
            context_texts: 上下文文本列表
            llm_type: LLM類型 (如 "llamacpp" 或 "openai")
            model_name: 模型名稱

        回傳:
            翻譯後的文本
        """
        if not text.strip():
            return ""

        # 確保服務已初始化
        if self.cache_service is None or self.model_service is None or self.prompt_manager is None:
            raise TranslationError("翻譯服務尚未完全初始化")

        self._incr_stat("total_translations")

        # 取得當前翻譯風格和提示詞版本（用於快取 key）
        current_style = self.prompt_manager.current_style
        prompt_version = self.prompt_manager.get_prompt_version(llm_type, model_name=model_name)

        effective_context = self.prompt_manager.get_effective_cache_context_texts(
            text, context_texts, llm_type, model_name, current_index=current_index
        )

        # 檢查快取
        if use_cache:
            cached_result = self.cache_service.get_translation(
                text,
                effective_context,
                model_name,
                current_style,
                prompt_version,
                current_index=current_index,
                lookup_source="translation_service_precheck",
            )
            if cached_result:
                cache_rejection_reason = TranslationClient.get_cache_rejection_reason(text, cached_result)
                if cache_rejection_reason is None:
                    self._incr_stat("cached_translations")
                    return cached_result

                logger.info("翻譯服務忽略不合格快取結果 (%s): %s", cache_rejection_reason, text)

        start_time = time.time()

        try:
            # 獲取模型客戶端
            client = await self.model_service.get_translation_client(llm_type)

            # 獲取翻譯提示詞
            self.prompt_manager.get_optimized_message(
                text, context_texts, llm_type, model_name, current_index=current_index
            )

            # 使用客戶端執行翻譯
            if hasattr(client, "translate_with_retry"):
                if use_cache:
                    translation = await client.translate_with_retry(
                        text, context_texts, model_name, current_index=current_index
                    )
                else:
                    translation = await client.translate_with_retry(
                        text, context_texts, model_name, current_index=current_index, use_cache=False
                    )
            else:
                if use_cache:
                    translation = await client.translate_text(
                        text, context_texts, model_name, current_index=current_index
                    )
                else:
                    translation = await client.translate_text(
                        text, context_texts, model_name, current_index=current_index, use_cache=False
                    )

            if translation and translation.startswith("[翻譯錯誤"):
                return translation

            # 翻譯後處理 - 專有名詞統一與移除標點符號
            translation = self._post_process_translation(text, translation)

            # 儲存到快取（包含風格和提示詞版本）
            cache_rejection_reason = TranslationClient.get_cache_rejection_reason(text, translation)
            if use_cache and cache_rejection_reason is None:
                self.cache_service.store_translation(
                    text,
                    translation,
                    effective_context,
                    model_name,
                    current_style,
                    prompt_version,
                    current_index=current_index,
                    lookup_source="translation_service_store",
                )
            elif cache_rejection_reason is not None:
                logger.info("翻譯服務略過儲存不合格翻譯至快取 (%s): %s", cache_rejection_reason, text)

            # 更新統計資料
            end_time = time.time()
            self._incr_stat("processing_time", end_time - start_time)

            return translation

        except Exception as e:
            self._incr_stat("failed_translations")
            logger.error(f"翻譯文本時發生錯誤: {e!s}")
            return f"[翻譯錯誤: {e!s}]"

    async def translate_batch(
        self,
        texts_with_context: list[tuple[str, list[str]]],
        llm_type: str,
        model_name: str,
        concurrent_limit: int = 5,
        current_indices: Sequence[int | None] | None = None,
        use_cache: bool = True,
    ) -> list[str]:
        """批量翻譯多個文本

        參數:
            texts_with_context: 文本和上下文的列表，格式為 [(text, context_texts), ...]
            llm_type: LLM類型 (如 "llamacpp" 或 "openai")
            model_name: 模型名稱
            concurrent_limit: 並行請求限制

        回傳:
            翻譯結果列表
        """
        if not texts_with_context:
            return []

        # 確保服務已初始化
        if self.model_service is None:
            raise ModelError("模型服務尚未初始化")

        results = [""] * len(texts_with_context)

        # 獲取客戶端
        client = await self.model_service.get_translation_client(llm_type)

        # 檢查客戶端是否支持批量翻譯
        if hasattr(client, "translate_batch"):
            # 使用原生批量翻譯功能
            if use_cache:
                batch_results = await client.translate_batch(
                    texts_with_context,
                    model_name,
                    concurrent_limit=concurrent_limit,
                    current_indices=current_indices,
                )
            else:
                batch_results = await client.translate_batch(
                    texts_with_context,
                    model_name,
                    concurrent_limit=concurrent_limit,
                    current_indices=current_indices,
                    use_cache=False,
                )

            # 對每個結果進行後處理
            for i, (text, _) in enumerate(texts_with_context):
                if i < len(batch_results):
                    translation = batch_results[i]
                    if not translation:
                        continue
                    if translation.startswith("[翻譯錯誤"):
                        results[i] = translation
                    else:
                        results[i] = self._post_process_translation(text, translation)
        else:
            # 自行實現批量翻譯
            semaphore = asyncio.Semaphore(concurrent_limit)

            async def process_item(
                idx: int,
                text: str,
                context: list[str],
                current_index: int | None,
            ) -> tuple[int, str]:
                async with semaphore:
                    translation = await self.translate_text(
                        text, context, llm_type, model_name, current_index=current_index, use_cache=use_cache
                    )
                    return idx, translation

            # 建立任務
            tasks = [
                process_item(
                    i,
                    text,
                    context,
                    current_indices[i] if current_indices and i < len(current_indices) else None,
                )
                for i, (text, context) in enumerate(texts_with_context)
            ]

            # 等待所有任務完成
            completed = await asyncio.gather(*tasks, return_exceptions=True)

            # 處理結果
            for result in completed:
                if isinstance(result, Exception):
                    logger.error(f"批量翻譯中的項目發生錯誤: {result!s}")
                    continue

                if isinstance(result, tuple) and len(result) == 2:
                    idx, translation = result
                    results[idx] = translation

        return results

    async def translate_subtitle_file(
        self,
        file_path: str,
        source_lang: str,
        target_lang: str,
        model_name: str,
        parallel_requests: int,
        display_mode: str,
        llm_type: str,
        progress_callback: Callable | None = None,
        complete_callback: Callable | None = None,
        use_structure_text: bool = False,
        use_cache: bool = True,
    ) -> tuple[bool, str]:
        """翻譯字幕檔案

        參數:
            file_path: 字幕檔案路徑
            source_lang: 來源語言
            target_lang: 目標語言
            model_name: 模型名稱
            parallel_requests: 並行請求數
            display_mode: 顯示模式 (如 "雙語對照")
            llm_type: LLM類型 (如 "llamacpp" 或 "openai")
            progress_callback: 進度回調函數
            complete_callback: 完成回調函數

        回傳:
            (成功與否, 輸出路徑或錯誤消息)
        """
        # 確保服務已初始化
        if self.file_service is None:
            raise FileError("檔案服務尚未初始化")

        try:
            # 重置統計資訊
            self.stats["start_time"] = time.time()
            self.stats["total_translations"] = 0
            self.stats["cached_translations"] = 0
            self.stats["failed_translations"] = 0
            self.stats["processing_time"] = 0.0
            self.last_file_counts = {"total": 0, "successful": 0, "failed": 0}

            # 重置專有名詞詞典
            self.key_terms_dict = {}

            # 載入字幕檔案
            encoding = self._get_subtitle_encoding(file_path)
            subs = pysrt.open(file_path, encoding=encoding)
            source_text_snapshot = [str(sub.text) for sub in subs]
            total_subtitles = len(subs)
            successful_count = 0
            failed_count = 0
            last_error = ""

            # 設定進度回調
            progress_service = ServiceFactory.get_progress_service()
            if progress_callback is not None:
                progress_service.register_progress_callback(progress_callback)
            if complete_callback is not None:
                progress_service.register_complete_callback(complete_callback)
            progress_service.set_total(total_subtitles)

            runtime_settings = self._get_translation_runtime_settings()
            structured_batch_size = int(runtime_settings["batch_size"])
            standard_chunk_size = min(20, max(1, parallel_requests) * 2)
            if llm_type == "openai":
                standard_chunk_size = min(5, max(1, parallel_requests))

            context_windows = [
                self._get_context_window_for_text(source_text, runtime_settings, source_lang=source_lang)
                for source_text in source_text_snapshot
            ]
            batchable_flags = [
                bool(source_text_snapshot[idx].strip())
                and llm_type == "openai"
                and structured_batch_size > 1
                and context_windows[idx] == 0
                and self._is_batch_safe_short_text(source_text_snapshot[idx], source_lang=source_lang)
                for idx in range(total_subtitles)
            ]

            cursor = 0
            while cursor < total_subtitles:
                if use_structure_text:
                    batch_indices = list(range(cursor, min(cursor + structured_batch_size, total_subtitles)))
                    cursor += len(batch_indices)
                    translations = await self._translate_batch_structure_text(
                        subs,
                        batch_indices,
                        llm_type,
                        model_name,
                        parallel_requests,
                        source_text_snapshot=source_text_snapshot,
                        runtime_settings=runtime_settings,
                        use_cache=use_cache,
                        source_lang=source_lang,
                    )
                else:
                    batchable_run = self._count_consecutive_batchable(cursor, batchable_flags, structured_batch_size)
                    if batchable_run >= 2:
                        batch_indices = list(range(cursor, cursor + batchable_run))
                        cursor += batchable_run
                        translations = await self._translate_batch_structure_text(
                            subs,
                            batch_indices,
                            llm_type,
                            model_name,
                            parallel_requests,
                            source_text_snapshot=source_text_snapshot,
                            runtime_settings=runtime_settings,
                            use_cache=use_cache,
                            source_lang=source_lang,
                        )
                    else:
                        batch_indices = []
                        while cursor < total_subtitles and len(batch_indices) < standard_chunk_size:
                            upcoming_batchable = self._count_consecutive_batchable(
                                cursor,
                                batchable_flags,
                                structured_batch_size,
                            )
                            if batch_indices and upcoming_batchable >= 2:
                                break
                            batch_indices.append(cursor)
                            cursor += 1

                        texts_with_context = []
                        current_indices = []
                        for idx in batch_indices:
                            source_text = self._get_source_text_from_snapshot(source_text_snapshot, subs, idx)
                            context_texts, current_index = self._get_context_from_snapshot(
                                source_text_snapshot,
                                subs,
                                idx,
                                context_windows[idx],
                            )
                            texts_with_context.append((source_text, context_texts))
                            current_indices.append(current_index)

                        translations = await self.translate_batch(
                            texts_with_context,
                            llm_type,
                            model_name,
                            parallel_requests,
                            current_indices=current_indices,
                            use_cache=use_cache,
                        )

                if llm_type in ("openai", "google"):
                    fatal = next(
                        (
                            t
                            for t in translations
                            if t and t.startswith(("[翻譯錯誤: OpenAI HTTP ", "[翻譯錯誤: Google HTTP "))
                        ),
                        None,
                    )
                    if fatal:
                        if successful_count == 0:
                            last_error = fatal
                            self._incr_stat("failed_translations", total_subtitles - failed_count)
                            failed_count = total_subtitles
                            break
                        raise TranslationError(fatal)

                # 應用翻譯結果
                for batch_idx, idx in enumerate(batch_indices):
                    if batch_idx >= len(translations):
                        failed_count += 1
                        self._incr_stat("failed_translations")
                        last_error = "[翻譯錯誤: 批量翻譯結果數量不足]"
                        logger.warning(
                            "批量翻譯結果數量不足: 檔案=%s, 預期=%d, 實際=%d, 字幕索引=%d",
                            file_path,
                            len(batch_indices),
                            len(translations),
                            idx + 1,
                        )
                        progress_service.increment_progress()
                        continue

                    translation = translations[batch_idx]
                    if self._is_failed_translation_result(translation):
                        failed_count += 1
                        self._incr_stat("failed_translations")
                        last_error = translation or "[翻譯錯誤: 空白翻譯結果]"
                        logger.warning(
                            "字幕翻譯失敗: 檔案=%s, 字幕索引=%d, 錯誤=%s",
                            file_path,
                            idx + 1,
                            last_error,
                        )
                        progress_service.increment_progress()
                        continue

                    # 應用翻譯
                    self._apply_translation(subs[idx], translation, display_mode)
                    successful_count += 1

                    # 更新進度
                    progress_service.increment_progress()

            self.last_file_counts = {
                "total": total_subtitles,
                "successful": successful_count,
                "failed": failed_count,
            }

            # 更新結束時間
            self.stats["end_time"] = time.time()

            # 計算耗時
            elapsed_time = self.get_elapsed_time_str()

            if successful_count == 0 and failed_count > 0:
                message = f"翻譯失敗 | 0/{total_subtitles} 句字幕成功，未輸出檔案"
                if last_error:
                    message = f"{message}。最後錯誤: {last_error}"

                logger.error(message)
                if complete_callback:
                    complete_callback(message, elapsed_time)

                return False, last_error or "所有字幕翻譯失敗"

            # 取得輸出路徑
            output_path = self.file_service.get_output_path(
                file_path,
                target_lang,
                progress_callback=progress_callback,
            )
            if not output_path:
                return False, "無法建立輸出路徑"

            # 保存檔案
            subs.save(output_path, encoding="utf-8")

            # 保存專有名詞詞典
            self._save_key_terms_dictionary(file_path)

            # 呼叫完成回調
            if complete_callback:
                if failed_count > 0:
                    complete_callback(
                        f"翻譯部分完成 | 檔案已成功儲存為: {output_path} | "
                        f"成功 {successful_count}/{total_subtitles}，失敗 {failed_count}",
                        elapsed_time,
                    )
                else:
                    complete_callback(f"翻譯完成 | 檔案已成功儲存為: {output_path}", elapsed_time)

            return True, output_path

        except Exception as e:
            logger.error(f"翻譯字幕檔案時發生錯誤: {e!s}")

            # 更新結束時間
            self.stats["end_time"] = time.time()

            # 計算耗時
            elapsed_time = self.get_elapsed_time_str()

            # 呼叫完成回調
            if complete_callback:
                complete_callback(f"翻譯過程中發生錯誤: {e!s}", elapsed_time)

            return False, str(e)

    async def _translate_batch_structure_text(
        self,
        subs: pysrt.SubRipFile,
        batch_indices: list[int],
        llm_type: str,
        model_name: str,
        parallel_requests: int,
        source_text_snapshot: list[str] | None = None,
        runtime_settings: dict[str, bool | int] | None = None,
        use_cache: bool = True,
        source_lang: str | None = None,
    ) -> list[str]:
        """結構-文本分離模式的批次翻譯

        將多個字幕合併為單一批次字串以單一 API 呼叫翻譯，
        若行數不匹配則退回到標準逐條翻譯。
        """
        from srt_translator.tools.srt_tools import batch_string_to_texts, texts_to_batch_string

        snapshot = source_text_snapshot or []
        source_texts = [self._get_source_text_from_snapshot(snapshot, subs, idx) for idx in batch_indices]
        expected_count = len(source_texts)
        settings = runtime_settings or self._get_translation_runtime_settings()
        current_style = self.prompt_manager.current_style if self.prompt_manager else "standard"
        batch_prompt_version = (
            self.prompt_manager.get_prompt_version(llm_type, model_name=model_name, batch_request=True)
            if self.prompt_manager
            else ""
        )

        cached_results: list[str | None] = [None] * expected_count
        pending_positions = list(range(expected_count))
        pending_source_texts = source_texts

        if use_cache and self.cache_service and self.prompt_manager:
            pending_positions = []
            pending_source_texts = []
            for position, source_text in enumerate(source_texts):
                cached_result = self.cache_service.get_translation(
                    source_text,
                    [],
                    model_name,
                    current_style,
                    batch_prompt_version,
                    lookup_source="translation_service_batch_precheck",
                )
                if cached_result:
                    cache_rejection_reason = TranslationClient.get_cache_rejection_reason(source_text, cached_result)
                    if cache_rejection_reason is None:
                        cached_results[position] = cached_result
                        self._incr_stat("cached_translations")
                        continue

                    logger.info("批次翻譯忽略不合格快取結果 (%s): %s", cache_rejection_reason, source_text)

                pending_positions.append(position)
                pending_source_texts.append(source_text)

            if not pending_positions:
                return [result or "" for result in cached_results]

        # 嘗試以單一 API 呼叫翻譯
        max_retries = 2
        for attempt in range(max_retries):
            try:
                prefixed_text = (
                    f"[BATCH: {len(pending_source_texts)} lines — translate each line, "
                    f"output exactly {len(pending_source_texts)} lines]\n{texts_to_batch_string(pending_source_texts)}"
                )
                logger.info(
                    "智慧批次翻譯 %d 個字幕%s",
                    len(pending_source_texts),
                    f"（快取命中 {expected_count - len(pending_source_texts)}）"
                    if len(pending_source_texts) != expected_count
                    else "",
                )
                translation = await self.translate_text(prefixed_text, [], llm_type, model_name, use_cache=False)

                if llm_type in ("openai", "google") and translation:
                    if translation.startswith(("[翻譯錯誤: OpenAI HTTP ", "[翻譯錯誤: Google HTTP ")):
                        return [item or translation for item in cached_results]
                    if translation.startswith(("[翻譯錯誤: OpenAI 回應截斷", "[翻譯錯誤: Google 回應截斷")):
                        break
                if not translation or "[翻譯錯誤" in translation:
                    logger.warning(
                        "結構-文本分離: 批次翻譯回傳錯誤 (attempt %d/%d)",
                        attempt + 1,
                        max_retries,
                    )
                    continue

                translated_texts = batch_string_to_texts(translation, len(pending_source_texts))
                if not self._batch_translation_preserves_sentence_mood(pending_source_texts, translated_texts):
                    logger.warning(
                        "結構-文本分離: 批次翻譯句型檢查失敗 (attempt %d/%d)",
                        attempt + 1,
                        max_retries,
                    )
                    if attempt + 1 < max_retries:
                        continue
                    break

                for position, trans in zip(pending_positions, translated_texts, strict=False):
                    processed = self._post_process_translation(source_texts[position], trans)
                    cached_results[position] = processed
                    if use_cache and self.cache_service and self.prompt_manager:
                        self.cache_service.store_translation(
                            source_texts[position],
                            processed,
                            [],
                            model_name,
                            current_style,
                            batch_prompt_version,
                            lookup_source="translation_service_batch_store",
                        )

                return [result or "" for result in cached_results]

            except Exception as e:
                logger.warning(
                    "結構-文本分離: attempt %d/%d 失敗: %s",
                    attempt + 1,
                    max_retries,
                    e,
                )

        # 退回到標準逐條翻譯
        logger.warning("結構-文本分離: 退回到標準逐條翻譯模式")
        texts_with_context = []
        current_indices = []
        pending_batch_indices = [batch_indices[position] for position in pending_positions]
        for idx in pending_batch_indices:
            source_text = self._get_source_text_from_snapshot(snapshot, subs, idx)
            context_window = self._get_context_window_for_text(source_text, settings, source_lang=source_lang)
            context_texts, current_index = self._get_context_from_snapshot(snapshot, subs, idx, context_window)
            texts_with_context.append((source_text, context_texts))
            current_indices.append(current_index)

        fallback_results = await self.translate_batch(
            texts_with_context,
            llm_type,
            model_name,
            parallel_requests,
            current_indices=current_indices,
            use_cache=use_cache,
        )
        for position, trans in zip(pending_positions, fallback_results, strict=False):
            cached_results[position] = trans
        return [result or "" for result in cached_results]

    def _post_process_translation(self, original_text: str, translated_text: str) -> str:
        """對翻譯結果進行後處理，包括術語表應用、專有名詞統一和移除標點符號

        參數:
            original_text: 原始文字
            translated_text: 翻譯文字

        回傳:
            後處理後的翻譯文字
        """
        if not translated_text:
            return translated_text

        # 防線：以 OpenCC s2twp 將輸出統一為台灣繁體（簡轉繁；對純繁中/非中文冪等）
        try:
            translated_text = _get_s2tw_converter().convert(translated_text)
        except Exception as exc:
            logger.debug(f"OpenCC s2twp 轉換失敗，沿用原始輸出: {exc}")

        source_aware_text = self._normalize_source_aware_subtitle_phrases(original_text, translated_text)
        if source_aware_text != translated_text:
            logger.debug("已套用原文感知字幕片語正規化")
            translated_text = source_aware_text

        normalized_text = TranslationClient.normalize_taiwan_subtitle_terminology(translated_text)
        if normalized_text != translated_text:
            logger.debug("批次後處理已套用台灣字幕詞彙正規化")
            translated_text = normalized_text

        # 0. 應用術語表（如果有啟用且未被停用）
        if self._get_bool_config_option("translation.terminology_enabled", True):
            try:
                from srt_translator.core.glossary import get_glossary_manager

                glossary_manager = get_glossary_manager()
                if glossary_manager.get_active_glossaries():
                    translated_text = glossary_manager.apply_glossaries(translated_text)
            except Exception as e:
                logger.debug(f"應用術語表時發生錯誤: {e}")

        # 檢查是否需要保留原始標點符號
        preserve_punctuation = get_config("user", "preserve_punctuation", True)
        if preserve_punctuation:
            return translated_text.strip()

        # 2. 移除中文標點符號，用空格替換
        # 定義中文標點符號
        cn_punctuation = r'，。！？；：""' "（）【】《》〈〉、…—～·「」『』〔〕"
        # 將標點符號替換為空格
        for punct in cn_punctuation:
            translated_text = translated_text.replace(punct, " ")

        # 替換英文標點符號
        en_punctuation = r",.!?;:\"'()[]<>-_"
        for punct in en_punctuation:
            translated_text = translated_text.replace(punct, " ")

        # 處理連續空格
        translated_text = re.sub(r"\s+", " ", translated_text)

        return translated_text.strip()

    @staticmethod
    def _normalize_source_aware_subtitle_phrases(original_text: str, translated_text: str) -> str:
        """根據原文片語修正少數高頻但容易失真的字幕譯法。"""
        normalized_source = re.sub(r"\s+", " ", original_text).strip().lower()
        normalized_translation = translated_text.strip()

        if re.fullmatch(r"(the )?oil shock\.?", normalized_source):
            normalized_translation = normalized_translation.replace("石油危機", "油價衝擊")
            normalized_translation = normalized_translation.replace("石油衝擊", "油價衝擊")

        if re.fullmatch(r"straight ahead\.?", normalized_source):
            return "稍後回來"

        if normalized_source.startswith("much more with "):
            candidate = normalized_translation
            leading_patterns = (
                r"^稍後請看",
                r"^接下來(?:我們)?(?:將)?(?:會)?(?:來)?(?:繼續)?(?:深入)?(?:探討|看看|談談)",
                r"^接下來是",
                r"^更多內容將\s*[與跟]",
                r"^更多內容將",
                r"^更多(?:的是)?",
            )
            trailing_patterns = (
                r"(?:的)?更多觀點[。！？]?$",
                r"(?:的)?更多內容[。！？]?$",
                r"討論[。！？]?$",
                r"的看法[。！？]?$",
            )
            for pattern in leading_patterns:
                candidate = re.sub(pattern, "", candidate)
            for pattern in trailing_patterns:
                candidate = re.sub(pattern, "", candidate)
            candidate = re.sub(r"\s+", "", candidate).strip("，。！？、")
            if candidate:
                return f"稍後請看{candidate}"

        return normalized_translation

    def _apply_translation(self, subtitle: Any, translation: str, display_mode: str) -> None:
        """根據顯示模式套用翻譯結果

        參數:
            subtitle: 字幕對象 (pysrt.SubRipItem)
            translation: 翻譯文本
            display_mode: 顯示模式
        """
        if display_mode == "僅顯示翻譯":
            subtitle.text = translation
        elif display_mode == "翻譯在上":
            subtitle.text = f"{translation}\n{subtitle.text}"
        elif display_mode == "原文在上" or display_mode == "雙語對照":
            subtitle.text = f"{subtitle.text}\n{translation}"
        else:
            # 預設行為，使用雙語對照
            subtitle.text = f"{subtitle.text}\n{translation}"

    def _get_subtitle_encoding(self, file_path: str) -> str:
        """取得字幕檔案的編碼設定"""
        if self.file_service is None:
            return "utf-8"

        try:
            info = self.file_service.get_subtitle_info(file_path)
        except Exception as e:
            logger.warning(f"取得字幕編碼失敗: {e!s}")
            return "utf-8"

        if isinstance(info, dict):
            encoding = info.get("編碼")
            if isinstance(encoding, str) and encoding.strip():
                return encoding

        return "utf-8"

    def _save_key_terms_dictionary(self, file_path: str) -> None:
        """儲存專有名詞詞典到檔案

        參數:
            file_path: 原始檔案路徑，用於生成詞典檔名
        """
        try:
            # 檢查詞典大小，如果太小則不儲存
            if len(self.key_terms_dict) <= 2:
                return

            # 構建檔案路徑，使用影片名稱
            base_name = os.path.splitext(os.path.basename(file_path))[0]
            dict_path = os.path.join("data", "terms_dictionaries", f"{base_name}_terms.json")

            # 確保目錄存在
            os.makedirs(os.path.dirname(dict_path), exist_ok=True)

            # 儲存詞典
            with open(dict_path, "w", encoding="utf-8") as f:
                json.dump(self.key_terms_dict, f, ensure_ascii=False, indent=2)

            logger.info(f"已儲存 {len(self.key_terms_dict)} 個專有名詞到檔案: {dict_path}")
        except Exception as e:
            logger.error(f"儲存專有名詞詞典失敗: {e!s}")

    def get_stats(self) -> dict[str, Any]:
        """獲取翻譯統計資訊

        回傳:
            包含統計資訊的字典
        """
        stats: dict[str, Any] = self.stats.copy()

        total = self._get_stat_int("total_translations")
        cached = self._get_stat_int("cached_translations")
        failed = self._get_stat_int("failed_translations")
        processing_time = self._get_stat_float("processing_time")

        # 計算命中率
        if total > 0:
            stats["cache_hit_rate"] = (cached / total) * 100
        else:
            stats["cache_hit_rate"] = 0.0

        # 計算成功率
        if total > 0:
            stats["success_rate"] = ((total - failed) / total) * 100
        else:
            stats["success_rate"] = 0.0

        # 計算平均處理時間
        actual_translations = total - cached
        if actual_translations > 0:
            stats["average_processing_time"] = processing_time / actual_translations
        else:
            stats["average_processing_time"] = 0.0

        return stats

    def get_elapsed_time(self) -> float:
        """獲取翻譯耗時（秒）

        回傳:
            翻譯耗時（秒）
        """
        end_time = self.stats.get("end_time")
        start_time = self.stats.get("start_time")

        if end_time is None:
            if start_time is None:
                return 0.0
            return time.time() - float(start_time)
        if start_time is None:
            return 0.0
        return float(end_time) - float(start_time)

    def get_elapsed_time_str(self) -> str:
        """獲取格式化的翻譯耗時

        回傳:
            格式化的耗時字串
        """
        seconds = self.get_elapsed_time()

        if seconds < 60:
            return f"{int(seconds)} 秒"

        minutes = int(seconds // 60)
        seconds = int(seconds % 60)

        if minutes < 60:
            return f"{minutes} 分 {seconds} 秒"

        hours = int(minutes // 60)
        minutes = int(minutes % 60)
        return f"{hours} 小時 {minutes} 分 {seconds} 秒"

    def cleanup(self) -> None:
        """清理資源"""
        # 目前沒有特殊清理需求
        pass


# 模型服務 - 管理和加載各種模型
class ModelService:
    """模型服務，管理和加載LLM模型"""

    # 成員變數型別宣告
    model_manager: ModelManager
    translation_clients: dict[str, TranslationClient]
    api_keys: dict[str, str]

    def __init__(self) -> None:
        """初始化模型服務"""
        self.model_manager = ModelManager()
        self.translation_clients = {}  # 類型 -> 客戶端實例
        self.api_keys = {}  # 類型 -> API 金鑰

        # 載入 API 金鑰
        self._load_api_keys()

        logger.info("模型服務初始化完成")

    def _load_api_keys(self) -> None:
        """載入各種服務的 API 金鑰"""
        key_configs = {
            "openai": ["OPENAI_API_KEY"],
            "google": ["GOOGLE_API_KEY", "GEMINI_API_KEY"],
        }

        for provider, env_vars in key_configs.items():
            try:
                api_key = ""
                for env_var in env_vars:
                    candidate = os.environ.get(env_var, "").strip()
                    if candidate:
                        api_key = candidate
                        break

                if api_key:
                    self.api_keys[provider] = api_key
                    logger.info(f"已從環境變數 / .env 載入 {provider} API 金鑰")
            except Exception as e:
                logger.error(f"載入 {provider} API 金鑰時發生錯誤: {e!s}")

    async def get_translation_client(self, llm_type: str) -> TranslationClient:
        """獲取翻譯客戶端實例

        參數:
            llm_type: LLM類型 (如 "llamacpp" 或 "openai")

        回傳:
            翻譯客戶端實例
        """
        # 檢查現有客戶端
        if llm_type in self.translation_clients:
            return self.translation_clients[llm_type]

        # 建立新客戶端
        api_key = self.api_keys.get(llm_type)
        base_url = get_config("model", f"{llm_type}_url", None)
        cache_db_path = get_config("cache", "db_path", "data/translation_cache.db")

        # Netflix 風格配置（從使用者配置讀取）
        netflix_enabled = get_config("user", "netflix_style_enabled", False)
        netflix_style_config = {
            "enabled": netflix_enabled,  # 從配置讀取啟用狀態
            "auto_fix": True,  # 自動修正格式問題
            "strict_mode": False,  # 非嚴格模式（警告但不阻止）
            "max_chars_per_line": 16,  # 每行最多 16 個字符
            "max_lines": 2,  # 最多 2 行
        }

        client = TranslationClient(
            llm_type,
            base_url=base_url,
            api_key=api_key,
            cache_db_path=cache_db_path,
            netflix_style_config=netflix_style_config,
        )
        await client.__aenter__()

        # 儲存客戶端實例
        self.translation_clients[llm_type] = client
        logger.info(f"已建立 {llm_type} 翻譯客戶端")

        return client

    async def get_available_models(self, llm_type: str) -> list[str]:
        """獲取可用的模型列表

        參數:
            llm_type: LLM類型 (如 "llamacpp" 或 "openai")

        回傳:
            模型名稱列表
        """
        api_key = self.api_keys.get(llm_type)
        try:
            models = await self.model_manager.get_model_list_async(llm_type, api_key)
            return [model.id for model in models]
        finally:
            await self.model_manager._close_async_session()

    def get_model_info(self, model_name: str, provider: str | None = None) -> dict[str, Any]:
        """獲取模型的詳細資訊

        參數:
            model_name: 模型名稱
            provider: 提供者 (如 "llamacpp" 或 "openai")

        回傳:
            模型資訊字典
        """
        return self.model_manager.get_model_info(model_name, provider)

    def get_recommended_model(self, task_type: str = "translation", provider: str | None = None) -> str:
        """根據任務類型獲取推薦模型

        參數:
            task_type: 任務類型 (如 "translation" 或 "literary")
            provider: 提供者 (如 "llamacpp" 或 "openai")

        回傳:
            推薦的模型名稱
        """
        model_info = self.model_manager.get_recommended_model(task_type, provider)
        if model_info:
            return model_info.id
        return self.model_manager.get_default_model(provider or "llamacpp")

    async def test_model_connection(self, model_name: str, provider: str) -> dict[str, Any]:
        """測試與模型的連線

        參數:
            model_name: 模型名稱
            provider: 提供者 (如 "llamacpp" 或 "openai")

        回傳:
            測試結果字典
        """
        api_key = self.api_keys.get(provider)
        try:
            return await self.model_manager.test_model_connection(model_name, provider, api_key)
        finally:
            await self.model_manager._close_async_session()

    async def get_provider_status(self) -> dict[str, bool]:
        """獲取各提供者的連線狀態

        回傳:
            提供者狀態字典
        """
        return await self.model_manager.get_provider_status()

    async def cleanup(self) -> None:
        """清理資源"""
        # 關閉所有翻譯客戶端
        for llm_type, client in self.translation_clients.items():
            try:
                await client.__aexit__(None, None, None)
                logger.info(f"已關閉 {llm_type} 翻譯客戶端")
            except Exception as e:
                logger.error(f"關閉 {llm_type} 翻譯客戶端時發生錯誤: {e!s}")

        self.translation_clients.clear()


# 快取服務 - 管理翻譯結果快取
class CacheService:
    """快取服務，管理翻譯結果的快取"""

    def __init__(self):
        """初始化快取服務"""
        cache_config = ConfigManager.get_instance("cache")
        cache_db_path = cache_config.get_value("db_path", "data/translation_cache.db")

        self.cache_manager = CacheManager(cache_db_path)

        logger.info("快取服務初始化完成")

    def get_translation(
        self,
        source_text: str,
        context_texts: list[str],
        model_name: str,
        style: str = "standard",
        prompt_version: str = "",
        *,
        current_index: int | None = None,
        lookup_source: str = "cache_service",
    ) -> str | None:
        """從快取獲取翻譯結果

        參數:
            source_text: 原始文本
            context_texts: 上下文文本列表
            model_name: 模型名稱
            style: 翻譯風格
            prompt_version: 提示詞版本雜湊

        回傳:
            翻譯結果，若不存在則回傳 None
        """
        return self.cache_manager.get_cached_translation(
            source_text,
            context_texts,
            model_name,
            style,
            prompt_version,
            current_index=current_index,
            lookup_source=lookup_source,
        )

    def store_translation(
        self,
        source_text: str,
        target_text: str,
        context_texts: list[str],
        model_name: str,
        style: str = "standard",
        prompt_version: str = "",
        *,
        current_index: int | None = None,
        lookup_source: str = "cache_service",
    ) -> bool:
        """將翻譯結果儲存到快取

        參數:
            source_text: 原始文本
            target_text: 翻譯結果
            context_texts: 上下文文本列表
            model_name: 模型名稱
            style: 翻譯風格
            prompt_version: 提示詞版本雜湊

        回傳:
            是否儲存成功
        """
        return self.cache_manager.store_translation(
            source_text,
            target_text,
            context_texts,
            model_name,
            style,
            prompt_version,
            current_index=current_index,
            lookup_source=lookup_source,
        )

    def clear_old_cache(self, days_threshold: int = 30) -> int:
        """清理舊的快取

        參數:
            days_threshold: 天數閾值，超過此天數的快取將被刪除

        回傳:
            刪除的快取數量
        """
        return self.cache_manager.clear_old_cache(days_threshold)

    def clear_cache_by_model(self, model_name: str) -> int:
        """按模型清理快取

        參數:
            model_name: 模型名稱

        回傳:
            刪除的快取數量
        """
        return self.cache_manager.clear_cache_by_model(model_name)

    def clear_all_cache(self) -> bool:
        """清空所有快取

        回傳:
            是否成功清空
        """
        return self.cache_manager.clear_all_cache()

    def get_cache_stats(self) -> dict[str, Any]:
        """獲取快取統計資訊

        回傳:
            包含統計資訊的字典
        """
        return self.cache_manager.get_cache_stats()

    def optimize_database(self) -> bool:
        """最佳化快取資料庫

        回傳:
            是否最佳化成功
        """
        return self.cache_manager.optimize_database()

    def export_cache(self, output_path: str) -> bool:
        """匯出快取到檔案

        參數:
            output_path: 輸出檔案路徑

        回傳:
            是否匯出成功
        """
        return self.cache_manager.export_cache(output_path)

    def import_cache(self, input_path: str) -> tuple[bool, int]:
        """從檔案匯入快取

        參數:
            input_path: 輸入檔案路徑

        回傳:
            (是否匯入成功, 匯入的快取數量)
        """
        return self.cache_manager.import_cache(input_path)

    def cleanup(self) -> None:
        """清理資源"""
        # 目前沒有特殊清理需求
        pass


# 檔案服務 - 管理檔案操作
class FileService:
    """檔案服務，管理檔案的讀取、處理和保存"""

    def __init__(self):
        """初始化檔案服務"""
        self.file_handler = FileHandler()

        logger.info("檔案服務初始化完成")

    def select_files(self) -> list[str]:
        """通過對話框選擇檔案

        回傳:
            選定的檔案路徑列表
        """
        return self.file_handler.select_files()

    def select_directory(self) -> str:
        """選擇目錄

        回傳:
            選定的目錄路徑
        """
        return self.file_handler.select_directory()

    def scan_directory(self, directory: str, recursive: bool = True) -> list[str]:
        """掃描目錄下的字幕檔案

        參數:
            directory: 目錄路徑
            recursive: 是否遞迴掃描子目錄

        回傳:
            找到的檔案路徑列表
        """
        return self.file_handler.scan_directory(directory, recursive)

    def get_subtitle_info(self, file_path: str, force_refresh: bool = False) -> dict[str, Any]:
        """獲取字幕檔案的資訊

        參數:
            file_path: 檔案路徑
            force_refresh: 是否強制重新讀取

        回傳:
            字幕檔案資訊字典
        """
        return self.file_handler.get_subtitle_info(file_path, force_refresh)

    def get_output_path(
        self, file_path: str, target_lang: str, progress_callback: Callable[..., Any] | None = None
    ) -> str | None:
        """獲取輸出檔案路徑並處理衝突

        參數:
            file_path: 原始檔案路徑
            target_lang: 目標語言
            progress_callback: 進度回調函數

        回傳:
            輸出檔案路徑，若失敗則回傳 None
        """
        return self.file_handler.get_output_path(file_path, target_lang, progress_callback)

    def set_batch_settings(self, settings: dict[str, Any]) -> None:
        """設定批次處理設定

        參數:
            settings: 批次處理設定字典
        """
        self.file_handler.set_batch_settings(settings)

    def set_runtime_output_directory(self, output_directory: str) -> None:
        """設定僅限本次執行的輸出目錄（不寫回設定檔）"""
        self.file_handler.set_runtime_output_directory(output_directory)

    def use_structure_base_for(self, files: list[str]) -> None:
        """以這批檔案的共同上層目錄作為本次執行保留目錄結構的基準（不寫回設定檔）"""
        self.file_handler.use_structure_base_for(files)

    def get_batch_settings(self) -> dict[str, Any]:
        """獲取批次處理設定

        回傳:
            批次處理設定字典
        """
        settings: dict[str, Any] = self.file_handler.batch_settings
        return settings

    def convert_subtitle_format(self, input_path: str, target_format: str) -> str | None:
        """轉換字幕檔案格式

        參數:
            input_path: 輸入檔案路徑
            target_format: 目標格式

        回傳:
            輸出檔案路徑，若失敗則回傳 None
        """
        return self.file_handler.convert_subtitle_format(input_path, target_format)

    def extract_subtitle(self, video_path: str, callback: Callable[..., Any] | None = None) -> str | None:
        """從影片檔案中提取字幕

        參數:
            video_path: 影片檔案路徑
            callback: 回調函數

        回傳:
            字幕檔案路徑，若失敗則回傳 None
        """
        return self.file_handler.extract_subtitle(video_path, callback)

    def handle_drop(self, event: Any) -> list[str]:
        """處理檔案拖放事件

        參數:
            event: 拖放事件 (tkinter 事件物件)

        回傳:
            檔案路徑列表
        """
        if hasattr(self.file_handler, "handle_drop"):
            result = self.file_handler.handle_drop(event)
            return result if isinstance(result, list) else []
        return []

    def cleanup(self) -> None:
        """清理資源"""
        # 目前沒有特殊清理需求
        pass


# 進度追蹤服務 - 管理進度回調和統計
class ProgressService:
    """進度追蹤服務，管理進度回調和統計"""

    # 成員變數型別宣告
    progress_callback: Callable[..., Any] | None
    complete_callback: Callable[..., Any] | None
    total: int
    current: int
    start_time: float | None
    end_time: float | None

    def __init__(self) -> None:
        """初始化進度追蹤服務"""
        self.progress_callback = None
        self.complete_callback = None
        self.total = 0
        self.current = 0
        self.start_time = None
        self.end_time = None

        logger.info("進度追蹤服務初始化完成")

    def register_progress_callback(self, callback: Callable) -> None:
        """註冊進度回調函數

        參數:
            callback: 進度回調函數
        """
        self.progress_callback = callback

    def register_complete_callback(self, callback: Callable) -> None:
        """註冊完成回調函數

        參數:
            callback: 完成回調函數
        """
        self.complete_callback = callback

    def set_total(self, total: int) -> None:
        """設置總進度

        參數:
            total: 總數量
        """
        self.total = total
        self.current = 0
        self.start_time = time.time()
        self.end_time = None

    def set_progress(self, current: int) -> None:
        """設置當前進度

        參數:
            current: 當前數量
        """
        self.current = current

        # 呼叫進度回調
        if self.progress_callback:
            self.progress_callback(self.current, self.total)

    def increment_progress(self, increment: int = 1) -> None:
        """增加進度

        參數:
            increment: 增量
        """
        self.current += increment

        # 呼叫進度回調
        if self.progress_callback:
            self.progress_callback(self.current, self.total)

        # 檢查是否完成
        if self.current >= self.total:
            self.mark_complete()

    def mark_complete(self) -> None:
        """標記為完成"""
        self.end_time = time.time()

        # 呼叫完成回調
        if self.complete_callback:
            elapsed_time = self.get_elapsed_time_str()
            self.complete_callback("處理完成", elapsed_time)

    def get_progress_percentage(self) -> float:
        """獲取進度百分比

        回傳:
            進度百分比 (0-100)
        """
        if self.total <= 0:
            return 0
        return (self.current / self.total) * 100

    def get_elapsed_time(self) -> float:
        """獲取耗時（秒）

        回傳:
            耗時（秒）
        """
        if self.start_time is None:
            return 0

        if self.end_time is None:
            return time.time() - self.start_time

        return self.end_time - self.start_time

    def get_elapsed_time_str(self) -> str:
        """獲取格式化的耗時

        回傳:
            格式化的耗時字串
        """
        seconds = self.get_elapsed_time()

        if seconds < 60:
            return f"{int(seconds)} 秒"

        minutes = int(seconds // 60)
        seconds = int(seconds % 60)

        if minutes < 60:
            return f"{minutes} 分 {seconds} 秒"

        hours = int(minutes // 60)
        minutes = int(minutes % 60)
        return f"{hours} 小時 {minutes} 分 {seconds} 秒"

    def get_estimated_remaining_time(self) -> float:
        """獲取估計剩餘時間（秒）

        回傳:
            估計剩餘時間（秒）
        """
        if self.current <= 0 or self.total <= 0:
            return 0

        elapsed = self.get_elapsed_time()
        rate = self.current / elapsed  # 每秒處理數量

        if rate <= 0:
            return 0

        remaining = self.total - self.current
        return remaining / rate

    def get_estimated_remaining_time_str(self) -> str:
        """獲取格式化的估計剩餘時間

        回傳:
            格式化的估計剩餘時間字串
        """
        seconds = self.get_estimated_remaining_time()

        if seconds < 60:
            return f"{int(seconds)} 秒"

        minutes = int(seconds // 60)
        seconds = int(seconds % 60)

        if minutes < 60:
            return f"{minutes} 分 {seconds} 秒"

        hours = int(minutes // 60)
        minutes = int(minutes % 60)
        return f"{hours} 小時 {minutes} 分 {seconds} 秒"

    def reset(self) -> None:
        """重置進度"""
        self.total = 0
        self.current = 0
        self.start_time = None
        self.end_time = None

    def cleanup(self) -> None:
        """清理資源"""
        self.progress_callback = None
        self.complete_callback = None
        self.reset()


# 翻譯任務 - 封裝單個翻譯任務
class TranslationTask(threading.Thread):
    """封裝單個翻譯任務的執行緒類"""

    def __init__(
        self,
        file_path: str,
        source_lang: str,
        target_lang: str,
        model_name: str,
        parallel_requests: int,
        display_mode: str,
        llm_type: str,
        progress_callback: Callable[..., Any] | None = None,
        complete_callback: Callable[..., Any] | None = None,
        use_structure_text: bool = False,
    ) -> None:
        """初始化翻譯任務

        參數:
            file_path: 字幕檔案路徑
            source_lang: 來源語言
            target_lang: 目標語言
            model_name: 模型名稱
            parallel_requests: 並行請求數
            display_mode: 顯示模式
            llm_type: LLM類型
            progress_callback: 進度回調函數
            complete_callback: 完成回調函數
            use_structure_text: 是否使用結構-文本分離批次翻譯
        """
        threading.Thread.__init__(self)
        self.daemon = True  # 設置為守護執行緒，主程式退出時自動結束

        self.file_path = file_path
        self.source_lang = source_lang
        self.target_lang = target_lang
        self.model_name = model_name
        self.parallel_requests = parallel_requests
        self.display_mode = display_mode
        self.llm_type = llm_type
        self.progress_callback = progress_callback
        self.complete_callback = complete_callback
        self.use_structure_text = use_structure_text

        self._is_running = True
        self._is_paused = False
        self._pause_condition = threading.Condition()

        # 服務實例將在執行緒中初始化
        self.translation_service: TranslationService | None = None

    def run(self) -> None:
        """執行翻譯任務"""
        try:
            self._run_async()
        except Exception as e:
            logger.error(f"翻譯任務執行失敗: {e!s}")
            if self.complete_callback:
                self.complete_callback(f"翻譯失敗: {e!s}", "0 秒")

    def _run_async(self) -> None:
        """在新的事件循環中執行非同步翻譯"""

        async def async_run() -> None:
            # 初始化服務
            self.translation_service = ServiceFactory.get_translation_service()

            # 執行翻譯
            _success, _result = await self.translation_service.translate_subtitle_file(
                self.file_path,
                self.source_lang,
                self.target_lang,
                self.model_name,
                self.parallel_requests,
                self.display_mode,
                self.llm_type,
                self._progress_wrapper,
                self._complete_wrapper,
                use_structure_text=self.use_structure_text,
            )

        # 建立新的事件循環
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        try:
            loop.run_until_complete(async_run())
        finally:
            loop.close()

    def _progress_wrapper(self, current, total, extra_data=None):
        """進度回調包裝器，處理暫停狀態"""
        # 檢查是否暫停
        with self._pause_condition:
            while self._is_paused and self._is_running:
                self._pause_condition.wait()

        # 如果已停止則不再更新進度
        if not self._is_running:
            return

        # 呼叫原始進度回調
        if self.progress_callback:
            self.progress_callback(current, total, extra_data)

    def _complete_wrapper(self, message, elapsed_time):
        """完成回調包裝器"""
        # 呼叫原始完成回調
        if self.complete_callback and self._is_running:
            self.complete_callback(message, elapsed_time)

    def stop(self):
        """停止翻譯任務"""
        self._is_running = False
        self.resume()  # 確保暫停的執行緒能夠繼續並檢查停止標誌

    def pause(self):
        """暫停翻譯任務"""
        with self._pause_condition:
            self._is_paused = True

    def resume(self):
        """恢復翻譯任務"""
        with self._pause_condition:
            self._is_paused = False
            self._pause_condition.notify_all()

    def is_paused(self) -> bool:
        """檢查任務是否已暫停"""
        return self._is_paused

    def is_alive(self) -> bool:
        """檢查任務是否仍在執行"""
        return super().is_alive() and self._is_running


# 翻譯任務管理器 - 管理多個翻譯任務
class TranslationTaskManager:
    """翻譯任務管理器，管理多個翻譯任務"""

    # 成員變數型別宣告
    tasks: dict[str, TranslationTask]
    total_files: int
    completed_files: int
    config_manager: ConfigManager

    def __init__(self) -> None:
        """初始化翻譯任務管理器"""
        self.tasks = {}  # 檔案路徑 -> 任務
        self.total_files = 0
        self.completed_files = 0

        # 配置管理器
        self.config_manager = ConfigManager.get_instance("user")

        logger.info("翻譯任務管理器初始化完成")

    def start_translation(
        self,
        files: list[str],
        source_lang: str,
        target_lang: str,
        model_name: str,
        parallel_requests: int,
        display_mode: str,
        llm_type: str,
        progress_callback: Callable[..., Any] | None = None,
        complete_callback: Callable[..., Any] | None = None,
        use_structure_text: bool = False,
    ) -> bool:
        """開始翻譯多個檔案

        參數:
            files: 字幕檔案路徑列表
            source_lang: 來源語言
            target_lang: 目標語言
            model_name: 模型名稱
            parallel_requests: 並行請求數
            display_mode: 顯示模式
            llm_type: LLM類型
            progress_callback: 進度回調函數
            complete_callback: 完成回調函數
            use_structure_text: 是否使用結構-文本分離批次翻譯

        回傳:
            是否成功啟動翻譯
        """
        if not files:
            logger.warning("沒有選擇要翻譯的檔案")
            return False

        # 重置任務統計
        self.total_files = len(files)
        self.completed_files = 0

        # 建立並啟動任務
        for file_path in files:
            task = TranslationTask(
                file_path,
                source_lang,
                target_lang,
                model_name,
                parallel_requests,
                display_mode,
                llm_type,
                progress_callback,
                self._complete_wrapper(file_path, complete_callback),
                use_structure_text=use_structure_text,
            )

            self.tasks[file_path] = task
            task.start()

        logger.info(f"已啟動 {len(files)} 個翻譯任務")
        return True

    def _complete_wrapper(
        self, file_path: str, original_callback: Callable[..., Any] | None
    ) -> Callable[[str, str], None]:
        """包裝完成回調函數，以便追蹤已完成的檔案數"""

        def wrapper(message: str, elapsed_time: str) -> None:
            """內部包裝函數，在執行原始回調前更新完成計數"""
            self.completed_files += 1

            # 修改消息以包含總進度
            extended_message = f"{message} | 總進度: {self.completed_files}/{self.total_files}"

            # 呼叫原始回調
            if original_callback:
                original_callback(extended_message, elapsed_time)

            # 移除已完成的任務
            if file_path in self.tasks:
                del self.tasks[file_path]

        return wrapper

    def stop_all(self) -> None:
        """停止所有翻譯任務"""
        for task in self.tasks.values():
            task.stop()

        # 清空任務列表
        self.tasks.clear()
        logger.info("已停止所有翻譯任務")

    def pause_all(self) -> None:
        """暫停所有翻譯任務"""
        for task in self.tasks.values():
            task.pause()
        logger.info("已暫停所有翻譯任務")

    def resume_all(self) -> None:
        """恢復所有翻譯任務"""
        for task in self.tasks.values():
            task.resume()
        logger.info("已恢復所有翻譯任務")

    def is_any_running(self) -> bool:
        """檢查是否有任務正在執行

        回傳:
            是否有任務正在執行
        """
        return any(task.is_alive() for task in self.tasks.values())

    def is_all_paused(self) -> bool:
        """檢查是否所有任務都已暫停

        回傳:
            是否所有任務都已暫停
        """
        if not self.tasks:
            return False
        return all(task.is_paused() for task in self.tasks.values() if task.is_alive())

    def get_active_task_count(self) -> int:
        """獲取活躍任務數量

        回傳:
            活躍任務數量
        """
        return sum(1 for task in self.tasks.values() if task.is_alive())

    def cleanup(self) -> None:
        """清理資源"""
        self.stop_all()


# 測試程式碼
if __name__ == "__main__":

    async def test() -> None:
        try:
            # 設定測試模式
            os.environ["TEST_MODE"] = "1"

            # 初始化服務
            translation_service = ServiceFactory.get_translation_service()
            model_service = ServiceFactory.get_model_service()
            cache_service = ServiceFactory.get_cache_service()
            ServiceFactory.get_file_service()

            # 測試模型服務
            print("\n=== 測試模型服務 ===")
            status = await model_service.get_provider_status()
            print(f"提供者狀態: {status}")

            # 測試翻譯一個簡單文本
            print("\n=== 測試翻譯服務 ===")
            text = "こんにちは、世界"
            context = ["前の文", "こんにちは、世界", "次の文"]

            result = await translation_service.translate_text(text, context, "llamacpp", "Hy-MT2-7B-Q4_K_M")
            print(f"翻譯結果: {result}")

            # 測試快取服務
            print("\n=== 測試快取服務 ===")
            cache_stats = cache_service.get_cache_stats()
            print(f"快取統計: {cache_stats}")

            # 清理服務
            await model_service.cleanup()

        except Exception as e:
            print(f"測試失敗: {e!s}")
            import traceback

            traceback.print_exc()

    # 執行測試
    if os.environ.get("RUN_TEST", "0") == "1":
        asyncio.run(test())
