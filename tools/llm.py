"""
LLM reasoning layer.

Agents call ask_llm() to get natural-language explanations or
to let Claude override / augment rule-based decisions.

The API key is loaded from .env (ANTHROPIC_API_KEY).
If no key is present, agents fall back to rule-based output gracefully.
"""
import os
import json
import logging
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

logger   = logging.getLogger(__name__)
_client  = None


def _get_client() -> Anthropic | None:
    global _client
    if _client is not None:
        return _client
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return None
    _client = Anthropic(api_key=key)
    return _client


def ask_llm(
    system_prompt: str,
    user_prompt:   str,
    max_tokens:    int = 512,
    expect_json:   bool = False,
) -> str | dict | None:
    """
    Call Claude. Returns:
      - dict  if expect_json=True and parse succeeds
      - str   otherwise
      - None  if no API key or request fails
    """
    client = _get_client()
    if not client:
        return None

    try:
        message = client.messages.create(
            model      = "claude-sonnet-4-20250514",
            max_tokens = max_tokens,
            system     = system_prompt,
            messages   = [{"role": "user", "content": user_prompt}],
        )
        text = message.content[0].text.strip()

        if expect_json:
            # Strip markdown fences if present
            clean = text.replace("```json", "").replace("```", "").strip()
            try:
                return json.loads(clean)
            except json.JSONDecodeError:
                logger.warning("LLM returned non-JSON: %s", clean[:200])
                return None

        return text

    except Exception as exc:
        logger.warning("LLM call failed: %s", exc)
        return None
