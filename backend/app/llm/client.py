"""
Provider-agnostic LLM client wrapping the openai SDK.

Design decisions:
- Uses openai.AsyncOpenAI with configurable base_url so it works with
  Gemini (via OpenRouter), Groq, and OpenRouter free tiers unchanged.
- Respects Groq's retry-after header on 429s — waits the exact number of
  seconds Groq asks for before retrying (up to 10 attempts).
- Falls back to a secondary provider if configured.
- Tracks tokens, latency, and estimated cost per call.
- Safe JSON parsing with one automatic repair attempt.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any

import openai
from openai import AsyncOpenAI

from app.config import get_settings
from app.llm.pricing import estimate_cost

logger = logging.getLogger(__name__)
settings = get_settings()

# Global semaphore — only 1 LLM call at a time to avoid bursting past TPM limits.
# On paid tiers you can raise this to 3-5.
_llm_semaphore = asyncio.Semaphore(1)
# Gemini has 1M TPM — allow up to 3 concurrent calls
_gemini_semaphore = asyncio.Semaphore(3)


class LLMResponse:
    """Structured result from a single LLM call."""

    def __init__(
        self,
        content: str,
        input_tokens: int,
        output_tokens: int,
        model: str,
        latency_ms: float,
    ) -> None:
        self.content = content
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.total_tokens = input_tokens + output_tokens
        self.model = model
        self.latency_ms = latency_ms
        self.cost_usd = estimate_cost(model, input_tokens, output_tokens)


def _make_client(base_url: str, api_key: str) -> AsyncOpenAI:
    # max_retries=0 — we handle all retries ourselves so the SDK never double-retries
    return AsyncOpenAI(base_url=base_url, api_key=api_key or "dummy", max_retries=0)


# Primary and optional fallback clients
_primary: AsyncOpenAI | None = None
_gemini: AsyncOpenAI | None = None
_fallback: AsyncOpenAI | None = None


def _get_primary() -> AsyncOpenAI:
    global _primary
    if _primary is None:
        _primary = _make_client(settings.llm_base_url, settings.api_key)
    return _primary


def _get_gemini() -> AsyncOpenAI | None:
    global _gemini
    if settings.gemini_api_key and _gemini is None:
        _gemini = _make_client(settings.gemini_base_url, settings.gemini_api_key)
    return _gemini


def _get_fallback() -> AsyncOpenAI | None:
    global _fallback
    if settings.fallback_base_url and _fallback is None:
        _fallback = _make_client(settings.fallback_base_url, settings.fallback_api_key)
    return _fallback


def _parse_retry_after(exc: openai.RateLimitError) -> float:
    """
    Extract the retry-after delay from a Groq 429 response.
    Groq embeds it in the error message as 'Please try again in X.XXs'.
    Falls back to 10 seconds if parsing fails.
    """
    try:
        msg = str(exc)
        match = re.search(r"try again in ([0-9.]+)s", msg)
        if match:
            return min(float(match.group(1)) + 1.0, 60.0)
    except Exception:
        pass
    return 10.0


async def _call_with_retry(
    client: AsyncOpenAI,
    model: str,
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    tools: list[dict] | None,
    max_attempts: int = 10,
) -> Any:
    """
    Call the LLM with smart retry on 429.
    Uses a global semaphore to serialize calls and avoid burst rate-limiting.
    Reads the retry-after time from Groq's error message and waits exactly that long.
    """
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            async with _llm_semaphore:
                result = await client.chat.completions.create(**kwargs)
            # Groq free tier: 8K TPM. At ~800 tokens/call, wait 6s between calls
            # to stay under the limit without excessive delays.
            await asyncio.sleep(6)
            return result
        except openai.RateLimitError as exc:
            last_exc = exc
            wait = _parse_retry_after(exc)
            logger.warning(
                "Rate limit hit (attempt %d/%d), waiting %.1fs",
                attempt + 1, max_attempts, wait,
            )
            await asyncio.sleep(wait)
        except (openai.APITimeoutError, openai.APIConnectionError) as exc:
            last_exc = exc
            wait = 2.0 * (attempt + 1)
            logger.warning("API error (attempt %d/%d), retrying in %.1fs", attempt + 1, max_attempts, wait)
            await asyncio.sleep(wait)

    raise last_exc or RuntimeError("LLM call failed after all retries")


async def chat(
    messages: list[dict[str, str]],
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 2048,
    tools: list[dict] | None = None,
) -> LLMResponse:
    """
    Send a chat request to the configured LLM.
    Retries on rate-limit / timeout; falls back to secondary provider on hard failure.
    """
    model = model or settings.model
    t0 = time.monotonic()

    logger.info(
        "llm_call_start",
        extra={"model": model, "messages_count": len(messages), "has_tools": bool(tools)},
    )

    try:
        response = await _call_with_retry(
            _get_primary(), model, messages, temperature, max_tokens, tools
        )
    except Exception as exc:
        logger.warning("Primary LLM failed (%s), trying fallback", exc)
        fallback = _get_fallback()
        if fallback:
            fallback_model = settings.fallback_model or model
            response = await _call_with_retry(
                fallback, fallback_model, messages, temperature, max_tokens, tools
            )
            model = fallback_model
        else:
            raise

    latency_ms = (time.monotonic() - t0) * 1000
    usage = response.usage
    input_tokens = usage.prompt_tokens if usage else 0
    output_tokens = usage.completion_tokens if usage else 0
    content = response.choices[0].message.content or ""

    result = LLMResponse(
        content=content,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        model=model,
        latency_ms=latency_ms,
    )

    logger.info(
        "llm_call_end",
        extra={
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "latency_ms": round(latency_ms, 1),
            "cost_usd": round(result.cost_usd, 6),
        },
    )

    return result


# ── Tool-call aware completion ─────────────────────────────────────────────────

async def chat_with_tools(
    messages: list[dict],
    tools: list[dict],
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 2048,
) -> Any:
    """Return the raw openai completion object so callers can inspect tool_calls."""
    model = model or settings.model
    t0 = time.monotonic()

    response = await _call_with_retry(
        _get_primary(), model, messages, temperature, max_tokens, tools
    )

    latency_ms = (time.monotonic() - t0) * 1000
    usage = response.usage
    logger.info(
        "llm_tool_call_end",
        extra={
            "model": model,
            "input_tokens": usage.prompt_tokens if usage else 0,
            "output_tokens": usage.completion_tokens if usage else 0,
            "latency_ms": round(latency_ms, 1),
        },
    )
    return response, latency_ms


async def chat_with_tools_gemini(
    messages: list[dict],
    tools: list[dict],
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 2048,
) -> Any:
    """Same as chat_with_tools but uses the Gemini client and semaphore.
    Falls back to primary (Groq) if Gemini is not configured."""
    gemini = _get_gemini()
    if gemini is None:
        # Gemini not configured — fall back to primary
        return await chat_with_tools(messages, tools, model, temperature, max_tokens)

    use_model = model or settings.gemini_model
    t0 = time.monotonic()

    kwargs: dict[str, Any] = {
        "model": use_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    last_exc: Exception | None = None
    for attempt in range(10):
        try:
            async with _gemini_semaphore:
                response = await gemini.chat.completions.create(**kwargs)
            break
        except openai.RateLimitError as exc:
            last_exc = exc
            # Daily quota exhausted — no point retrying for hours
            if 'per day' in str(exc).lower() or 'RESOURCE_EXHAUSTED' in str(exc):
                logger.error("Gemini daily quota exhausted, falling back to primary")
                return await chat_with_tools(messages, tools, model, temperature, max_tokens)
            wait = _parse_retry_after(exc)
            logger.warning("Gemini rate limit (attempt %d), waiting %.1fs", attempt + 1, wait)
            await asyncio.sleep(wait)
        except Exception as exc:
            last_exc = exc
            logger.warning("Gemini error (attempt %d): %s", attempt + 1, exc)
            await asyncio.sleep(2.0 * (attempt + 1))
    else:
        # All retries failed — fall back to primary
        logger.error("Gemini exhausted all retries, falling back to Groq")
        return await chat_with_tools(messages, tools, model, temperature, max_tokens)

    latency_ms = (time.monotonic() - t0) * 1000
    usage = response.usage
    logger.info(
        "llm_tool_call_end",
        extra={
            "provider": "gemini",
            "model": use_model,
            "input_tokens": usage.prompt_tokens if usage else 0,
            "output_tokens": usage.completion_tokens if usage else 0,
            "latency_ms": round(latency_ms, 1),
        },
    )
    return response, latency_ms


# ── Safe JSON parsing ──────────────────────────────────────────────────────────

def extract_json(text: str) -> Any:
    """
    Extract and parse JSON from an LLM response.
    Tries the full text first, then strips markdown fences,
    then attempts to repair truncated JSON by closing open brackets.
    Raises ValueError if all attempts fail.
    """
    # Attempt 1: direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Attempt 2: strip markdown code fences
    stripped = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    # Attempt 3: find first {...} or [...] block
    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    # Attempt 4: repair truncated JSON by closing open brackets/braces
    repaired = _repair_truncated_json(stripped or text)
    if repaired:
        try:
            return json.loads(repaired)
        except json.JSONDecodeError:
            pass

    raise ValueError(f"Could not parse JSON from LLM response: {text[:200]!r}")


def _repair_truncated_json(text: str) -> str:
    """
    Close any unclosed brackets/braces/quotes in truncated JSON.
    Works for the common case where the LLM output was cut off mid-object.
    """
    # Find the start of the JSON object or array
    start = -1
    for i, ch in enumerate(text):
        if ch in ('{', '['):
            start = i
            break
    if start == -1:
        return ""

    text = text[start:]

    # Walk through and track open brackets, truncate at last complete value
    stack = []
    in_string = False
    escape_next = False
    last_complete = 0

    for i, ch in enumerate(text):
        if escape_next:
            escape_next = False
            continue
        if ch == '\\' and in_string:
            escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch in ('{', '['):
            stack.append(ch)
        elif ch in ('}', ']'):
            if stack:
                stack.pop()
                if not stack:
                    last_complete = i + 1

    # Truncate to last complete top-level value if we found one
    if last_complete:
        return text[:last_complete]

    # Otherwise close all open brackets
    # Strip trailing comma/whitespace first
    truncated = text.rstrip().rstrip(',').rstrip()
    closers = []
    for ch in reversed(stack):
        closers.append('}' if ch == '{' else ']')

    # If we're in an open string, close it
    if in_string:
        truncated += '"'

    return truncated + ''.join(closers)
