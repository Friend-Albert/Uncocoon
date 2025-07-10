import unittest
from unittest.mock import patch, MagicMock, ANY

from smartbrief.notifier import Notifier
import json
import os

from smartbrief.llm_processor import LLMProcessor
from smartbrief.database import Database
from smartbrief.config import load_config

class TestBriefGenerationRealLLM(unittest.TestCase):
    """
    Test case for generating a brief using a REAL LLM and REAL unprocessed news
    from the database, ensuring their processed status is NOT altered.
    
    WARNING: This test will make actual API calls to the configured LLM service
    and interact with the real database. This may incur costs and requires
    unprocessed news to be present in the database for meaningful results.
    """

    def setUp(self):
        """
        Load real configuration and initialize real Database and LLMProcessor instances.
        """
        # Load the real configuration using the existing load_config function
        self.config = load_config()
        
        # Initialize real Database and LLMProcessor
        self.db = Database(self.config)
        self.llm_processor = LLMProcessor(self.config)
        self.notifier = Notifier(self.config)

        # Ensure the database is initialized (creates tables if they don't exist)
        self.db.initialize_db()

    def tearDown(self):
        """
        Close the database connection after tests.
        """
        self.db.close()

    def test_generate_brief_from_real_unprocessed_news(self):
        """
        Tests the process of fetching real unprocessed news and generating a brief
        using the real LLM, ensuring no changes are made to the processed status
        in the database. This test also verifies email sending with mocked SMTP.
        """
        # --- Arrange ---
        # Mock mark_article_as_sent to ensure it's not called
        with patch.object(self.db, 'mark_article_as_sent') as mock_mark_as_sent:
            # --- Act ---
            # Get real unprocessed articles from the database
            unprocessed_news = self.db.get_unsent_articles_for_briefing()
            
            # Check if there are any unprocessed news to generate a brief from
            if not unprocessed_news:
                self.skipTest("No unprocessed news found in the database to generate a brief. Please run data_fetcher first.")

            # Generate brief using the real LLMProcessor
            generated_brief_json_str, usage_data = self.llm_processor.generate_briefing_analysis(unprocessed_news)

            # --- Assert ---
            # 1. Verify that mark_article_as_sent was NOT called
            mock_mark_as_sent.assert_not_called()

            # 2. Verify that a brief was generated and is in JSON format
            self.assertIsNotNone(generated_brief_json_str, "Generated brief should not be None")
            self.assertIsInstance(generated_brief_json_str, dict, "Generated brief should be a dict (JSON format)")

            # Parse the JSON string
            try:
                parsed_brief = generated_brief_json_str
            except json.JSONDecodeError:
                self.fail("Generated brief is not a valid JSON string.")

            # Extract analysis and articles from the parsed JSON
            analysis = {
                "review": parsed_brief.get("review", ""),
                "focus_points": parsed_brief.get("focus_points", [])
            }
            articles = parsed_brief.get("articles", [])

            self.assertIn("review", parsed_brief, "Parsed brief should contain 'review' key")
            self.assertIn("focus_points", parsed_brief, "Parsed brief should contain 'focus_points' key")
            self.assertIsInstance(parsed_brief["review"], str, "Review should be a string")
            self.assertIsInstance(parsed_brief["focus_points"], list, "Focus points should be a list")
            self.assertGreater(len(parsed_brief["review"]), 100, "Generated brief review should not be empty or too short")

            # Dummy values for tokens and cost for testing email sending
            total_tokens = usage_data.get("total_tokens", 100) if usage_data else 100
            estimated_cost = usage_data.get("estimated_cost", 0.001) if usage_data else 0.001

            # --- Test Email Sending ---
            with patch.object(self.notifier, '_send_email') as mock_send_email:
                # Call the method that sends the scheduled briefing
                success = self.notifier.send_scheduled_briefing(analysis, articles, total_tokens, estimated_cost)
                
                # Assert that _send_email was called
                mock_send_email.assert_called_once()
                self.assertTrue(success, "Email sending should be successful (mocked)")

                # Optionally, assert the arguments passed to _send_email
                # The subject is dynamically generated, so we'll check for its presence
                # The html_content is also dynamically generated, so we'll check its type and length
                call_args, call_kwargs = mock_send_email.call_args
                sent_subject = call_args[0]
                sent_html_content = call_args[1]

                self.assertIsInstance(sent_subject, str)
                self.assertIn("科技财经简报", sent_subject) # Check for part of the subject
                self.assertIsInstance(sent_html_content, str)
                self.assertGreater(len(sent_html_content), 100) # Basic length check for HTML content
                self.assertIn("<h1>", sent_html_content) # Check for HTML heading tag

            # Optional: Print the generated brief for inspection
            print("\n--- Generated Brief (JSON) ---")
            print(generated_brief_json_str)
            print("-----------------------")

if __name__ == '__main__':
    unittest.main(argv=['first-arg-is-ignored'], exit=False)
