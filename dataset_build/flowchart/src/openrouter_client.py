from __future__ import annotations

import json
import os
import urllib.request
from typing import Any


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def load_openrouter_settings() -> dict[str, Any]:
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY is not set")
    return {
        "api_key": api_key,
        "base_url": os.environ.get("OPENROUTER_BASE_URL", OPENROUTER_BASE_URL).strip() or OPENROUTER_BASE_URL,
        "site_url": os.environ.get("OPENROUTER_SITE_URL", "").strip(),
        "app_name": os.environ.get("OPENROUTER_APP_NAME", "design-doc-generator").strip() or "design-doc-generator",
        "primary_model": os.environ.get("OPENROUTER_MODEL", "").strip(),
        "fallback_models": _parse_csv_env(os.environ.get("OPENROUTER_FALLBACK_MODELS", "")),
    }


def chat_completion(
    *,
    model: str,
    messages: list[dict[str, str]],
    fallback_models: list[str] | None = None,
    temperature: float = 0.1,
    max_tokens: int = 4000,
    response_format: dict[str, Any] | None = None,
) -> dict[str, Any]:
    settings = load_openrouter_settings()
    headers = {
        "Authorization": f"Bearer {settings['api_key']}",
        "Content-Type": "application/json",
    }
    if settings["site_url"]:
        headers["HTTP-Referer"] = settings["site_url"]
    if settings["app_name"]:
        headers["X-OpenRouter-Title"] = settings["app_name"]

    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if fallback_models:
        body["models"] = fallback_models
    if response_format:
        body["response_format"] = response_format
    if os.environ.get("OPENROUTER_DISABLE_REASONING", "1").strip().lower() not in {"0", "false", "no"}:
        body["reasoning"] = {"effort": "none", "exclude": True}
        body["reasoning_effort"] = "none"
    timeout = float(os.environ.get("OPENROUTER_TIMEOUT_SECONDS", "300"))

    request = urllib.request.Request(
        url=f"{settings['base_url'].rstrip('/')}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def extract_text_content(response: dict[str, Any]) -> str:
    choices = response.get("choices", [])
    if not choices:
        return ""
    message = choices[0].get("message", {})
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                chunks.append(str(part.get("text", "")))
        return "".join(chunks)
    return str(content)


def _parse_csv_env(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]
