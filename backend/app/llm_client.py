import json
import random
import re
import time
import requests
from . import config

_REASONING_MODEL_RE = re.compile(r"gpt-oss|qwen3", re.IGNORECASE)
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class LLMError(Exception):
    pass


class LLMAuthError(LLMError):
    """401/403 - invalid, missing, or revoked API key. Kept distinct from
    LLMError so callers/UIs could special-case it (e.g. point at
    backend/.env) instead of treating it like a transient failure worth
    retrying - retrying a bad key just wastes the retry budget."""


def _is_reasoning_model(model):
    return bool(_REASONING_MODEL_RE.search(model or ""))


def _strip_code_fence(text):
    text = text.strip()
    text = re.sub(r"^```(json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    return text


def _retry_after_seconds(resp):
    """Prefer the API's own Retry-After header (seconds, or an HTTP-date)
    over guessing - Groq and OpenAI both send it on 429s and it reflects
    the server's actual view of when the window resets, which is strictly
    better information than a client-side backoff schedule."""
    header = resp.headers.get("retry-after") or resp.headers.get("Retry-After")
    if not header:
        return None
    try:
        return max(0.0, float(header))
    except ValueError:
        return None  # an HTTP-date string rather than seconds - fall through to backoff


def _post_with_retry(url, headers, body, provider, max_retries=None, backoff_base=None):
    """POST with retry-on-429/5xx, exponential backoff + jitter, honoring
    Retry-After when the server provides one. Raises LLMAuthError for
    401/403 (not retried - a bad key won't fix itself), LLMError for
    anything else that never succeeds within the retry budget."""
    max_retries = config.LLM_MAX_RETRIES if max_retries is None else max_retries
    backoff_base = config.LLM_BACKOFF_BASE_SECONDS if backoff_base is None else backoff_base

    attempt = 0
    while True:
        try:
            resp = requests.post(url, headers=headers, json=body, timeout=60)
        except requests.RequestException as e:
            if attempt >= max_retries:
                raise LLMError(f"{provider} request failed after {attempt + 1} attempt(s): {e}")
            time.sleep(backoff_base * (2 ** attempt) + random.uniform(0, 0.25))
            attempt += 1
            continue

        if resp.status_code == 200:
            return resp

        if resp.status_code in (401, 403):
            raise LLMAuthError(
                f"{provider} rejected the API key ({resp.status_code}). Check "
                f"the key in backend/.env - it may be missing, malformed, or revoked."
            )

        if resp.status_code in _RETRYABLE_STATUS and attempt < max_retries:
            wait = _retry_after_seconds(resp)
            if wait is None:
                wait = backoff_base * (2 ** attempt) + random.uniform(0, 0.25)
            label = "rate limited (429)" if resp.status_code == 429 else f"transient error ({resp.status_code})"
            print(
                f"[llm_client] {provider} {label}, attempt {attempt + 1}/{max_retries + 1} - "
                f"retrying in {wait:.1f}s"
            )
            time.sleep(wait)
            attempt += 1
            continue

        if resp.status_code == 429:
            raise LLMError(
                f"{provider} rate limit exceeded after {attempt + 1} attempt(s) - the free "
                f"tier's per-minute or per-day quota is exhausted for now. Wait a bit and "
                f"retry, or switch to a different provider/model in backend/.env. "
                f"({resp.text[:200]})"
            )
        raise LLMError(f"{provider} API error {resp.status_code}: {resp.text[:300]}")


def complete(system, user, max_tokens=1024, json_mode=False):
    """Returns raw text completion from whichever provider is configured.

    json_mode: when True and the provider supports it (Groq/OpenAI's
    OpenAI-compatible chat-completions endpoints), asks the API to enforce
    valid JSON output at the decoding level rather than relying solely on
    the prompt instruction, which reasoning models in particular are prone
    to ignoring (wrapping JSON in prose, code fences, or partial reasoning
    text). Anthropic's Messages API has no equivalent flag, so this is a
    no-op there - the prompt instruction is all it has.
    """
    if config.ANTHROPIC_API_KEY:
        resp = _post_with_retry(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": config.ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            body={
                "model": config.LLM_MODEL,
                "max_tokens": max_tokens,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
            provider="Anthropic",
        )
        data = resp.json()
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")

    if config.GROQ_API_KEY:
        body = {
            "model": config.GROQ_MODEL,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if _is_reasoning_model(config.GROQ_MODEL):
            # Keep hidden chain-of-thought short and out of the visible
            # content field, so max_tokens goes to the JSON answer instead.
            body["reasoning_effort"] = config.GROQ_REASONING_EFFORT
            body["include_reasoning"] = False
        resp = _post_with_retry(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {config.GROQ_API_KEY}",
                "content-type": "application/json",
            },
            body=body,
            provider="Groq",
        )
        data = resp.json()
        return data["choices"][0]["message"]["content"] or ""

    if config.OPENAI_API_KEY:
        body = {
            "model": config.OPENAI_MODEL,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        resp = _post_with_retry(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {config.OPENAI_API_KEY}",
                "content-type": "application/json",
            },
            body=body,
            provider="OpenAI",
        )
        data = resp.json()
        return data["choices"][0]["message"]["content"] or ""

    raise LLMError("No LLM provider configured")


def _active_model():
    if config.ANTHROPIC_API_KEY:
        return config.LLM_MODEL
    if config.GROQ_API_KEY:
        return config.GROQ_MODEL
    return config.OPENAI_MODEL


def _try_parse_json(system, user, max_tokens):
    raw = complete(system, user, max_tokens=max_tokens, json_mode=True)
    cleaned = _strip_code_fence(raw)
    return json.loads(cleaned), raw


def complete_json(system, user, max_tokens=1024):
    """Like complete(), but parses the reply as JSON and retries once with
    a much larger budget if the first attempt comes back empty or
    truncated - the two symptoms of a reasoning model spending its budget
    on hidden thinking before writing the answer (see module docstring)."""
    try:
        result, _raw = _try_parse_json(system, user, max_tokens)
        return result
    except json.JSONDecodeError as first_err:
        retry_tokens = max(max_tokens * 4, max_tokens + 1500)
        is_reasoning = _is_reasoning_model(_active_model())
        print(
            f"[llm_client] non-JSON or truncated response at max_tokens={max_tokens} "
            f"(model={_active_model()!r}, reasoning_model={is_reasoning}); "
            f"retrying once at max_tokens={retry_tokens}"
        )
        try:
            result, _raw = _try_parse_json(system, user, retry_tokens)
            return result
        except json.JSONDecodeError:
            print(f"[llm_client] retry also failed to parse (first 500 chars): {_raw[:500]!r}")
            raise LLMError(
                "Model didn't return valid JSON even after retrying with a larger token "
                "budget - its response may have been cut off, or it isn't following the "
                "JSON-only instruction. Try again, switch models, or increase max_tokens "
                "further for this call."
            ) from first_err
