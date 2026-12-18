"""CLI 模組 - 提供命令列介面支援腳本自動化和批次處理"""

import argparse
import asyncio
import logging
import os
import sys
from typing import Any

from srt_translator.core.config import ConfigManager
from srt_translator.core.prompt import PromptManager
from srt_translator.services.factory import ServiceFactory
from srt_translator.utils import format_exception
from srt_translator.version import get_app_version

# 設定日誌
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger("SRTTranslator.CLI")

DISPLAY_MODE_ALIASES = {
    "僅譯文": "僅顯示翻譯",
}

CLI_DISPLAY_MODE_CHOICES = [
    "僅顯示翻譯",
    "雙語對照",
    "翻譯在上",
    "原文在上",
    *DISPLAY_MODE_ALIASES.keys(),
]

CLI_TRANSLATE_PROVIDERS = ["openai", "google", "llamacpp"]
CLI_MODEL_PROVIDERS = ["openai", "google", "llamacpp"]
CLI_PROMPT_PROVIDERS = ["openai", "google", "llamacpp"]
CLI_CONTENT_TYPES = ["general", "adult", "anime", "movie", "english_drama"]
CLI_STYLES = ["standard", "literal", "localized", "specialized"]


def normalize_display_mode(display_mode: str) -> str:
    """將 CLI 顯示模式別名轉換為 runtime 實際使用值。"""
    return DISPLAY_MODE_ALIASES.get(display_mode, display_mode)


def create_parser() -> argparse.ArgumentParser:
    """建立命令列參數解析器"""
    parser = argparse.ArgumentParser(
        prog="srt-translator",
        description=("SRT 字幕翻譯工具 - CLI provider 支援 OpenAI、Google、llama.cpp"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
範例:
  # 翻譯單一檔案
  srt-translator translate video.srt -s 日文 -t 繁體中文

  # 批次翻譯目錄下所有字幕
  srt-translator translate ./subtitles/ -s 英文 -t 繁體中文

  # 使用 OpenAI 翻譯
  srt-translator translate video.srt -s 日文 -t 繁體中文 --provider openai --model gpt-6-luna

  # 使用 Google Gemini 翻譯
  srt-translator translate video.srt -s 日文 -t 繁體中文 --provider google

  # 使用 llama.cpp（需先啟動 llama-server）
  # -m 須包含模型家族關鍵字（如 Qwen3.5），否則無法觸發專用功能
  srt-translator translate video.srt -s 日文 -t 繁體中文 --provider llamacpp -m Qwen3.5-9B-UD

  # 顯示可用模型
  srt-translator models --provider llamacpp

  # 顯示快取統計
  srt-translator cache --stats

  # 清除快取
  srt-translator cache --clear

  # 建立術語表
  srt-translator glossary create anime -s 日文 -t 繁體中文

  # 新增術語
  srt-translator glossary add anime "進撃の巨人" "進擊的巨人"

  # 使用術語表翻譯
  srt-translator translate video.srt -s 日文 -t 繁體中文 -g anime

  # 結構-文本分離工作流
  srt-translator extract video.srt              # 提取結構與文本
  srt-translator assemble video                 # 組合翻譯後 SRT
  srt-translator qa video.srt video.zh-TW.srt   # 結構驗證

  # CPS 可讀性審計
  srt-translator cps-audit video.zh-TW.srt

說明:
  - CLI parser 目前接受: openai / google / llamacpp
  - translate 實際建議優先使用: llamacpp / openai / google
""",
    )

    subparsers = parser.add_subparsers(dest="command", help="可用指令")

    # translate 子命令
    translate_parser = subparsers.add_parser("translate", help="翻譯字幕檔案")
    translate_parser.add_argument("input", nargs="+", help="輸入檔案或目錄路徑")
    translate_parser.add_argument("-s", "--source", required=True, help="來源語言 (如: 日文, 英文)")
    translate_parser.add_argument("-t", "--target", required=True, help="目標語言 (如: 繁體中文)")
    translate_parser.add_argument(
        "-p",
        "--provider",
        default="llamacpp",
        choices=CLI_TRANSLATE_PROVIDERS,
        help="LLM 提供者（CLI 可選: openai/google/llamacpp；預設: llamacpp）",
    )
    translate_parser.add_argument("-m", "--model", help="模型名稱 (未指定則使用推薦模型)")
    translate_parser.add_argument(
        "--content-type",
        choices=CLI_CONTENT_TYPES,
        help="內容類型 (如: general, anime, english_drama)",
    )
    translate_parser.add_argument(
        "--style",
        choices=CLI_STYLES,
        help="翻譯風格 (如: standard, literal, localized, specialized)",
    )
    translate_parser.add_argument(
        "-d",
        "--display-mode",
        default="僅顯示翻譯",
        choices=CLI_DISPLAY_MODE_CHOICES,
        help="顯示模式 (預設: 僅顯示翻譯；相容別名: 僅譯文)",
    )
    translate_parser.add_argument("-c", "--concurrency", type=int, default=3, help="並行請求數 (預設: 3)")
    translate_parser.add_argument("-o", "--output-dir", help="輸出目錄 (預設: 與輸入檔案同目錄)")
    translate_parser.add_argument("--no-cache", action="store_true", help="不使用翻譯快取")
    netflix_group = translate_parser.add_mutually_exclusive_group()
    netflix_group.add_argument(
        "--netflix-style",
        dest="netflix_style",
        action="store_const",
        const=True,
        default=None,
        help="啟用 Netflix 風格後處理",
    )
    netflix_group.add_argument(
        "--no-netflix-style",
        dest="netflix_style",
        action="store_const",
        const=False,
        help="停用 Netflix 風格後處理",
    )
    translate_parser.add_argument("-g", "--glossary", action="append", help="使用指定術語表 (可多次指定)")
    translate_parser.add_argument("-q", "--quiet", action="store_true", help="安靜模式，僅顯示錯誤")
    translate_parser.add_argument("-v", "--verbose", action="store_true", help="詳細輸出模式")
    translate_parser.add_argument(
        "--structure-text",
        action="store_true",
        help="使用結構-文本分離翻譯模式（實驗性：將多個字幕合併為單一批次，減少 API 呼叫）",
    )

    # models 子命令
    models_parser = subparsers.add_parser("models", help="列出可用模型")
    models_parser.add_argument(
        "-p",
        "--provider",
        default="llamacpp",
        choices=CLI_MODEL_PROVIDERS,
        help="LLM 提供者（列模型支援: openai/google/llamacpp）",
    )

    # cache 子命令
    cache_parser = subparsers.add_parser("cache", help="管理翻譯快取")
    cache_group = cache_parser.add_mutually_exclusive_group(required=True)
    cache_group.add_argument("--stats", action="store_true", help="顯示快取統計資訊")
    cache_group.add_argument("--clear", action="store_true", help="清除所有快取")
    cache_group.add_argument("--optimize", action="store_true", help="最佳化快取資料庫")
    cache_group.add_argument("--export", metavar="FILE", help="匯出快取到指定檔案")
    cache_group.add_argument("--import", metavar="FILE", dest="import_file", help="從指定檔案匯入快取")

    # config 子命令
    config_parser = subparsers.add_parser("config", help="顯示或設定配置")
    config_parser.add_argument("--show", action="store_true", help="顯示目前配置")
    config_parser.add_argument("--set", nargs=2, metavar=("KEY", "VALUE"), help="設定配置值")

    # glossary 子命令
    glossary_parser = subparsers.add_parser("glossary", help="管理術語表")
    glossary_subparsers = glossary_parser.add_subparsers(dest="glossary_command", help="術語表操作")

    # glossary list
    glossary_subparsers.add_parser("list", help="列出所有術語表")

    # glossary create
    glossary_create = glossary_subparsers.add_parser("create", help="建立新術語表")
    glossary_create.add_argument("name", help="術語表名稱")
    glossary_create.add_argument("-s", "--source", default="", help="來源語言")
    glossary_create.add_argument("-t", "--target", default="", help="目標語言")
    glossary_create.add_argument("-d", "--description", default="", help="說明")

    # glossary show
    glossary_show = glossary_subparsers.add_parser("show", help="顯示術語表內容")
    glossary_show.add_argument("name", help="術語表名稱")

    # glossary add
    glossary_add = glossary_subparsers.add_parser("add", help="新增術語")
    glossary_add.add_argument("glossary", help="術語表名稱")
    glossary_add.add_argument("source", help="來源術語")
    glossary_add.add_argument("target", help="目標翻譯")
    glossary_add.add_argument("-c", "--category", default="", help="分類")
    glossary_add.add_argument("-n", "--notes", default="", help="備註")

    # glossary remove
    glossary_remove = glossary_subparsers.add_parser("remove", help="移除術語")
    glossary_remove.add_argument("glossary", help="術語表名稱")
    glossary_remove.add_argument("source", help="來源術語")

    # glossary delete
    glossary_delete = glossary_subparsers.add_parser("delete", help="刪除術語表")
    glossary_delete.add_argument("name", help="術語表名稱")

    # glossary import
    glossary_import = glossary_subparsers.add_parser("import", help="匯入術語表")
    glossary_import.add_argument("file", help="檔案路徑 (支援 .json, .csv, .txt)")
    glossary_import.add_argument("-n", "--name", help="術語表名稱 (預設使用檔案名稱)")

    # glossary export
    glossary_export = glossary_subparsers.add_parser("export", help="匯出術語表")
    glossary_export.add_argument("name", help="術語表名稱")
    glossary_export.add_argument("file", help="輸出檔案路徑")
    glossary_export.add_argument("-f", "--format", choices=["json", "csv", "txt"], default="json", help="輸出格式")

    # glossary activate/deactivate
    glossary_activate = glossary_subparsers.add_parser("activate", help="啟用術語表")
    glossary_activate.add_argument("name", help="術語表名稱")

    glossary_deactivate = glossary_subparsers.add_parser("deactivate", help="停用術語表")
    glossary_deactivate.add_argument("name", help="術語表名稱")

    # prompt 子命令
    prompt_parser = subparsers.add_parser("prompt", help="管理翻譯提示詞")
    prompt_subparsers = prompt_parser.add_subparsers(dest="prompt_command", help="提示詞操作")

    prompt_show = prompt_subparsers.add_parser("show", help="顯示指定 provider/content type 的提示詞")
    prompt_show.add_argument(
        "-p",
        "--provider",
        default="llamacpp",
        choices=CLI_PROMPT_PROVIDERS,
        help="提示詞 provider（預設: llamacpp）",
    )
    prompt_show.add_argument(
        "--content-type",
        choices=CLI_CONTENT_TYPES,
        help="內容類型（未指定則使用目前 prompt 設定）",
    )

    prompt_set = prompt_subparsers.add_parser("set", help="設定指定 provider/content type 的提示詞")
    prompt_set.add_argument(
        "-p",
        "--provider",
        default="llamacpp",
        choices=CLI_PROMPT_PROVIDERS,
        help="提示詞 provider（預設: llamacpp）",
    )
    prompt_set.add_argument(
        "--content-type",
        choices=CLI_CONTENT_TYPES,
        help="內容類型（未指定則使用目前 prompt 設定）",
    )
    prompt_set_source_group = prompt_set.add_mutually_exclusive_group(required=True)
    prompt_set_source_group.add_argument("--text", help="直接指定提示詞文字")
    prompt_set_source_group.add_argument("--file", help="從 UTF-8 文字檔讀取提示詞")

    prompt_reset = prompt_subparsers.add_parser("reset", help="將提示詞重置為預設值")
    prompt_reset.add_argument(
        "-p",
        "--provider",
        default="llamacpp",
        choices=CLI_PROMPT_PROVIDERS,
        help="提示詞 provider（預設: llamacpp）",
    )
    prompt_reset.add_argument(
        "--content-type",
        choices=CLI_CONTENT_TYPES,
        help="內容類型（未指定則使用目前 prompt 設定）",
    )

    prompt_export = prompt_subparsers.add_parser("export", help="匯出提示詞到 JSON")
    prompt_export.add_argument(
        "-p",
        "--provider",
        choices=CLI_PROMPT_PROVIDERS,
        help="只匯出指定 provider；未指定則匯出所有支援 provider",
    )
    prompt_export.add_argument(
        "--content-type",
        choices=CLI_CONTENT_TYPES,
        help="內容類型（未指定則使用目前 prompt 設定）",
    )
    prompt_export.add_argument("-o", "--output", required=True, help="輸出 JSON 路徑")

    prompt_import = prompt_subparsers.add_parser("import", help="從 JSON 匯入提示詞")
    prompt_import.add_argument("file", help="提示詞 JSON 路徑")

    # version 子命令
    subparsers.add_parser("version", help="顯示版本資訊")

    # ── 字幕工具子命令 ──────────────────────────────────────

    # extract 子命令
    extract_parser = subparsers.add_parser(
        "extract",
        help="從 SRT 提取結構與文本（結構-文本分離工作流）",
    )
    extract_parser.add_argument("input", help="輸入 SRT 檔案路徑")
    extract_parser.add_argument("-o", "--output-prefix", help="輸出檔案前綴 (預設: 輸入檔案名稱去除副檔名)")

    # assemble 子命令
    assemble_parser = subparsers.add_parser(
        "assemble",
        help="將結構與翻譯文本組合為 SRT",
    )
    assemble_parser.add_argument("prefix", help="檔案前綴 (與 extract 輸出的相同)")
    assemble_parser.add_argument("-t", "--text-file", help="翻譯文本檔案後綴 (預設: _translated_text.txt)")
    assemble_parser.add_argument("-o", "--output", help="輸出 SRT 路徑 (預設: <prefix>.zh-TW.srt)")

    # qa 子命令
    qa_parser = subparsers.add_parser(
        "qa",
        help="驗證原始與翻譯字幕的結構完整性",
    )
    qa_parser.add_argument("source", help="原始 SRT 檔案路徑")
    qa_parser.add_argument("target", help="翻譯後 SRT 檔案路徑")
    qa_parser.add_argument("--strict", action="store_true", help="嚴格模式：警告視為錯誤")
    qa_parser.add_argument("--cps", action="store_true", help="同時執行 CPS/可讀性審計")
    qa_parser.add_argument("--max-cps", type=float, default=17.0, help="CPS 上限 (預設: 17.0)")
    qa_parser.add_argument("--max-line-length", type=int, default=22, help="單行字元上限 (預設: 22)")

    # cps-audit 子命令
    cps_audit_parser = subparsers.add_parser(
        "cps-audit",
        help="字幕 CPS/可讀性審計",
    )
    cps_audit_parser.add_argument("input", help="SRT 檔案路徑")
    cps_audit_parser.add_argument("--max-cps", type=float, default=17.0, help="CPS 上限 (預設: 17.0)")
    cps_audit_parser.add_argument("--max-line-length", type=int, default=22, help="單行字元上限 (預設: 22)")
    cps_audit_parser.add_argument("--max-lines", type=int, default=2, help="行數上限 (預設: 2)")
    cps_audit_parser.add_argument("--min-duration", type=int, default=1000, help="最短持續時間 ms (預設: 1000)")

    return parser


def collect_files(paths: list[str]) -> list[str]:
    """收集所有要翻譯的檔案"""
    files = []
    supported_extensions = {".srt", ".vtt", ".ass", ".ssa"}

    for path in paths:
        if os.path.isfile(path):
            ext = os.path.splitext(path)[1].lower()
            if ext in supported_extensions:
                files.append(os.path.abspath(path))
            else:
                logger.warning(f"不支援的檔案格式: {path}")
        elif os.path.isdir(path):
            for root, _, filenames in os.walk(path):
                for filename in filenames:
                    ext = os.path.splitext(filename)[1].lower()
                    if ext in supported_extensions:
                        files.append(os.path.abspath(os.path.join(root, filename)))
        else:
            logger.warning(f"路徑不存在: {path}")

    return files


def print_progress(current: int, total: int, extra_data: dict | None = None) -> None:
    """在終端顯示翻譯進度"""
    if extra_data and extra_data.get("type") == "file_conflict":
        conflict_path = extra_data["path"]
        queue = extra_data["queue"]

        if not sys.stdin.isatty():
            logger.warning(f"輸出檔案已存在，非互動環境自動改名: {conflict_path}")
            queue.put("rename")
            return

        print(f"\n輸出檔案已存在: {conflict_path}")
        print("請選擇動作: [o] 覆蓋  [r] 重新命名  [s] 跳過")
        while True:
            try:
                choice = input("請輸入 o/r/s（預設 r）: ").strip().lower()
            except EOFError:
                choice = ""

            if choice in {"", "r"}:
                queue.put("rename")
                return
            if choice == "o":
                queue.put("overwrite")
                return
            if choice == "s":
                queue.put("skip")
                return

            print("無效選項，請輸入 o、r 或 s。")

    if total <= 0:
        return

    percentage = int((current / total) * 100)
    bar_length = 40
    filled_length = int(bar_length * current / total)
    bar = "█" * filled_length + "░" * (bar_length - filled_length)

    # 使用 \r 來覆蓋同一行
    sys.stdout.write(f"\r進度: [{bar}] {percentage}% ({current}/{total})")
    sys.stdout.flush()

    if current == total:
        sys.stdout.write("\n")
        sys.stdout.flush()


def apply_translation_runtime_overrides(
    translation_service: Any,
    content_type: str | None,
    style: str | None,
    netflix_style: bool | None,
    source_lang: str | None = None,
    target_lang: str | None = None,
) -> None:
    """套用僅限本次 CLI 執行的翻譯選項覆寫。"""
    prompt_manager = getattr(translation_service, "prompt_manager", None)
    if prompt_manager is not None:
        if content_type:
            prompt_manager.current_content_type = content_type
            prompt_manager.config_manager.set_value("current_content_type", content_type, auto_save=False)
        if style:
            prompt_manager.current_style = style
            prompt_manager.config_manager.set_value("current_style", style, auto_save=False)
        if source_lang and target_lang:
            language_pair = f"{source_lang}→{target_lang}"
            if language_pair in prompt_manager.language_pairs:
                prompt_manager.current_language_pair = language_pair
                prompt_manager.config_manager.set_value("current_language_pair", language_pair, auto_save=False)
            else:
                logger.warning(f"未支援的語言對 {language_pair}，沿用 {prompt_manager.current_language_pair}")

    if netflix_style is not None:
        user_config = ConfigManager.get_instance("user")
        user_config.set_value("netflix_style_enabled", netflix_style, auto_save=False)


async def cmd_translate(args: argparse.Namespace) -> int:
    """執行翻譯命令"""
    # 設定日誌級別
    if args.quiet:
        logging.getLogger().setLevel(logging.ERROR)
    elif args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # 收集檔案
    files = collect_files(args.input)
    if not files:
        logger.error("找不到可翻譯的字幕檔案")
        return 1

    logger.info(f"找到 {len(files)} 個檔案待翻譯")

    # 取得服務
    translation_service = ServiceFactory.get_translation_service()
    model_service = ServiceFactory.get_model_service()
    apply_translation_runtime_overrides(
        translation_service,
        args.content_type,
        args.style,
        args.netflix_style,
        source_lang=args.source,
        target_lang=args.target,
    )

    # 決定模型
    model_name = args.model
    if not model_name:
        model_name = model_service.get_recommended_model("translation", args.provider)
        logger.info(f"使用推薦模型: {model_name}")

    # 設定輸出目錄（僅限本次執行，不寫回設定檔）；保留目錄結構以本次輸入檔為基準，
    # 而非 GUI 上次記住的來源資料夾
    file_service = ServiceFactory.get_file_service()
    if args.output_dir:
        output_dir = os.path.abspath(args.output_dir)
        try:
            os.makedirs(output_dir, exist_ok=True)
        except OSError as e:
            logger.error(f"無法建立輸出目錄 {output_dir}: {e}")
            return 1
        file_service.set_runtime_output_directory(output_dir)
    file_service.use_structure_base_for(files)

    display_mode = normalize_display_mode(args.display_mode)

    # 啟用指定的術語表
    if args.glossary:
        from srt_translator.core.glossary import get_glossary_manager

        glossary_manager = get_glossary_manager()
        for glossary_name in args.glossary:
            if glossary_manager.activate_glossary(glossary_name):
                logger.info(f"已啟用術語表: {glossary_name}")
            else:
                logger.warning(f"找不到術語表: {glossary_name}")

    # 翻譯每個檔案
    success_count = 0
    partial_count = 0
    fail_count = 0

    for i, file_path in enumerate(files, 1):
        filename = os.path.basename(file_path)
        logger.info(f"[{i}/{len(files)}] 翻譯: {filename}")

        try:
            # 進度回調
            progress_callback = None if args.quiet else print_progress

            success, result = await translation_service.translate_subtitle_file(
                file_path=file_path,
                source_lang=args.source,
                target_lang=args.target,
                model_name=model_name,
                parallel_requests=args.concurrency,
                display_mode=display_mode,
                llm_type=args.provider,
                progress_callback=progress_callback,
                use_structure_text=args.structure_text,
                use_cache=not args.no_cache,
            )

            counts = translation_service.last_file_counts
            if success and counts["failed"] > 0:
                logger.warning(
                    f"⚠ 部分完成: {result}（成功 {counts['successful']}/{counts['total']}，失敗 {counts['failed']}）"
                )
                partial_count += 1
            elif success:
                logger.info(f"✓ 完成: {result}")
                success_count += 1
            else:
                logger.error(f"✗ 失敗: {result}")
                fail_count += 1

        except Exception as e:
            logger.error(f"✗ 翻譯失敗: {format_exception(e)}")
            fail_count += 1

    # 顯示摘要
    logger.info(f"\n翻譯完成: 成功 {success_count} 個, 部分完成 {partial_count} 個, 失敗 {fail_count} 個")

    # 清理資源
    ServiceFactory.reset_services()

    return 0 if fail_count == 0 and partial_count == 0 else 1


async def cmd_models(args: argparse.Namespace) -> int:
    """列出可用模型"""
    model_service = ServiceFactory.get_model_service()

    try:
        models = await model_service.get_available_models(args.provider)
        if models:
            print(f"\n{args.provider} 可用模型:")
            print("-" * 40)
            for model in models:
                print(f"  • {model}")
            print()
        else:
            print(f"\n{args.provider} 沒有可用的模型")
    except Exception as e:
        logger.error(f"無法取得模型列表: {format_exception(e)}")
        return 1
    finally:
        ServiceFactory.reset_services()

    return 0


def cmd_cache(args: argparse.Namespace) -> int:
    """管理快取"""
    cache_service = ServiceFactory.get_cache_service()

    try:
        if args.stats:
            stats = cache_service.get_cache_stats()
            print("\n快取統計:")
            print("-" * 40)
            print(f"  總筆數: {stats.get('total_entries', 0)}")
            print(f"  資料庫大小: {stats.get('db_size_mb', 0):.2f} MB")
            print(f"  最近使用: {stats.get('last_used', 'N/A')}")
            print()

        elif args.clear:
            confirm = input("確定要清除所有快取嗎？(y/N): ")
            if confirm.lower() == "y":
                cache_service.clear_all_cache()
                print("快取已清除")
            else:
                print("取消操作")

        elif args.optimize:
            cache_service.optimize_database()
            print("快取資料庫已最佳化")

        elif args.export:
            cache_service.export_cache(args.export)
            print(f"快取已匯出至: {args.export}")

        elif args.import_file:
            cache_service.import_cache(args.import_file)
            print(f"快取已從 {args.import_file} 匯入")

    except Exception as e:
        logger.error(f"快取操作失敗: {format_exception(e)}")
        return 1
    finally:
        ServiceFactory.reset_services()

    return 0


def cmd_config(args: argparse.Namespace) -> int:
    """顯示或設定配置"""
    user_config = ConfigManager.get_instance("user")

    if args.show:
        config = user_config.get_config()
        print("\n目前配置:")
        print("-" * 40)
        for key, value in config.items():
            print(f"  {key}: {value}")
        print()

    elif args.set:
        key, value = args.set
        # 嘗試轉換數值
        if value.isdigit():
            value = int(value)
        elif value.lower() in ("true", "false"):
            value = value.lower() == "true"

        user_config.set_value(key, value)
        print(f"已設定 {key} = {value}")

    return 0


def cmd_glossary(args: argparse.Namespace) -> int:
    """管理術語表"""
    from srt_translator.core.glossary import get_glossary_manager

    manager = get_glossary_manager()

    if args.glossary_command is None:
        print("請指定術語表操作，使用 --help 查看可用選項")
        return 1

    if args.glossary_command == "list":
        glossaries = manager.list_glossaries()
        if glossaries:
            print("\n術語表列表:")
            print("-" * 50)
            for name in glossaries:
                glossary = manager.get_glossary(name)
                if glossary:
                    active = "✓" if name in manager.get_active_glossaries() else " "
                    print(f"  [{active}] {name} ({len(glossary.entries)} 條目)")
                    if glossary.source_lang or glossary.target_lang:
                        print(f"      {glossary.source_lang} → {glossary.target_lang}")
            print()
        else:
            print("\n目前沒有任何術語表\n")

    elif args.glossary_command == "create":
        try:
            glossary = manager.create_glossary(
                name=args.name,
                source_lang=args.source,
                target_lang=args.target,
                description=args.description,
            )
            print(f"已建立術語表: {glossary.name}")
        except ValueError as e:
            logger.error(str(e))
            return 1

    elif args.glossary_command == "show":
        glossary = manager.get_glossary(args.name)
        if not glossary:
            logger.error(f"找不到術語表: {args.name}")
            return 1

        print(f"\n術語表: {glossary.name}")
        print("-" * 50)
        if glossary.description:
            print(f"說明: {glossary.description}")
        if glossary.source_lang:
            print(f"來源語言: {glossary.source_lang}")
        if glossary.target_lang:
            print(f"目標語言: {glossary.target_lang}")
        print(f"條目數: {len(glossary.entries)}")
        print()

        if glossary.entries:
            print("條目:")
            for entry in glossary.entries.values():
                line = f"  {entry.source} → {entry.target}"
                if entry.category:
                    line += f" [{entry.category}]"
                print(line)
        print()

    elif args.glossary_command == "add":
        if manager.add_entry_to_glossary(
            glossary_name=args.glossary,
            source=args.source,
            target=args.target,
            category=args.category,
            notes=args.notes,
        ):
            print(f"已新增術語: {args.source} → {args.target}")
        else:
            logger.error(f"找不到術語表: {args.glossary}")
            return 1

    elif args.glossary_command == "remove":
        if manager.remove_entry_from_glossary(args.glossary, args.source):
            print(f"已移除術語: {args.source}")
        else:
            logger.error(f"找不到術語或術語表: {args.glossary}/{args.source}")
            return 1

    elif args.glossary_command == "delete":
        confirm = input(f"確定要刪除術語表 '{args.name}' 嗎？(y/N): ")
        if confirm.lower() == "y":
            if manager.delete_glossary(args.name):
                print(f"已刪除術語表: {args.name}")
            else:
                logger.error(f"找不到術語表: {args.name}")
                return 1
        else:
            print("取消操作")

    elif args.glossary_command == "import":
        name = getattr(args, "name", None) or ""
        glossary = manager.import_glossary(args.file, name=name)
        if glossary:
            print(f"已匯入術語表: {glossary.name} ({len(glossary.entries)} 條目)")
        else:
            return 1

    elif args.glossary_command == "export":
        if manager.export_glossary(args.name, args.file, args.format):
            print(f"已匯出術語表到: {args.file}")
        else:
            return 1

    elif args.glossary_command == "activate":
        if manager.activate_glossary(args.name):
            print(f"已啟用術語表: {args.name}")
        else:
            logger.error(f"找不到術語表: {args.name}")
            return 1

    elif args.glossary_command == "deactivate":
        if manager.deactivate_glossary(args.name):
            print(f"已停用術語表: {args.name}")
        else:
            logger.error(f"術語表未啟用或不存在: {args.name}")
            return 1

    return 0


def cmd_prompt(args: argparse.Namespace) -> int:
    """管理提示詞。"""
    prompt_manager = PromptManager.get_instance()

    if args.prompt_command is None:
        print("請指定提示詞操作，使用 --help 查看可用選項")
        return 1

    try:
        if args.prompt_command == "show":
            print(prompt_manager.get_prompt(args.provider, args.content_type))
            return 0

        if args.prompt_command == "set":
            prompt_text = args.text
            if args.file:
                with open(args.file, encoding="utf-8") as prompt_file:
                    prompt_text = prompt_file.read()

            if prompt_text is None:
                logger.error("未提供提示詞內容")
                return 1

            prompt_manager.set_prompt(prompt_text, args.provider, args.content_type)
            resolved_content_type = args.content_type or prompt_manager.current_content_type
            print(f"已更新 {resolved_content_type}/{args.provider} 提示詞")
            return 0

        if args.prompt_command == "reset":
            if prompt_manager.reset_to_default(args.provider, args.content_type):
                resolved_content_type = args.content_type or prompt_manager.current_content_type
                print(f"已重置 {resolved_content_type}/{args.provider} 提示詞為預設值")
                return 0
            logger.error("提示詞重置失敗")
            return 1

        if args.prompt_command == "export":
            result = prompt_manager.export_prompt(args.content_type, args.provider, file_path=args.output)
            if result:
                print(f"提示詞已匯出到: {result}")
                return 0
            logger.error("提示詞匯出失敗")
            return 1

        if args.prompt_command == "import":
            if prompt_manager.import_prompt(args.file):
                print(f"已匯入提示詞: {args.file}")
                return 0
            logger.error("提示詞匯入失敗")
            return 1

    except OSError as e:
        logger.error(f"提示詞檔案操作失敗: {format_exception(e)}")
        return 1
    except Exception as e:
        logger.error(f"提示詞操作失敗: {format_exception(e)}")
        return 1

    print("請指定有效的提示詞操作，使用 --help 查看可用選項")
    return 1


def cmd_version() -> int:
    """顯示版本資訊"""
    print(f"SRT Subtitle Translator v{get_app_version()}")
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    """執行提取命令"""
    from srt_translator.tools.srt_tools import extract

    try:
        structure_path, text_path = extract(
            args.input,
            output_prefix=args.output_prefix,
        )
        print(f"結構檔案: {structure_path}")
        print(f"文本檔案: {text_path}")
        return 0
    except Exception as e:
        logger.error("提取失敗: %s", e)
        print(f"錯誤: {e}")
        return 1


def cmd_assemble(args: argparse.Namespace) -> int:
    """執行組合命令"""
    from srt_translator.tools.srt_tools import assemble

    try:
        text_suffix = args.text_file if args.text_file else "_translated_text.txt"
        output = assemble(
            args.prefix,
            text_suffix=text_suffix,
            output_path=args.output,
        )
        print(f"輸出檔案: {output}")
        return 0
    except Exception as e:
        logger.error("組合失敗: %s", e)
        print(f"錯誤: {e}")
        return 1


def cmd_qa(args: argparse.Namespace) -> int:
    """執行 QA 驗證命令"""
    from srt_translator.tools.srt_tools import cps_audit, qa

    try:
        result = qa(args.source, args.target)
        print(f"來源字幕: {result.source_count} 個")
        print(f"目標字幕: {result.target_count} 個")

        if result.errors:
            print("\n錯誤:")
            for err in result.errors:
                print(f"  - {err}")
        if result.warnings:
            print("\n警告:")
            for warn in result.warnings:
                print(f"  - {warn}")

        if result.is_valid:
            if args.strict and result.warnings:
                print("\nQA 失敗（嚴格模式：有警告）")
            else:
                print("\nQA 通過")
        else:
            print("\nQA 失敗")

        # 附加 CPS 審計
        if args.cps:
            print("\n--- CPS/可讀性審計 ---")
            report = cps_audit(
                args.target,
                max_cps=args.max_cps,
                max_line_length=args.max_line_length,
            )
            _print_cps_report(report)

        is_failed = not result.is_valid or (args.strict and result.warnings)
        return 1 if is_failed else 0
    except Exception as e:
        logger.error("QA 驗證失敗: %s", e)
        print(f"錯誤: {e}")
        return 1


def cmd_cps_audit(args: argparse.Namespace) -> int:
    """執行 CPS 審計命令"""
    from srt_translator.tools.srt_tools import cps_audit

    try:
        report = cps_audit(
            args.input,
            max_cps=args.max_cps,
            max_line_length=args.max_line_length,
            max_lines=args.max_lines,
            min_duration_ms=args.min_duration,
        )
        _print_cps_report(report)
        return 0 if report.problematic_count == 0 else 1
    except Exception as e:
        logger.error("CPS 審計失敗: %s", e)
        print(f"錯誤: {e}")
        return 1


def _print_cps_report(report: Any) -> None:
    """輸出 CPS 審計報告"""
    print(f"總字幕數: {report.total_subtitles}")
    print(f"問題字幕: {report.problematic_count}")
    print(f"平均 CPS: {report.avg_cps}")
    print(f"最高 CPS: {report.max_cps}")
    if report.summary:
        print("\n問題統計:")
        for key, count in report.summary.items():
            if count > 0:
                print(f"  {key}: {count}")
    if report.entries:
        print(f"\n問題字幕詳情 (前 {min(20, len(report.entries))} 筆):")
        for entry in report.entries[:20]:
            issues_str = ", ".join(entry.issues)
            print(f"  #{entry.index} [{issues_str}] {entry.text}")


def main(argv: list[str] | None = None) -> int:
    """CLI 主程式入口"""
    parser = create_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    # 確保必要目錄存在
    for directory in ["data", "config", "logs"]:
        os.makedirs(directory, exist_ok=True)

    # 執行對應命令
    if args.command == "translate":
        return asyncio.run(cmd_translate(args))
    elif args.command == "models":
        return asyncio.run(cmd_models(args))
    elif args.command == "cache":
        return cmd_cache(args)
    elif args.command == "config":
        return cmd_config(args)
    elif args.command == "glossary":
        return cmd_glossary(args)
    elif args.command == "prompt":
        return cmd_prompt(args)
    elif args.command == "version":
        return cmd_version()
    elif args.command == "extract":
        return cmd_extract(args)
    elif args.command == "assemble":
        return cmd_assemble(args)
    elif args.command == "qa":
        return cmd_qa(args)
    elif args.command == "cps-audit":
        return cmd_cps_audit(args)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
