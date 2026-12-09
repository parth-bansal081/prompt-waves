import hashlib
import json
import logging
import threading
import time
from typing import Type, TypeVar, Optional, Dict, Any
from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import httpx

from app.config import settings
from app.db import get_llm_cache, upsert_llm_cache

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_llm_stats = {"cache_hits": 0, "cache_misses": 0, "gemini_calls": 0, "local_calls": 0, "fallbacks": 0, "errors": 0}
_stats_lock = threading.Lock()
_semaphore = threading.Semaphore(3)


class LLMUnavailable(Exception):
    pass


def _cache_key(system: str, user: str, schema_json: str, tier: str, temperature: float) -> str:
    content = f"{system}|{user}|{schema_json}|{tier}|{temperature}"
    return hashlib.sha256(content.encode()).hexdigest()


def _increment_stat(key: str):
    with _stats_lock:
        _llm_stats[key] = _llm_stats.get(key, 0) + 1


def llm_stats() -> Dict[str, int]:
    with _stats_lock:
        return dict(_llm_stats)


def _gemini_model_for_tier(tier: str) -> str:
    return settings.GEMINI_MODEL_FAST if tier == "fast" else settings.GEMINI_MODEL_PRO


@retry(
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(4),
    retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.RequestError)),
    reraise=True
)
def _call_gemini(system: str, user: str, schema: Type[T], tier: str, temperature: float) -> T:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    model = _gemini_model_for_tier(tier)

    config = types.GenerateContentConfig(
        system_instruction=system,
        temperature=temperature,
        response_mime_type="application/json",
        response_schema=schema,
    )

    response = client.models.generate_content(
        model=model,
        contents=user,
        config=config,
    )

    _increment_stat("gemini_calls")
    return schema.model_validate_json(response.text)


@retry(
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(4),
    retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.RequestError)),
    reraise=True
)
def _call_local(system: str, user: str, schema: Type[T], tier: str, temperature: float) -> T:
    from openai import OpenAI

    client = OpenAI(base_url=settings.LOCAL_LLM_BASE_URL, api_key="not-needed")
    model = settings.LOCAL_LLM_MODEL or "llama3"

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user + "\n\nReturn ONLY valid JSON matching the schema."},
    ]

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content
    _increment_stat("local_calls")
    return schema.model_validate_json(content)


@retry(
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(4),
    retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.RequestError)),
    reraise=True
)
def _call_local_text(system: str, user: str, tier: str, temperature: float) -> str:
    from openai import OpenAI

    client = OpenAI(base_url=settings.LOCAL_LLM_BASE_URL, api_key="not-needed")
    model = settings.LOCAL_LLM_MODEL or "llama3"

    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
    )

    _increment_stat("local_calls")
    return response.choices[0].message.content


@retry(
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(4),
    retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.RequestError)),
    reraise=True
)
def _call_gemini_text(system: str, user: str, tier: str, temperature: float) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    model = _gemini_model_for_tier(tier)

    config = types.GenerateContentConfig(
        system_instruction=system,
        temperature=temperature,
    )

    response = client.models.generate_content(
        model=model,
        contents=user,
        config=config,
    )

    _increment_stat("gemini_calls")
    return response.text


def call_json(system: str, user: str, schema: Type[T], *, tier: str = "fast", bulk: bool = False, temperature: float = 0.0) -> T:
    schema_json = schema.model_json_schema()
    key = _cache_key(system, user, json.dumps(schema_json, sort_keys=True), tier, temperature)

    cached = get_llm_cache(key)
    if cached is not None:
        _increment_stat("cache_hits")
        return schema.model_validate_json(cached)

    _increment_stat("cache_misses")

    primary = settings.LLM_PRIMARY
    providers = ["gemini", "local"] if primary == "gemini" else ["local", "gemini"]

    if bulk and settings.LOCAL_LLM_ENABLED:
        providers = ["local", "gemini"] if "local" in providers else ["gemini", "local"]

    last_error = None
    for provider in providers:
        if provider == "gemini" and not settings.GEMINI_API_KEY:
            continue
        if provider == "local" and not settings.LOCAL_LLM_ENABLED:
            continue

        try:
            with _semaphore:
                if provider == "gemini":
                    result = _call_gemini(system, user, schema, tier, temperature)
                else:
                    result = _call_local(system, user, schema, tier, temperature)

            upsert_llm_cache(key, result.model_dump_json(), f"{provider}:{_gemini_model_for_tier(tier) if provider == 'gemini' else settings.LOCAL_LLM_MODEL}")
            return result
        except Exception as e:
            last_error = e
            _increment_stat("fallbacks")
            logger.warning(f"Provider {provider} failed: {e}")
            continue

    _increment_stat("errors")
    raise LLMUnavailable(f"All providers failed. Last error: {last_error}") from last_error


def call_text(system: str, user: str, *, tier: str = "fast", bulk: bool = False, temperature: float = 0.0) -> str:
    schema_json = "text"
    key = _cache_key(system, user, schema_json, tier, temperature)

    cached = get_llm_cache(key)
    if cached is not None:
        _increment_stat("cache_hits")
        return cached

    _increment_stat("cache_misses")

    primary = settings.LLM_PRIMARY
    providers = ["gemini", "local"] if primary == "gemini" else ["local", "gemini"]

    if bulk and settings.LOCAL_LLM_ENABLED:
        providers = ["local", "gemini"] if "local" in providers else ["gemini", "local"]

    last_error = None
    for provider in providers:
        if provider == "gemini" and not settings.GEMINI_API_KEY:
            continue
        if provider == "local" and not settings.LOCAL_LLM_ENABLED:
            continue

        try:
            with _semaphore:
                if provider == "gemini":
                    result = _call_gemini_text(system, user, tier, temperature)
                else:
                    result = _call_local_text(system, user, tier, temperature)

            upsert_llm_cache(key, result, f"{provider}:{_gemini_model_for_tier(tier) if provider == 'gemini' else settings.LOCAL_LLM_MODEL}")
            return result
        except Exception as e:
            last_error = e
            _increment_stat("fallbacks")
            logger.warning(f"Provider {provider} failed: {e}")
            continue

    _increment_stat("errors")
    raise LLMUnavailable(f"All providers failed. Last error: {last_error}") from last_error