"""LLM client wrapping multiple LangChain chat models with retry, JSON validation, and budgeting.

Supported providers (set via AI_REVIEW_PROVIDER env var):
  - gemini   (default) — Google Gemini via langchain-google-genai
  - openai              — OpenAI GPT models via langchain-openai
  - anthropic           — Anthropic Claude via langchain-anthropic
  - ollama              — Local LLMs via langchain-ollama (free, no API key)
"""

from __future__ import annotations

import json
import os
import random
import re
import threading
import time
from typing import Any

from tools.common import get_logger, env_float, env_int

_API_SEMAPHORE = threading.Semaphore(3)

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# JSON extraction helpers
# ---------------------------------------------------------------------------

_JSON_ARRAY_RE = re.compile(r"\[.*\]", re.DOTALL)
_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)

REQUIRED_ISSUE_FIELDS = {"file", "line", "severity", "message"}
VALID_SEVERITIES = {"info", "warn", "error"}


def extract_json_array(text: str) -> list[dict[str, Any]]:
    """Extract the first JSON array from *text*, tolerating markdown fences."""
    cleaned = text
    if "```" in cleaned:
        cleaned = re.sub(r"```(?:json)?\s*", "", cleaned)
        cleaned = cleaned.replace("```", "")
    m = _JSON_ARRAY_RE.search(cleaned)
    if not m:
        return []
    try:
        parsed = json.loads(m.group(0))
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def validate_issue(item: Any) -> bool:
    """Return True if *item* is a well-formed review issue dict."""
    if not isinstance(item, dict):
        return False
    for key in REQUIRED_ISSUE_FIELDS:
        if key not in item:
            return False
    if item.get("severity") not in VALID_SEVERITIES:
        return False
    if not isinstance(item.get("line"), int):
        return False
    if not isinstance(item.get("message"), str) or not item["message"].strip():
        return False
    return True


def validate_issues(raw: list[Any]) -> list[dict[str, Any]]:
    """Filter *raw* to only valid issue dicts."""
    if not isinstance(raw, list):
        return []
    return [i for i in raw if validate_issue(i)]


# ---------------------------------------------------------------------------
# Provider defaults
# ---------------------------------------------------------------------------

_PROVIDER_DEFAULTS: dict[str, dict[str, str]] = {
    "gemini": {
        "model": "gemini-2.5-flash",
        "env_key": "GEMINI_API_KEY",
        "env_model": "GEMINI_MODEL_NAME",
    },
    "openai": {
        "model": "gpt-4o-mini",
        "env_key": "OPENAI_API_KEY",
        "env_model": "OPENAI_MODEL_NAME",
    },
    "anthropic": {
        "model": "claude-sonnet-4-20250514",
        "env_key": "ANTHROPIC_API_KEY",
        "env_model": "ANTHROPIC_MODEL_NAME",
    },
    "ollama": {
        "model": "llama3.1",
        "env_key": "",  # No API key needed
        "env_model": "OLLAMA_MODEL_NAME",
    },
}

SUPPORTED_PROVIDERS = list(_PROVIDER_DEFAULTS.keys())


# ---------------------------------------------------------------------------
# LLM Client
# ---------------------------------------------------------------------------


class LLMClient:
    """Wraps LangChain chat models with retry, schema validation, and budgeting.

    Provider selection is driven by the ``AI_REVIEW_PROVIDER`` environment
    variable (default: ``gemini``).  Each provider uses its respective
    LangChain integration package, which must be installed separately
    (see ``requirements-providers.txt``).

    Environment overrides:
      AI_REVIEW_PROVIDER     — LLM provider: gemini, openai, anthropic, ollama
      AI_REVIEW_TEMPERATURE  — prompt temperature (default: 0.1)
      AI_REVIEW_TIMEOUT      — per-call timeout in seconds (default: 120)

      Provider-specific:
        GEMINI_API_KEY / GEMINI_MODEL_NAME
        OPENAI_API_KEY / OPENAI_MODEL_NAME
        ANTHROPIC_API_KEY / ANTHROPIC_MODEL_NAME
        OLLAMA_BASE_URL / OLLAMA_MODEL_NAME
    """

    def __init__(
        self,
        temperature: float | None = None,
        max_tokens: int | None = None,
        max_retries: int = 2,
        timeout: int | None = None,
        provider: str | None = None,
    ):
        self.provider = (
            provider
            or os.environ.get("AI_REVIEW_PROVIDER", "gemini")
        ).lower().strip()

        if self.provider not in _PROVIDER_DEFAULTS:
            raise ValueError(
                f"Unsupported LLM provider '{self.provider}'. "
                f"Supported: {', '.join(SUPPORTED_PROVIDERS)}"
            )

        self.temperature = temperature or float(os.environ.get("AI_REVIEW_TEMPERATURE", "0.1"))
        self.max_tokens = max_tokens or env_int("AI_REVIEW_MAX_TOKENS", 1500)
        self.max_retries = env_int("AI_REVIEW_RETRIES", 4)
        self.timeout = timeout or env_int("AI_REVIEW_TIMEOUT", 120)

        # Lazy model — created on first call
        self._chat_model: Any = None

        defaults = _PROVIDER_DEFAULTS[self.provider]
        self._model_name = os.environ.get(
            defaults["env_model"], defaults["model"]
        )
        logger.info(
            "LLM client configured: provider=%s model=%s",
            self.provider,
            self._model_name,
        )

    def _get_model(self) -> Any:
        """Lazily import and instantiate the provider-specific chat model."""
        if self._chat_model is not None:
            return self._chat_model

        if self.provider == "gemini":
            self._chat_model = self._build_gemini()
        elif self.provider == "openai":
            self._chat_model = self._build_openai()
        elif self.provider == "anthropic":
            self._chat_model = self._build_anthropic()
        elif self.provider == "ollama":
            self._chat_model = self._build_ollama()

        return self._chat_model

    # -- provider builders ---------------------------------------------------

    def _build_gemini(self) -> Any:
        """Build a ChatGoogleGenerativeAI instance."""
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=self._model_name,
            google_api_key=os.environ.get("GEMINI_API_KEY", ""),
            temperature=self.temperature,
            max_output_tokens=self.max_tokens,
            timeout=self.timeout,
        )

    def _build_openai(self) -> Any:
        """Build a ChatOpenAI instance."""
        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            raise ImportError(
                "OpenAI provider requires 'langchain-openai'. "
                "Install it: pip install langchain-openai"
            )

        return ChatOpenAI(
            model=self._model_name,
            api_key=os.environ.get("OPENAI_API_KEY", ""),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.timeout,
        )

    def _build_anthropic(self) -> Any:
        """Build a ChatAnthropic instance."""
        try:
            from langchain_anthropic import ChatAnthropic
        except ImportError:
            raise ImportError(
                "Anthropic provider requires 'langchain-anthropic'. "
                "Install it: pip install langchain-anthropic"
            )

        return ChatAnthropic(
            model=self._model_name,
            api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.timeout,
        )

    def _build_ollama(self) -> Any:
        """Build a ChatOllama instance for local LLMs."""
        try:
            from langchain_ollama import ChatOllama
        except ImportError:
            raise ImportError(
                "Ollama provider requires 'langchain-ollama'. "
                "Install it: pip install langchain-ollama"
            )

        base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
        return ChatOllama(
            model=self._model_name,
            base_url=base_url,
            temperature=self.temperature,
            num_predict=self.max_tokens,
        )

    # -- core call with retry ------------------------------------------------

    def _call_llm(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """Send a chat completion request with exponential backoff + jitter."""
        from langchain_core.messages import SystemMessage, HumanMessage

        model = self._get_model()
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        last_err: Exception | None = None
        
        with _API_SEMAPHORE:
            for attempt in range(self.max_retries + 1):
                try:
                    response = model.invoke(messages)
                    return response.content
                except Exception as exc:  # noqa: BLE001
                    last_err = exc
                    if attempt < self.max_retries:
                        wait = min(60, (3 ** attempt) + random.uniform(0, 2))
                        logger.warning(
                            "LLM call failed (attempt %d/%d): %s — retrying in %.1fs",
                            attempt + 1,
                            self.max_retries + 1,
                            str(exc)[:200],
                            wait,
                        )
                        time.sleep(wait)
            raise RuntimeError(f"LLM call failed after {self.max_retries + 1} attempts: {last_err}")

    # -- review a diff chunk -------------------------------------------------

    def review_chunk(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> list[dict[str, Any]]:
        """Review a diff chunk; return validated issue list.

        On schema failure, re-prompts with the validator error (up to
        ``max_retries`` times), then returns whatever valid subset was found.
        """
        raw = self._call_llm(system_prompt, user_prompt, temperature, max_tokens)
        issues = extract_json_array(raw)
        valid = validate_issues(issues)

        if issues and not valid:
            # Re-prompt once with schema error hint
            logger.warning("Schema validation failed; attempting re-prompt")
            repair_prompt = (
                "Your previous response contained issues that did not match the "
                "required schema. Each item MUST have: file (str), line (int), "
                "severity (info|warn|error), message (str). "
                "Return a corrected JSON array."
            )
            raw2 = self._call_llm(system_prompt, repair_prompt, temperature, max_tokens)
            issues2 = extract_json_array(raw2)
            valid = validate_issues(issues2)

        return valid

    # -- summarize PR --------------------------------------------------------

    def summarize_pr(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """Generate a PR-level summary.  Returns raw markdown string."""
        return self._call_llm(
            system_prompt,
            user_prompt,
            temperature=temperature or 0.2,
            max_tokens=max_tokens or 1500,
        )
