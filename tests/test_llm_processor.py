# /Users/carpediem/project/SmartBrief/test_llm_processor.py

import unittest
from unittest.mock import patch, MagicMock, call
import json

# Assuming llm_processor.py is in the same directory
from smartbrief.llm_processor import LLMProcessor

class TestLLMProcessor(unittest.TestCase):
    """
    Unit tests for the LLMProcessor class.
    """

    def setUp(self):
        """
        Set up a mock configuration and a sample article for each test.
        """
        self.config = {
            "openai": {
                "api_key": "fake_api_key",
                "model": "gpt-test"
            }
        }
        self.processor = LLMProcessor(self.config)
        self.sample_article = {
            "title": "Test AI Article",
            "link": "http://example.com/ai-article",
            "summary": "A brief summary about an AI breakthrough.",
            "content": "This is the original content from the RSS feed."
        }

    @patch('smartbrief.llm_processor.openai.OpenAI')
    def test_process_article_stage1_filter_unimportant(self, mock_openai_client):
        """
        Test that an article deemed '不重要' in stage 1 is correctly filtered out.
        """
        # --- Arrange ---
        mock_create = mock_openai_client.return_value.chat.completions.create
        mock_response_content = json.dumps({"importance": "不重要", "summary": "summary", "entities": []})
        mock_create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(content=mock_response_content))],
            usage=MagicMock(prompt_tokens=10, completion_tokens=10, total_tokens=20)
        )

        # --- Act ---
        result, usage = self.processor.process_single_article(self.sample_article)

        # --- Assert ---
        self.assertIsNone(result, "Result should be None for unimportant articles.")
        mock_create.assert_called_once()

    @patch('smartbrief.llm_processor.LLMProcessor._fetch_article_content')
    @patch('smartbrief.llm_processor.openai.OpenAI')
    def test_process_article_high_importance_triggers_fetch(self, mock_openai_client, mock_fetch):
        """
        Test that a '高' importance article triggers a full content fetch and stage 2 processing.
        """
        # --- Arrange ---
        mock_create = mock_openai_client.return_value.chat.completions.create
        
        # Mock stage 1 response
        mock_response_stage1 = MagicMock(
            choices=[MagicMock(message=MagicMock(content=json.dumps({"importance": "高", "summary": "s1", "entities": []})))],
            usage=MagicMock(prompt_tokens=10, completion_tokens=10, total_tokens=20)
        )

        # Mock stage 2 response
        mock_response_stage2 = MagicMock(
            choices=[MagicMock(message=MagicMock(content=json.dumps({
                "summary": "This is a deep summary.",
                "entities": ["AI", "Test"],
                "importance": "高"
            })))],
            usage=MagicMock(prompt_tokens=100, completion_tokens=50, total_tokens=150)
        )
        
        mock_create.side_effect = [mock_response_stage1, mock_response_stage2]
        mock_fetch.return_value = "This is the full article content."

        # --- Act ---
        result, usage = self.processor.process_single_article(self.sample_article)

        # --- Assert ---
        self.assertIsNotNone(result)
        mock_fetch.assert_called_once_with(self.sample_article['link'])
        self.assertEqual(mock_create.call_count, 2, "API should be called for both stages.")
        self.assertEqual(result['summary'], "This is a deep summary.")
        self.assertEqual(result['importance'], "高")

    @patch('smartbrief.llm_processor.LLMProcessor._fetch_article_content')
    @patch('smartbrief.llm_processor.openai.OpenAI')
    def test_process_article_fetch_fails_uses_summary(self, mock_openai_client, mock_fetch):
        """
        Test that if fetching content fails, it falls back to using the article's summary for stage 2.
        """
        # --- Arrange ---
        mock_create = mock_openai_client.return_value.chat.completions.create

        # Mock stage 1 response to trigger stage 2
        mock_response_stage1 = MagicMock(
            choices=[MagicMock(message=MagicMock(content=json.dumps({"importance": "中", "summary": "s1", "entities": []})))],
            usage=MagicMock(prompt_tokens=10, completion_tokens=10, total_tokens=20)
        )

        # Mock stage 2 response
        mock_response_stage2 = MagicMock(
            choices=[MagicMock(message=MagicMock(content=json.dumps({
                "summary": "Summary based on fallback content.",
                "entities": [],
                "importance": "中"
            })))],
            usage=MagicMock(prompt_tokens=20, completion_tokens=20, total_tokens=40)
        )

        mock_create.side_effect = [mock_response_stage1, mock_response_stage2]
        mock_fetch.return_value = "" # Mock fetch failure

        # --- Act ---
        result, usage = self.processor.process_single_article(self.sample_article)

        # --- Assert ---
        self.assertIsNotNone(result)
        mock_fetch.assert_called_once_with(self.sample_article['link'])
        self.assertEqual(mock_create.call_count, 2)
        
        # Check that the content passed to stage 2 was the summary
        stage2_call_args = mock_create.call_args_list[1]
        user_prompt_arg = stage2_call_args.kwargs['messages'][1]['content']
        self.assertIn(f"<content>\n                {self.sample_article['summary']}\n                </content>", user_prompt_arg)
        
        self.assertEqual(result['summary'], "Summary based on fallback content.")

    @patch('smartbrief.llm_processor.openai.OpenAI')
    def test_generate_briefing_analysis(self, mock_openai_client):
        """
        Test the generation of the briefing analysis.
        """
        # --- Arrange ---
        mock_create = mock_openai_client.return_value.chat.completions.create
        articles_for_briefing = [
            {"title": "Article A", "summary": "Summary A"},
            {"title": "Article B", "summary": "Summary B"}
        ]
        mock_response_content = json.dumps({
            "review": "A summary of the period.",
            "focus_points": [{"point": "AI Stocks", "reason": "They are rising."}]
        })
        mock_create.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(content=mock_response_content))],
            usage=MagicMock(prompt_tokens=10, completion_tokens=10, total_tokens=20)
        )

        # --- Act ---
        analysis, usage = self.processor.generate_briefing_analysis(articles_for_briefing)

        # --- Assert ---
        self.assertIsNotNone(analysis)
        mock_create.assert_called_once()
        self.assertEqual(analysis['review'], "A summary of the period.")
        self.assertEqual(len(analysis['focus_points']), 1)
        self.assertEqual(analysis['focus_points'][0]['point'], "AI Stocks")

    def test_no_api_key(self):
        """
        Test that methods raise an exception if the API key is not configured.
        """
        # --- Arrange ---
        processor_no_key = LLMProcessor({"openai": {}})
        
        # --- Act & Assert ---
        with self.assertRaises(Exception):
            processor_no_key.process_single_article(self.sample_article)
        with self.assertRaises(Exception):
            processor_no_key.generate_briefing_analysis([])

if __name__ == '__main__':
    # Correctly reference the module for discovery
    unittest.main(module='tests.test_llm_processor', exit=False)
