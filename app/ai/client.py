"""Thin wrapper around the official Google Gen AI SDK (google-genai).

* The API key is read from config (GEMINI_API_KEY in .env) — never hardcoded.
* Without a key every AI call raises ``AINotConfigured`` (HTTP 503) — the rest of the app works.
* Gemini only receives text we build from already-aggregated, user-scoped data; it has no
  database or tool access, and its output is treated purely as text (never executed).
"""
import json
import logging
import re
import time

from flask import current_app

from app.utils.errors import APIError

log = logging.getLogger(__name__)
_clients = {}


class AINotConfigured(APIError):
    status = 503
    code = "AI_NOT_CONFIGURED"

    def __init__(self):
        super().__init__("AI features are not configured. Set GEMINI_API_KEY in the .env file "
                         "and restart the server. All non-AI features remain available.")


class AIRateLimited(APIError):
    status = 429
    code = "AI_RATE_LIMITED"


class AIServiceError(APIError):
    status = 502
    code = "AI_SERVICE_ERROR"


def is_configured() -> bool:
    return bool(current_app.config.get("GEMINI_API_KEY"))


def _client():
    key = current_app.config.get("GEMINI_API_KEY")
    if not key:
        raise AINotConfigured()
    if key not in _clients:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:  # pragma: no cover
            raise AIServiceError("google-genai package is not installed") from exc
        timeout_ms = current_app.config["GEMINI_TIMEOUT_SECONDS"] * 1000
        _clients[key] = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=timeout_ms))
    return _clients[key]


def generate(prompt: str, system: str, history=None, json_output=False, temperature=0.6,
             max_tokens=2048, retries=2) -> str:
    """Send a prompt (plus optional chat history) and return the model's text."""
    client = _client()
    from google.genai import errors, types

    contents = []
    for msg in history or []:
        contents.append(types.Content(role=msg["role"], parts=[types.Part(text=msg["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part(text=prompt)]))
    config = types.GenerateContentConfig(
        system_instruction=system,
        temperature=temperature,
        max_output_tokens=max_tokens,
        response_mime_type="application/json" if json_output else "text/plain",
    )
    model = current_app.config["GEMINI_MODEL"]
    for attempt in range(retries + 1):
        try:
            response = client.models.generate_content(model=model, contents=contents, config=config)
            text = (response.text or "").strip()
            if not text:
                raise AIServiceError("The AI model returned an empty response (it may have been blocked "
                                     "by safety filters). Try rephrasing.")
            return text
        except errors.APIError as exc:
            code = getattr(exc, "code", None)
            log.warning("Gemini API error %s (attempt %s): %s", code, attempt + 1, exc)
            if code == 429:
                raise AIRateLimited("The AI service rate limit was reached. Please wait a minute and retry.")
            if code in (400,) and "API key" in str(exc):
                raise AIServiceError("The configured GEMINI_API_KEY was rejected by Google.", 502,
                                     "AI_INVALID_KEY")
            if code in (401, 403):
                raise AIServiceError("The configured GEMINI_API_KEY is invalid or lacks permission.",
                                     502, "AI_INVALID_KEY")
            if code and 500 <= code < 600 and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise AIServiceError(f"AI service error ({code or 'unknown'}). Please try again later.")
        except APIError:
            raise
        except Exception as exc:  # network errors, timeouts
            log.warning("Gemini request failed (attempt %s): %s", attempt + 1, exc)
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise AIServiceError("Could not reach the AI service. Please try again later.")
    raise AIServiceError("AI service unavailable")  # pragma: no cover


def parse_json(text: str):
    """Parse model JSON output; tolerate ```json fences. Falls back to {'text': ...}."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else {"result": data}
    except json.JSONDecodeError:
        return {"text": text}
