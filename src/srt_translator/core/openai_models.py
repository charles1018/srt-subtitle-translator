"""OpenAI 模型探索、連線測試與字幕翻譯共用的參數。"""

import re
from typing import Any


def is_translation_model(model: str) -> bool:
    """排除已停用的舊模型、日期快照及非文字模型。"""
    return (
        model.startswith(("gpt-4.1", "gpt-4o", "gpt-5", "gpt-6"))
        and model not in {"gpt-4.1-nano", "gpt-5-nano", "gpt-5-pro"}
        and not re.search(r"-\d{4}$|-\d{4}-\d{2}-\d{2}$", model)
        and not any(part in model for part in ("audio", "realtime", "transcribe", "tts", "search", "image"))
    )


def uses_completion_tokens(model: str) -> bool:
    return bool(re.match(r"^(?:gpt-[56](?:\.\d+)?|o[134])(?:[-_]|$)", model.strip().lower()))


def request_options(model: str, limit: int, temperature: float | None = None) -> dict[str, Any]:
    """其他推理模型使用 API 預設取樣設定，避免不支援的 temperature。"""
    modern = uses_completion_tokens(model)
    options: dict[str, Any] = {"max_completion_tokens" if modern else "max_tokens": limit}
    if model == "gpt-6-luna" or model.startswith("gpt-6-luna-20"):
        options["reasoning_effort"] = "none"
    elif modern:
        return options
    if temperature is not None:
        options["temperature"] = temperature
    return options
