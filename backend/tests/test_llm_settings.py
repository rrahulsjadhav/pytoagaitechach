import pytest

from atlas.llm_settings import LLMSettings


def test_llm_settings_require_key_only_when_creating_client() -> None:
    settings = LLMSettings(llm_api_key=None)

    assert settings.llm_model == "gpt-4o-mini"
    with pytest.raises(ValueError, match="ATLAS_LLM_API_KEY"):
        settings.create_client()
