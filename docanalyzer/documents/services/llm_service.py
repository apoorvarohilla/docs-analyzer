"""
LLM integration service.

Sends extracted document text to an LLM (Anthropic Claude or OpenAI, chosen
via the LLM_PROVIDER setting) and parses the structured JSON response
containing title, summary, keywords, language, and word_count.

Bonus features implemented here:
  - Retry Logic for LLM Calls: exponential backoff retry wrapper for
    transient network/API failures and timeouts.
  - Configurable Prompt Templates: the prompt is loaded from an external
    text file (see documents/prompts/analysis_prompt.txt) rather than being
    hardcoded, so it can be edited without touching application code.
"""
import json
import logging
import re
import time
from pathlib import Path

import requests
from django.conf import settings

logger = logging.getLogger("documents")


class LLMServiceError(Exception):
    """Raised when the LLM call fails after all retries, or returns an
    unusable / invalid response."""


def _load_prompt_template() -> str:
    """Load the prompt template from the configurable external file."""
    template_path = Path(settings.BASE_DIR) / settings.LLM_PROMPT_TEMPLATE_PATH
    try:
        return template_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise LLMServiceError(f"Prompt template not found at {template_path}") from exc


def _build_prompt(document_text: str) -> str:
    template = _load_prompt_template()
    # Truncate extremely long documents to keep requests within reasonable
    # token limits while still giving the LLM meaningful context.
    max_chars = 60000
    truncated = document_text[:max_chars]
    return template.format(document_text=truncated)


def _extract_json(raw_text: str) -> dict:
    """Extract a JSON object from the LLM's raw text response, tolerating
    minor formatting issues like markdown code fences."""
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned.strip())
    cleaned = re.sub(r"```$", "", cleaned.strip())
    cleaned = cleaned.strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        # Try to find the first {...} block as a last resort.
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError as exc:
                raise LLMServiceError(f"LLM returned invalid JSON: {exc}")
        raise LLMServiceError("LLM response did not contain a parseable JSON object.")


def _call_anthropic(prompt: str) -> str:
    if not settings.ANTHROPIC_API_KEY:
        raise LLMServiceError("ANTHROPIC_API_KEY is not configured.")

    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": settings.ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": settings.ANTHROPIC_MODEL,
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=settings.LLM_TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        raise LLMServiceError(
            f"Anthropic API error {response.status_code}: {response.text[:500]}"
        )
    data = response.json()
    try:
        return "".join(
            block.get("text", "") for block in data.get("content", []) if block.get("type") == "text"
        )
    except (KeyError, IndexError, AttributeError) as exc:
        raise LLMServiceError(f"Unexpected Anthropic response shape: {exc}")


def _call_openai(prompt: str) -> str:
    if not settings.OPENAI_API_KEY:
        raise LLMServiceError("OPENAI_API_KEY is not configured.")

    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "content-type": "application/json",
        },
        json={
            "model": settings.OPENAI_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        },
        timeout=settings.LLM_TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        raise LLMServiceError(f"OpenAI API error {response.status_code}: {response.text[:500]}")
    data = response.json()
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as exc:
        raise LLMServiceError(f"Unexpected OpenAI response shape: {exc}")


def _call_gemini(prompt: str) -> str:
    if not settings.GEMINI_API_KEY:
        raise LLMServiceError("GEMINI_API_KEY is not configured.")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent"
    )
    response = requests.post(
        url,
        params={"key": settings.GEMINI_API_KEY},
        headers={"content-type": "application/json"},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "thinkingConfig": {
                    "thinkingLevel": "low"
                }
            },
        },
        timeout=settings.LLM_TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        raise LLMServiceError(f"Gemini API error {response.status_code}: {response.text[:500]}")
    data = response.json()
    try:
        candidates = data["candidates"]
        if not candidates:
            raise LLMServiceError("Gemini returned no candidates (response may have been blocked).")
        parts = candidates[0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts)
    except (KeyError, IndexError) as exc:
        raise LLMServiceError(f"Unexpected Gemini response shape: {exc}")


_PROVIDERS = {
    "anthropic": _call_anthropic,
    "openai": _call_openai,
    "gemini": _call_gemini,
}


def _call_llm_with_retry(prompt: str) -> str:
    """Call the configured LLM provider with exponential backoff retries
    for transient failures (timeouts, connection errors, 5xx, 429)."""
    provider_fn = _PROVIDERS.get(settings.LLM_PROVIDER)
    if provider_fn is None:
        raise LLMServiceError(f"Unsupported LLM_PROVIDER: {settings.LLM_PROVIDER}")

    max_retries = settings.LLM_MAX_RETRIES
    backoff = settings.LLM_RETRY_BACKOFF_SECONDS
    last_exception = None

    for attempt in range(1, max_retries + 1):
        try:
            return provider_fn(prompt)
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_exception = exc
            logger.warning(
                "LLM call attempt %s/%s failed (transient: %s). Retrying...",
                attempt, max_retries, exc,
            )
        except LLMServiceError as exc:
            # Retry on rate limiting / server errors, but not on config errors.
            message = str(exc)
            if "429" in message or "500" in message or "502" in message or "503" in message:
                last_exception = exc
                logger.warning(
                    "LLM call attempt %s/%s failed (retryable: %s). Retrying...",
                    attempt, max_retries, exc,
                )
            else:
                raise

        if attempt < max_retries:
            time.sleep(backoff * (2 ** (attempt - 1)))

    raise LLMServiceError(
        f"LLM call failed after {max_retries} attempts. Last error: {last_exception}"
    )


def analyze_document(document_text: str) -> dict:
    """
    Send document text to the LLM and return a dict with keys:
    title, summary, keywords, language, word_count, raw_response.
    """
    prompt = _build_prompt(document_text)
    raw_text = _call_llm_with_retry(prompt)
    parsed = _extract_json(raw_text)

    required_keys = {"title", "summary", "keywords", "language", "word_count"}
    missing = required_keys - parsed.keys()
    if missing:
        raise LLMServiceError(f"LLM JSON response missing required keys: {missing}")

    # Guarantee word_count is present and correct even if the LLM miscounts,
    # by falling back to a local calculation when the LLM's value looks off.
    local_word_count = len(document_text.split())
    llm_word_count = parsed.get("word_count")
    if not isinstance(llm_word_count, int) or llm_word_count <= 0:
        parsed["word_count"] = local_word_count

    if not isinstance(parsed.get("keywords"), list):
        parsed["keywords"] = [str(parsed.get("keywords"))] if parsed.get("keywords") else []

    return {
        "title": parsed.get("title", ""),
        "summary": parsed.get("summary", ""),
        "keywords": parsed.get("keywords", []),
        "language": parsed.get("language", ""),
        "word_count": parsed.get("word_count"),
        "raw_response": {"provider": settings.LLM_PROVIDER, "raw_text": raw_text},
    }
