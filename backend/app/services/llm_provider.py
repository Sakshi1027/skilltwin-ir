"""
LLM Provider Abstraction Layer
==============================
Supports: openai, gemini, anthropic, ollama
Fallback:  NoopProvider when LLM_PROVIDER="none" or LLM_API_KEY is missing.

Usage:
    from app.services.llm_provider import get_llm_provider, LLMNotConfiguredError

    provider = get_llm_provider()
    result = await provider.generate_json(system_prompt, user_prompt, schema_description)

Never hardcodes API keys — always reads from app.config.settings.
"""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class LLMNotConfiguredError(Exception):
    """Raised when no LLM provider is configured and generation is attempted."""


class LLMGenerationError(Exception):
    """Raised when the LLM returns an unusable response."""


# ---------------------------------------------------------------------------
# Base interface
# ---------------------------------------------------------------------------

class LLMProvider(ABC):
    """Abstract base class for all LLM providers."""

    @abstractmethod
    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_description: str = "",
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        """
        Call the LLM and return parsed JSON.

        Parameters
        ----------
        system_prompt : str
            System / instruction context.
        user_prompt : str
            The specific generation request.
        schema_description : str
            Human-readable description of the expected JSON shape (included in
            system prompt so the model understands the target schema).
        temperature : float
            Sampling temperature (0 = deterministic, 1 = creative).

        Returns
        -------
        dict[str, Any]
            Parsed JSON object from the LLM response.

        Raises
        ------
        LLMGenerationError
            If the response cannot be parsed as JSON or the model returns an
            error.
        """
        ...


# ---------------------------------------------------------------------------
# NoopProvider — deterministic fallback
# ---------------------------------------------------------------------------

class NoopProvider(LLMProvider):
    """
    Fallback provider used when LLM_PROVIDER is "none" or unconfigured.
    Always raises LLMNotConfiguredError so callers can handle gracefully.
    """

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_description: str = "",
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        raise LLMNotConfiguredError(
            "No LLM provider is configured. Set LLM_PROVIDER and LLM_API_KEY "
            "environment variables to enable question generation."
        )


# ---------------------------------------------------------------------------
# OpenAI-compatible provider (works for OpenAI, OpenRouter, local proxies)
# ---------------------------------------------------------------------------

class OpenAIProvider(LLMProvider):
    """
    OpenAI Chat Completions API (also compatible with OpenRouter / local
    proxies that implement the same interface).
    """

    def __init__(self) -> None:
        self._api_key = settings.LLM_API_KEY or ""
        self._model = settings.LLM_MODEL
        self._base_url = (settings.LLM_BASE_URL or "https://api.openai.com").rstrip("/")
        self._timeout = settings.LLM_TIMEOUT_SECONDS

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_description: str = "",
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        full_system = system_prompt
        if schema_description:
            full_system += f"\n\nExpected JSON schema:\n{schema_description}"
        full_system += "\n\nRespond ONLY with valid JSON. No markdown, no explanation."

        payload = {
            "model": self._model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": full_system},
                {"role": "user", "content": user_prompt},
            ],
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )

        if resp.status_code != 200:
            raise LLMGenerationError(
                f"OpenAI API returned HTTP {resp.status_code}: {resp.text[:400]}"
            )

        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        return _parse_json_response(content)


# ---------------------------------------------------------------------------
# Gemini provider (google.generativeai REST API)
# ---------------------------------------------------------------------------

class GeminiProvider(LLMProvider):
    """Google Gemini REST API (generateContent endpoint)."""

    def __init__(self) -> None:
        self._api_key = settings.LLM_API_KEY or ""
        # Support gemini-1.5-pro, gemini-1.5-flash, gemini-2.0-flash-exp, etc.
        self._model = settings.LLM_MODEL if settings.LLM_MODEL else "gemini-1.5-flash"
        self._timeout = settings.LLM_TIMEOUT_SECONDS

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_description: str = "",
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        full_system = system_prompt
        if schema_description:
            full_system += f"\n\nExpected JSON schema:\n{schema_description}"
        full_system += "\n\nRespond ONLY with valid JSON. No markdown, no explanation."

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": f"{full_system}\n\n{user_prompt}"}],
                }
            ],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent?key={self._api_key}"
        )

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(url, json=payload)

        if resp.status_code != 200:
            raise LLMGenerationError(
                f"Gemini API returned HTTP {resp.status_code}: {resp.text[:400]}"
            )

        data = resp.json()
        try:
            content = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise LLMGenerationError(f"Unexpected Gemini response shape: {data}") from exc

        return _parse_json_response(content)


# ---------------------------------------------------------------------------
# Anthropic provider (Claude)
# ---------------------------------------------------------------------------

class AnthropicProvider(LLMProvider):
    """Anthropic Messages API (claude-3-* models)."""

    def __init__(self) -> None:
        self._api_key = settings.LLM_API_KEY or ""
        self._model = settings.LLM_MODEL if settings.LLM_MODEL else "claude-3-haiku-20240307"
        self._timeout = settings.LLM_TIMEOUT_SECONDS

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_description: str = "",
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        full_system = system_prompt
        if schema_description:
            full_system += f"\n\nExpected JSON schema:\n{schema_description}"
        full_system += "\n\nRespond ONLY with valid JSON. No markdown, no explanation."

        payload = {
            "model": self._model,
            "max_tokens": 4096,
            "temperature": temperature,
            "system": full_system,
            "messages": [{"role": "user", "content": user_prompt}],
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self._api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json=payload,
            )

        if resp.status_code != 200:
            raise LLMGenerationError(
                f"Anthropic API returned HTTP {resp.status_code}: {resp.text[:400]}"
            )

        data = resp.json()
        try:
            content = data["content"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise LLMGenerationError(f"Unexpected Anthropic response shape: {data}") from exc

        return _parse_json_response(content)


# ---------------------------------------------------------------------------
# Ollama provider (local, no API key needed)
# ---------------------------------------------------------------------------

class OllamaProvider(LLMProvider):
    """Ollama local inference server (/api/generate endpoint)."""

    def __init__(self) -> None:
        self._base_url = (settings.LLM_BASE_URL or "http://localhost:11434").rstrip("/")
        self._model = settings.LLM_MODEL if settings.LLM_MODEL else "llama3"
        self._timeout = settings.LLM_TIMEOUT_SECONDS

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_description: str = "",
        temperature: float = 0.7,
    ) -> dict[str, Any]:
        full_prompt = system_prompt
        if schema_description:
            full_prompt += f"\n\nExpected JSON schema:\n{schema_description}"
        full_prompt += (
            "\n\nRespond ONLY with valid JSON. No markdown, no explanation.\n\n"
            + user_prompt
        )

        payload = {
            "model": self._model,
            "prompt": full_prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": temperature},
        }

        async with httpx.AsyncClient(timeout=self._timeout, trust_env=False) as client:
            resp = await client.post(f"{self._base_url}/api/generate", json=payload)

        if resp.status_code != 200:
            raise LLMGenerationError(
                f"Ollama API returned HTTP {resp.status_code}: {resp.text[:400]}"
            )

        data = resp.json()
        content = data.get("response", "")
        return _parse_json_response(content)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def get_llm_provider() -> LLMProvider:
    """
    Return the configured LLM provider instance.

    Resolution order:
    1. settings.LLM_PROVIDER determines the driver class.
    2. If the provider requires an API key and none is set, falls back to NoopProvider.
    3. "none" always returns NoopProvider.
    """
    provider_name = (settings.LLM_PROVIDER or "none").lower().strip()

    if provider_name == "none":
        logger.info("LLM_PROVIDER=none — using NoopProvider (question generation disabled).")
        return NoopProvider()

    if provider_name == "ollama":
        logger.info("LLM provider: Ollama @ %s, model=%s", settings.LLM_BASE_URL, settings.LLM_MODEL)
        return OllamaProvider()

    # Providers that require an API key
    if not settings.LLM_API_KEY:
        logger.warning(
            "LLM_PROVIDER=%s but LLM_API_KEY is not set — falling back to NoopProvider.",
            provider_name,
        )
        return NoopProvider()

    if provider_name == "openai":
        logger.info("LLM provider: OpenAI, model=%s", settings.LLM_MODEL)
        return OpenAIProvider()

    if provider_name == "gemini":
        logger.info("LLM provider: Gemini, model=%s", settings.LLM_MODEL)
        return GeminiProvider()

    if provider_name == "anthropic":
        logger.info("LLM provider: Anthropic, model=%s", settings.LLM_MODEL)
        return AnthropicProvider()

    logger.warning(
        "Unknown LLM_PROVIDER=%r — falling back to NoopProvider.", provider_name
    )
    return NoopProvider()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_json_response(raw: str) -> dict[str, Any]:
    """
    Parse a raw LLM text response into a dict.
    Strips markdown code fences if present.
    """
    text = raw.strip()
    # Strip ``` fences that some models include despite instructions
    if text.startswith("```"):
        lines = text.splitlines()
        # Drop first line (``` or ```json) and last ``` line
        inner = "\n".join(
            line for line in lines[1:]
            if not line.strip().startswith("```")
        )
        text = inner.strip()

    try:
        result = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMGenerationError(
            f"LLM response is not valid JSON. Raw (first 500 chars): {text[:500]}"
        ) from exc

    if not isinstance(result, dict):
        raise LLMGenerationError(
            f"LLM response is JSON but not an object. Got: {type(result).__name__}"
        )

    return result
