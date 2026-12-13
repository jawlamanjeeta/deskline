"""Select the streaming LLM independently of the voice pipeline."""

import os
from dataclasses import dataclass

from livekit.agents import NOT_GIVEN, llm

GEMINI_MODEL = "gemini-3.5-flash-lite"
PROVIDERS = {
    "gemini": (GEMINI_MODEL, "GOOGLE_API_KEY"),
    "groq": ("qwen/qwen3.8-27b", "GROQ_API_KEY"),
}


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    model: str
    key_variable: str

    @classmethod
    def from_env(cls) -> "LLMSettings":
        provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
        if provider not in PROVIDERS:
            raise ValueError("LLM_PROVIDER must be gemini or groq.")
        default_model, key_variable = PROVIDERS[provider]
        model = os.getenv("LLM_MODEL", "").strip() or default_model
        return cls(provider=provider, model=model, key_variable=key_variable)

    def create(self) -> llm.LLM:
        api_key = os.getenv(self.key_variable, "").strip()
        if not api_key:
            raise ValueError(f"Set {self.key_variable} in the root .env file.")

        if self.provider == "gemini":
            from livekit.plugins import google

            thinking = {"thinking_level": "minimal"} if self.model == GEMINI_MODEL else NOT_GIVEN
            return google.LLM(
                model=self.model,
                api_key=api_key,
                vertexai=False,
                thinking_config=thinking,
                automatic_function_calling_config={"disable": True},
            )

        try:
            from livekit.plugins import groq
        except ImportError as exc:
            raise ValueError("Groq requires the optional livekit-plugins-groq package.") from exc
        return groq.LLM(model=self.model, api_key=api_key)
