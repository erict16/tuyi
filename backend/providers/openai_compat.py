"""OpenAI-compatible chat completions (DeepSeek, 通义-compatible gateways, etc.)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from backend.config import open_endpoint
from backend.languages import language_name
from backend.providers.base import TranslationProvider, TranslationProviderError

DEFAULT_BASE = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"
PROBE_TIMEOUT = 2.0
TRANSLATE_TIMEOUT = 15.0
UNREACHABLE = "无法连接自定义接口"


def openai_reachable(base_url: str = "", timeout: float = PROBE_TIMEOUT) -> bool:
    target = (base_url or "").strip().rstrip("/")
    if not target:
        return False
    try:
        open_endpoint(f"{target}/models", timeout=timeout)
        return True
    except urllib.error.HTTPError as exc:
        try:
            exc.read()
        except Exception:
            pass
        # 4xx: host is up (bad key / missing route). 5xx: proxy or gateway, treat as down.
        return 400 <= int(getattr(exc, "code", 0) or 0) < 500
    except Exception:
        return False


class OpenAICompatProvider(TranslationProvider):
    name = "openai"
    needs_key = True

    def __init__(self, api_key: str, base_url: str = "", model: str = ""):
        self.api_key = (api_key or "").strip()
        self.base_url = (base_url or "").strip().rstrip("/")
        self.model = (model or DEFAULT_MODEL).strip()
        if not self.base_url:
            error = TranslationProviderError("请配置自定义接口地址")
            error.retryable = False
            raise error
        from backend.config import intranet_url
        if not self.api_key and not intranet_url(self.base_url):
            error = TranslationProviderError("请配置自定义接口的 API Key")
            error.retryable = False
            raise error

    def translate_text(self, text: str, source_lang: str, target_lang: str) -> str:
        src = language_name(source_lang)
        tgt = language_name(target_lang)
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"You are a CAD drawing translator. Translate from {src} to {tgt}. "
                        "Return only the translation, no quotes, no notes. "
                        "Keep numbers, drawing IDs, and units unchanged."
                    ),
                },
                {"role": "user", "content": text},
            ],
        }
        url = f"{self.base_url}/chat/completions"
        request = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}),
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with open_endpoint(request, timeout=TRANSLATE_TIMEOUT) as response:
                body = json.loads(response.read().decode("utf-8"))
            return body["choices"][0]["message"]["content"].strip()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            error = TranslationProviderError("OpenAI 兼容接口失败")
            error.retryable = exc.code not in {400, 401, 403}
            raise error from exc
        except (OSError, TimeoutError):
            error = TranslationProviderError(UNREACHABLE)
            error.retryable = False
            raise error
        except (KeyError, IndexError, TypeError, json.JSONDecodeError):
            error = TranslationProviderError("自定义接口返回无法读取")
            error.retryable = False
            raise error
