"""透過本機 HTTP 驗證實際 Google SDK 的版本路徑、請求和回應。"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from srt_translator.core import gemini
from srt_translator.core.models import ModelManager
from srt_translator.translation.client import TranslationClient
from srt_translator.utils.errors import TranslationError


@pytest.mark.asyncio
# google-genai 3.11.1 內部繼承 aiohttp.ClientSession，僅忽略此第三方警告。
@pytest.mark.filterwarnings(
    "ignore:Inheritance class AiohttpClientSession from ClientSession is discouraged:DeprecationWarning:google.genai._api_client"
)
@pytest.mark.parametrize(("override", "version"), [("", "v1"), ("beta", "v1beta"), ("v1beta", "v1beta")])
async def test_google_sdk_translation_and_probe(monkeypatch, override, version):
    monkeypatch.setenv("GOOGLE_GENAI_API_VERSION", override)
    requests = []

    async def respond(request):
        requests.append((request.path, await request.json()))
        return web.json_response(
            {
                "candidates": [{"content": {"role": "model", "parts": [{"text": "你好"}]}, "finishReason": "STOP"}],
                "usageMetadata": {
                    "promptTokenCount": 20,
                    "candidatesTokenCount": 2,
                    "thoughtsTokenCount": 3,
                    "totalTokenCount": 25,
                },
            }
        )

    app = web.Application()
    app.router.add_post("/{path:.*}", respond)
    async with TestServer(app) as server:
        opts = {**gemini.http_options(), "base_url": str(server.make_url("/"))}
        monkeypatch.setattr(gemini, "http_options", lambda: opts)
        manager = ModelManager.__new__(ModelManager)
        model = gemini.DEFAULT_MODEL
        ok, msg = await manager._test_google_connection(model, "fake-key")
        assert ok, msg
        with (
            patch("srt_translator.translation.client.CacheManager"),
            patch("srt_translator.translation.client.PromptManager"),
        ):
            async with TranslationClient("google", api_key="fake-key") as client:
                result = await client._translate_with_google([{"role": "user", "content": "[BATCH: 10 lines]"}], model)
                assert result == "你好"
                assert client.metrics.total_tokens == 25
                assert client.metrics.total_cost == pytest.approx(18.5e-6)

    assert len(requests) == 2
    for (path, body), limit in zip(requests, (256, 1056), strict=True):
        assert path == f"/{version}/models/{model}:generateContent"
        config = body["generationConfig"]
        assert config["maxOutputTokens"] == limit
        assert "temperature" not in config
        assert config["thinkingConfig"] in ({"thinking_level": "MINIMAL"}, {"thinkingLevel": "MINIMAL"})


@pytest.mark.asyncio
async def test_google_truncated_translation_is_rejected():
    client = TranslationClient.__new__(TranslationClient)
    client.google_client = MagicMock()
    client.google_client.aio.models.generate_content = AsyncMock(
        return_value=MagicMock(text="半句", candidates=[MagicMock(finish_reason="MAX_TOKENS")], usage_metadata=None)
    )
    with pytest.raises(TranslationError, match="truncated"):
        await client._translate_with_google([], gemini.DEFAULT_MODEL)


@pytest.mark.asyncio
async def test_google_invalid_model_does_not_retry():
    client = TranslationClient.__new__(TranslationClient)
    client.llm_type = "google"
    error = Exception("NOT_FOUND")
    error.code = 404
    client.translate_text = AsyncMock(side_effect=error)
    result = await client.translate_with_retry("Hello", [], "missing")
    assert result.startswith("[翻譯錯誤: Google HTTP 404")
    client.translate_text.assert_awaited_once()


@pytest.mark.asyncio
async def test_google_model_list_never_generates_content(tmp_path):
    manager = ModelManager(str(tmp_path / "model_config.json"))
    with patch("srt_translator.core.models.genai.Client") as sdk:
        assert await manager._get_google_models_async("") == []
        models = await manager._get_google_models_async("fake-key")
        sdk.assert_not_called()
    assert [m.id for m in models] == [gemini.DEFAULT_MODEL, "gemini-3.8-flash", "gemini-3.1-flash-lite"]
    assert manager.get_recommended_model("translation", "google").id == gemini.DEFAULT_MODEL
    assert gemini.generation_config("gemini-3.8-flash", 512)["thinking_config"]["thinking_level"] == "LOW"
