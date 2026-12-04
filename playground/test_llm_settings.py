import unittest

from llm_settings import LLMSettings


class LLMSettingsTests(unittest.TestCase):
    def test_defaults_match_the_project_llm_configuration(self) -> None:
        settings = LLMSettings(llm_api_key=None)

        self.assertEqual(settings.llm_model, "gpt-4o-mini")
        self.assertEqual(settings.llm_base_url, "https://api.openai.com/v1")
        with self.assertRaisesRegex(ValueError, "ATLAS_LLM_API_KEY"):
            settings.create_client()


if __name__ == "__main__":
    unittest.main()
