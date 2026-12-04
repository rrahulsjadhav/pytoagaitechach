"""OpenAI-compatible LLM settings for the Atlas project."""

from openai import OpenAI
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ATLAS_",
        extra="ignore",
    )

    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr | None = None
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 20.0
    llm_max_retries: int = 2

    def create_client(self) -> OpenAI:
        """Create an OpenAI-compatible client after a key has been configured."""
        api_key = (
            self.llm_api_key.get_secret_value() if self.llm_api_key is not None else ""
        )
        if not api_key:
            raise ValueError(
                "Set ATLAS_LLM_API_KEY in the environment or .env before making "
                "LLM requests."
            )
        return OpenAI(
            base_url=self.llm_base_url,
            api_key=api_key,
            timeout=self.llm_timeout_seconds,
            max_retries=self.llm_max_retries,
        )
