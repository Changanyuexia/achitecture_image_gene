from __future__ import annotations

import json
import logging
import os
import random
import time
import urllib.error
import urllib.request
from typing import Any

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

logger = logging.getLogger(__name__)

# 默认超时与重试参数；均可通过 env 覆盖，便于联调 / 离线场景调优。
_DEFAULT_TIMEOUT_SECONDS = 60.0
_DEFAULT_MAX_RETRIES = 3
_DEFAULT_BACKOFF_BASE_SECONDS = 1.5
_DEFAULT_BACKOFF_MAX_SECONDS = 30.0
_RETRYABLE_HTTP_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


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
        "timeout_seconds": _env_float("OPENROUTER_TIMEOUT_SECONDS", _DEFAULT_TIMEOUT_SECONDS),
        "max_retries": _env_int("OPENROUTER_MAX_RETRIES", _DEFAULT_MAX_RETRIES),
        "backoff_base_seconds": _env_float("OPENROUTER_BACKOFF_BASE_SECONDS", _DEFAULT_BACKOFF_BASE_SECONDS),
        "backoff_max_seconds": _env_float("OPENROUTER_BACKOFF_MAX_SECONDS", _DEFAULT_BACKOFF_MAX_SECONDS),
    }


def chat_completion(
    *,
    model: str,
    messages: list[dict[str, str]],
    fallback_models: list[str] | None = None,
    temperature: float = 0.1,
    max_tokens: int = 8192,  # raised from 4000 for P1 stage I (总体架构图 typical completion ~6000 tokens)
    response_format: dict[str, Any] | None = None,
    timeout_seconds: float | None = None,
    max_retries: int | None = None,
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

    request = urllib.request.Request(
        url=f"{settings['base_url'].rstrip('/')}/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    effective_timeout = timeout_seconds if timeout_seconds is not None else settings["timeout_seconds"]
    effective_retries = max_retries if max_retries is not None else settings["max_retries"]
    backoff_base = settings["backoff_base_seconds"]
    backoff_max = settings["backoff_max_seconds"]

    attempt = 0
    last_error: Exception | None = None
    while attempt <= effective_retries:
        attempt += 1
        try:
            logger.info(
                "openrouter_chat_completion attempt=%d/%d model=%s timeout=%.1fs",
                attempt,
                effective_retries + 1,
                model,
                effective_timeout,
            )
            with urllib.request.urlopen(request, timeout=effective_timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code in _RETRYABLE_HTTP_STATUS and attempt <= effective_retries:
                delay = _backoff_delay(attempt, backoff_base, backoff_max)
                logger.warning(
                    "openrouter_http_error status=%s retry_in=%.2fs attempt=%d/%d",
                    exc.code,
                    delay,
                    attempt,
                    effective_retries + 1,
                )
                time.sleep(delay)
                continue
            logger.error("openrouter_http_error_non_retryable status=%s reason=%s", exc.code, exc.reason)
            raise
        except urllib.error.URLError as exc:
            last_error = exc
            if attempt <= effective_retries:
                delay = _backoff_delay(attempt, backoff_base, backoff_max)
                logger.warning("openrouter_network_error reason=%s retry_in=%.2fs attempt=%d/%d", exc.reason, delay, attempt, effective_retries + 1)
                time.sleep(delay)
                continue
            logger.error("openrouter_network_error_exhausted reason=%s", exc.reason)
            raise
        except (TimeoutError, ConnectionError) as exc:
            last_error = exc
            if attempt <= effective_retries:
                delay = _backoff_delay(attempt, backoff_base, backoff_max)
                logger.warning("openrouter_timeout_error type=%s retry_in=%.2fs attempt=%d/%d", type(exc).__name__, delay, attempt, effective_retries + 1)
                time.sleep(delay)
                continue
            logger.error("openrouter_timeout_error_exhausted type=%s", type(exc).__name__)
            raise

    if last_error is not None:
        raise last_error
    raise RuntimeError("openrouter_chat_completion_unreachable")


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


def _backoff_delay(attempt: int, base: float, ceiling: float) -> float:
    # 指数退避 + 抖动；attempt 从 1 起，第 1 次重试等 base*1，第 2 次 base*2，依此类推。
    exponential = min(base * (2 ** (attempt - 1)), ceiling)
    jitter = random.uniform(0, exponential * 0.25)
    return exponential + jitter


def _parse_csv_env(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("invalid_int_env name=%s value=%r default=%d", name, raw, default)
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        logger.warning("invalid_float_env name=%s value=%r default=%.2f", name, raw, default)
        return default
