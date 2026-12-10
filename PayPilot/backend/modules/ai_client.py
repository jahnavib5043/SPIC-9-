import json
import logging
import re
from typing import Any

import httpx

from config import get_settings

logger = logging.getLogger("paypilot.ai_client")


class AIClient:
    """Thin wrapper over Anthropic Messages API with strict JSON parsing & offline fallback."""

    ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"

    def is_configured(self) -> bool:
        settings = get_settings()
        return bool((settings.ANTHROPIC_API_KEY or "").strip())

    def call_text(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 400,
    ) -> str | None:
        settings = get_settings()
        api_key = (settings.ANTHROPIC_API_KEY or "").strip()
        if not api_key:
            return None

        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": settings.PAYPILOT_AI_MODEL,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        try:
            with httpx.Client(timeout=settings.AI_TIMEOUT_SECONDS) as client:
                resp = client.post(self.ANTHROPIC_URL, headers=headers, json=payload)
                if resp.status_code != 200:
                    logger.warning("AI API returned status %s", resp.status_code)
                    return None
                data = resp.json()
                content = data.get("content") or []
                if content and isinstance(content, list):
                    return content[0].get("text", "").strip()
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("AI API call failed (%s); falling back.", type(exc).__name__)
        return None

    def call_json(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 350,
    ) -> dict[str, Any] | None:
        raw = self.call_text(system_prompt, user_prompt, max_tokens=max_tokens)
        if not raw:
            return None
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None


ai_client = AIClient()
