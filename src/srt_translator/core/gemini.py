"""Gemini Developer API 的模型、版本與翻譯參數。"""

import os
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from google.genai.types import GenerateContentConfigDict, HttpOptionsDict

DEFAULT_MODEL = "gemini-3.5-flash-lite"


def api_version() -> str:
    """正式版優先，允許 SDK 的 beta 簡寫。"""
    version = os.getenv("GOOGLE_GENAI_API_VERSION") or "v1"
    if version == "beta":
        return "v1beta"
    if version not in {"v1", "v1beta", "v1alpha"}:
        raise ValueError("GOOGLE_GENAI_API_VERSION 僅支援 v1、beta、v1beta、v1alpha")
    return version


def http_options() -> "HttpOptionsDict":
    # 重試交給翻譯層，避免與 SDK 疊加。
    return {"api_version": api_version(), "retry_options": {"attempts": 1}, "timeout": 120000}


def translation_limit(lines: int) -> int:
    """預留推理空間，依字幕行數放寬上限。"""
    return max(512, 256 + min(30, lines) * 80)


def generation_config(model: str, limit: int) -> "GenerateContentConfigDict":
    from google.genai.types import ThinkingLevel

    options: GenerateContentConfigDict = {"max_output_tokens": limit}
    if model in {DEFAULT_MODEL, "gemini-3.1-flash-lite"}:
        options["thinking_config"] = {"thinking_level": ThinkingLevel.MINIMAL}
    elif model == "gemini-3.8-flash":
        options["thinking_config"] = {"thinking_level": ThinkingLevel.LOW}
    return options


def pricing() -> dict[str, dict[str, float]]:
    """標準文字每 token 美元單價，包含 3.8 Flash 限時折扣。"""
    discount = 0.5 if datetime.now(UTC).year == 2026 else 1.0
    return {
        DEFAULT_MODEL: {"input": 0.30e-6, "output": 2.50e-6},
        "gemini-3.1-flash-lite": {"input": 0.25e-6, "output": 1.50e-6},
        "gemini-3.8-flash": {"input": 1.50e-6 * discount, "output": 7.50e-6 * discount},
    }
