//! 模型選擇與列表（對等 Python `core/models.py` 中 CLI 會用到的部分）。
//!
//! Google 模型列表與 Python 版相同，不額外送出生成請求。

use std::path::Path;
use std::time::Duration;

use serde_json::Value;

/// 載入指定目錄的 `.env`（不覆寫既有環境變數）；GUI 啟動時以資料目錄呼叫。
pub fn load_dotenv_in(dir: &Path) {
    let _ = dotenvy::from_path(dir.join(".env"));
}

/// 載入 API 金鑰：環境變數優先，其次為目前目錄的 `.env`（不覆寫既有環境變數）。
pub fn load_api_key(provider: &str) -> Option<String> {
    let _ = dotenvy::dotenv();
    let vars: &[&str] = match provider {
        "openai" => &["OPENAI_API_KEY"],
        "google" => &["GOOGLE_API_KEY", "GEMINI_API_KEY"],
        _ => &[],
    };
    vars.iter().find_map(|v| std::env::var(v).ok().map(|s| s.trim().to_string()).filter(|s| !s.is_empty()))
}

/// 翻譯任務的推薦模型。
pub fn recommended_model(provider: &str) -> &'static str {
    match provider {
        "openai" => "gpt-6-luna",
        "google" => GOOGLE_MODELS[0],
        _ => "Hy-MT2-7B-Q4_K_M",
    }
}

const OPENAI_PRIORITY: [&str; 4] = ["gpt-6-luna", "gpt-4.1-mini", "gpt-4.1", "gpt-4o"];

const GOOGLE_MODELS: [&str; 3] = ["gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"];

fn google_version(value: &str) -> Result<&'static str, &'static str> {
    match value {
        "" | "v1" => Ok("v1"),
        "beta" | "v1beta" => Ok("v1beta"),
        "v1alpha" => Ok("v1alpha"),
        _ => Err("GOOGLE_GENAI_API_VERSION 僅支援 v1、beta、v1beta、v1alpha"),
    }
}

pub(crate) fn google_url(base: &str, model: &str) -> Result<String, &'static str> {
    let version = google_version(&std::env::var("GOOGLE_GENAI_API_VERSION").unwrap_or_default())?;
    Ok(format!("{}/{version}/models/{model}:generateContent", base.trim_end_matches('/')))
}

/// 依字幕行數設定輸出上限，並為推理保留空間。
pub fn google_translation_config(model: &str, lines: i64) -> Value {
    google_config(model, (256 + lines.clamp(1, 30) * 80).max(512))
}

fn google_config(model: &str, limit: i64) -> Value {
    let mut cfg = serde_json::json!({"maxOutputTokens": limit});
    let level = match model {
        "gemini-3.5-flash-lite" | "gemini-3.1-flash-lite" => "MINIMAL",
        "gemini-3.8-flash" => "LOW",
        _ => return cfg,
    };
    cfg["thinkingConfig"] = serde_json::json!({"thinkingLevel": level});
    cfg
}

/// 僅列出帳號回傳的文字模型，排除舊模型和日期快照。
pub fn filter_openai_models(ids: &[String]) -> Vec<String> {
    static DATED: std::sync::LazyLock<fancy_regex::Regex> =
        std::sync::LazyLock::new(|| fancy_regex::Regex::new(r"-\d{4}(-\d{2}-\d{2})?$").unwrap());
    let mut models: Vec<_> = ids
        .iter()
        .filter(|id| {
            ["gpt-4.1", "gpt-4o", "gpt-5", "gpt-6"].iter().any(|p| id.starts_with(p))
                && !matches!(id.as_str(), "gpt-4.1-nano" | "gpt-5-nano" | "gpt-5-pro")
                && !DATED.is_match(id).unwrap_or(false)
                && !["audio", "realtime", "transcribe", "tts", "search", "image"].iter().any(|p| id.contains(p))
        })
        .cloned()
        .collect();
    models.sort_by_key(|id| OPENAI_PRIORITY.iter().position(|m| m == id).unwrap_or(OPENAI_PRIORITY.len()));
    models
}

async fn get_json(http: &reqwest::Client, url: &str, bearer: Option<&str>) -> Option<Value> {
    let mut req = http.get(url).timeout(Duration::from_secs(5));
    if let Some(key) = bearer {
        req = req.bearer_auth(key);
    }
    let resp = req.send().await.ok()?;
    if !resp.status().is_success() {
        return None;
    }
    resp.json().await.ok()
}

/// 列出 provider 可用模型 id；llama-server 未連線時回傳 `llama-server-offline`。
pub async fn list_models(provider: &str, llamacpp_url: &str, api_key: Option<&str>) -> Vec<String> {
    let http = reqwest::Client::new();
    match provider {
        "llamacpp" => {
            let base = llamacpp_url.trim_end_matches('/');
            let base = base.strip_suffix("/v1").unwrap_or(base);
            let models = get_json(&http, &format!("{base}/v1/models"), None).await;
            let mut ids: Vec<String> = models
                .as_ref()
                .and_then(|m| m["data"].as_array())
                .map(|data| data.iter().filter_map(|d| d["id"].as_str().map(str::to_string)).collect())
                .unwrap_or_default();
            if ids.is_empty() {
                if let Some(path) = get_json(&http, &format!("{base}/props"), None)
                    .await
                    .and_then(|p| p["model_path"].as_str().map(str::to_string))
                    .filter(|p| !p.is_empty())
                {
                    ids.push(path.rsplit('/').next().unwrap_or(&path).to_string());
                }
            }
            if ids.is_empty() {
                vec!["llama-server-offline".into()]
            } else {
                ids
            }
        }
        "openai" => {
            let Some(key) = api_key else { return vec!["gpt-6-luna".into()] };
            match get_json(&http, "https://api.openai.com/v1/models", Some(key)).await {
                Some(v) => {
                    let ids: Vec<String> = v["data"]
                        .as_array()
                        .map(|d| d.iter().filter_map(|m| m["id"].as_str().map(str::to_string)).collect())
                        .unwrap_or_default();
                    filter_openai_models(&ids)
                }
                None => vec!["gpt-6-luna".into()],
            }
        }
        "google" if api_key.is_some() => GOOGLE_MODELS.iter().map(|s| s.to_string()).collect(),
        _ => Vec::new(),
    }
}

/// 網路連線檢查（Python `check_internet_connection`：3 秒內能否連上 8.8.8.8:53）。
pub async fn check_internet_connection() -> bool {
    tokio::task::spawn_blocking(|| {
        std::net::TcpStream::connect_timeout(&([8, 8, 8, 8], 53).into(), Duration::from_secs(3)).is_ok()
    })
    .await
    .unwrap_or(false)
}

pub const OPENAI_API_BASE: &str = "https://api.openai.com/v1";
pub const GOOGLE_API_BASE: &str = "https://generativelanguage.googleapis.com";

/// 以一個極短請求測試模型可用性，回傳 (是否成功, 訊息)（Python `ModelManager.test_model_connection`）。
pub async fn test_model_connection(
    provider: &str,
    model: &str,
    llamacpp_url: &str,
    api_key: Option<&str>,
) -> (bool, String) {
    test_model_connection_at(provider, model, llamacpp_url, api_key, OPENAI_API_BASE, GOOGLE_API_BASE).await
}

/// 同 [`test_model_connection`]，可指定 OpenAI / Google 端點（測試用）。
///
/// 與 Python 的差異：錯誤細節文字來自 HTTP 回應本文（Python 為 SDK 例外字串）；OpenAI 不做 SDK 的自動重試。
pub async fn test_model_connection_at(
    provider: &str,
    model: &str,
    llamacpp_url: &str,
    api_key: Option<&str>,
    openai_base: &str,
    google_base: &str,
) -> (bool, String) {
    let http = reqwest::Client::new();
    let hello = serde_json::json!([{"role": "user", "content": "Hello"}]);
    match provider {
        "llamacpp" => {
            let base = llamacpp_url.trim_end_matches('/');
            let base = base.strip_suffix("/v1").unwrap_or(base);
            let body = serde_json::json!({"model": model, "messages": hello, "max_tokens": 5, "temperature": 0});
            let sent = http
                .post(format!("{base}/v1/chat/completions"))
                .json(&body)
                .timeout(Duration::from_secs(15))
                .send()
                .await;
            match sent {
                Ok(r) if r.status().is_success() => (true, "模型回應正常".into()),
                Ok(r) => {
                    let status = r.status().as_u16();
                    let detail = r.text().await.unwrap_or_default().trim().to_string();
                    if detail.is_empty() {
                        (false, format!("模型回應失敗: {status}"))
                    } else {
                        (false, format!("模型回應失敗: {status} - {detail}"))
                    }
                }
                Err(e) if e.is_timeout() => {
                    (false, "連線逾時，請確認 llama-server 已啟動、模型已載入完成，或提高 request_timeout".into())
                }
                Err(e) => (false, format!("連線失敗: {e}")),
            }
        }
        "openai" => {
            let Some(key) = api_key.filter(|k| !k.is_empty()) else { return (false, "未提供 API 金鑰".into()) };
            let mut body = crate::client::profiles::openai_options(model, 5, None);
            body.insert("model".into(), model.into());
            body.insert("messages".into(), hello);
            let sent = http
                .post(format!("{}/chat/completions", openai_base.trim_end_matches('/')))
                .bearer_auth(key)
                .json(&body)
                .timeout(Duration::from_secs(60))
                .send()
                .await;
            let r = match sent {
                Ok(r) => r,
                Err(e) => return (false, format!("測試連線時發生錯誤: {e}")),
            };
            let status = r.status().as_u16();
            let text = r.text().await.unwrap_or_default();
            match status {
                200..=299 => {
                    let has_choice = serde_json::from_str::<Value>(&text)
                        .ok()
                        .and_then(|v| v["choices"].as_array().map(|c| !c.is_empty()))
                        .unwrap_or(false);
                    if has_choice {
                        (true, "模型回應正常".into())
                    } else {
                        (false, "模型回應格式異常".into())
                    }
                }
                429 => (false, "達到 API 速率限制，請稍後再試".into()),
                401 => (false, "API 金鑰無效或認證失敗".into()),
                404 => (false, format!("模型 {model} 不存在或不可用")),
                400 if text.contains("does not exist") => (false, format!("模型 {model} 不存在或不可用")),
                400 => (false, format!("請求錯誤: Error code: {status} - {text}")),
                _ => (false, format!("測試連線時發生錯誤: Error code: {status} - {text}")),
            }
        }
        "google" => {
            let Some(key) = api_key.filter(|k| !k.is_empty()) else { return (false, "未提供 API 金鑰".into()) };
            let url = match google_url(google_base, model) {
                Ok(url) => url,
                Err(e) => return (false, e.into()),
            };
            let body = serde_json::json!({"contents": [{"role": "user", "parts": [{"text": "Hello"}]}], "generationConfig": google_config(model, 256)});
            let sent =
                http.post(url).header("x-goog-api-key", key).json(&body).timeout(Duration::from_secs(60)).send().await;
            let (status, text) = match sent {
                Ok(r) => (r.status().as_u16(), r.text().await.unwrap_or_default()),
                Err(e) => return (false, format!("測試連線時發生錯誤: {e}")),
            };
            if (200..300).contains(&status) {
                let has_text = serde_json::from_str::<Value>(&text)
                    .ok()
                    .and_then(|v| v["candidates"][0]["content"]["parts"][0]["text"].as_str().map(|t| !t.is_empty()))
                    .unwrap_or(false);
                return if has_text {
                    (true, "模型回應正常".into())
                } else {
                    (false, "模型回應格式異常".into())
                };
            }
            let error = format!("{status} {text}");
            let lower = error.to_lowercase();
            if ["authentication", "invalid api key", "api_key"].iter().any(|n| lower.contains(n)) {
                (false, "API 金鑰無效或認證失敗".into())
            } else if ["rate limit", "quota"].iter().any(|n| lower.contains(n)) {
                (false, "達到 API 速率限制，請稍後再試".into())
            } else if status == 404 || ["not found", "no such model"].iter().any(|n| lower.contains(n)) {
                (false, format!("模型 {model} 不存在或不可用"))
            } else {
                (false, format!("測試連線時發生錯誤: {error}"))
            }
        }
        _ => (false, format!("不支援的提供者: {provider}")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn google_versions() {
        assert_eq!(google_version(""), Ok("v1"));
        assert_eq!(google_version("beta"), Ok("v1beta"));
        assert_eq!(google_version("v1beta"), Ok("v1beta"));
        assert!(google_version("../").is_err());
        assert_eq!(google_config("gemini-3.8-flash", 512)["thinkingConfig"]["thinkingLevel"], "LOW");
    }

    #[test]
    fn openai_filtering() {
        let ids: Vec<String> = [
            "gpt-4o",
            "gpt-3.5-turbo-0301",
            "whisper-1",
            "gpt-4.1-mini",
            "gpt-5",
            "gpt-6-luna",
            "gpt-4.1-nano",
            "gpt-6-luna-2026-09-01",
        ]
        .iter()
        .map(|s| s.to_string())
        .collect();
        assert_eq!(filter_openai_models(&ids), vec!["gpt-6-luna", "gpt-4.1-mini", "gpt-4o", "gpt-5"]);
    }
}
