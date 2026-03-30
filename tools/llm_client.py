"""
LLM client — thin wrapper around the Anthropic API.

Agents call ask_llm() to get natural language reasoning.
Falls back gracefully if no API key is set.
"""
import os
import json
import anthropic

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic | None:
    global _client
    if _client is None:
        key = os.getenv("ANTHROPIC_API_KEY", "")
        if key:
            _client = anthropic.Anthropic(api_key=key)
    return _client


def ask_llm(system_prompt: str, user_message: str,
            max_tokens: int = 400) -> str:
    """
    Call Claude claude-sonnet-4-20250514 with a system + user message.
    Returns the text response, or a fallback string if the API is unavailable.
    """
    client = _get_client()
    if client is None:
        return "[LLM unavailable — set ANTHROPIC_API_KEY to enable reasoning]"

    try:
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": user_message}],
            system=system_prompt,
        )
        return message.content[0].text.strip()
    except Exception as e:
        return f"[LLM error: {e}]"


def ask_llm_json(system_prompt: str, user_message: str,
                 max_tokens: int = 600) -> dict:
    """
    Like ask_llm but parses JSON from the response.
    The system prompt should instruct the model to return only JSON.
    """
    raw = ask_llm(system_prompt, user_message, max_tokens)
    try:
        clean = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()
        return json.loads(clean)
    except Exception:
        return {"raw": raw, "parse_error": True}
