# /Users/carpediem/project/SmartBrief/test_notifier.py

import unittest
from unittest.mock import patch, mock_open
import email
from email.header import decode_header
from email.message import Message
import yaml
import os
import socket # Import socket
import time

from smartbrief.notifier import Notifier

class TestNotifier(unittest.TestCase):
    """
    Unit tests for the Notifier class.
    """

    def setUp(self):
        """
        Set up a mock configuration and sample data for each test.
        """
        self.config = {
            "smtp": {
                "server": "smtp.test.com",
                "port": 587,
                "ssl": False,
                "username": "testuser",
                "password": "testpass",
                "sender_email": "from@test.com",
                "receiver_email": "to@test.com"
            }
        }
        self.notifier = Notifier(self.config)

        self.sample_briefing_analysis = {
            "review": "A calm week in the markets.",
            "focus_points": [
                {"point": "Keep an eye on tech stocks", "reason": "Upcoming earnings reports."}
            ]
        }
        self.sample_briefing_articles = [
            {"title": "Article 1 (Low)", "summary": "Summary 1", "link": "http://example.com/1", "importance": "Low"},
            {"title": "Article 2 (High)", "summary": "Summary 2", "link": "http://example.com/2", "importance": "High"}
        ]

    @patch('smtplib.SMTP')
    def test_send_email_success(self, mock_smtp):
        """Test successful email sending via SMTP with STARTTLS."""
        # Arrange
        instance = mock_smtp.return_value
        
        # Act
        success = self.notifier._send_email("Test Subject", "<p>Hello</p>")

        # Assert
        self.assertTrue(success)
        instance.starttls.assert_called_once()
        instance.login.assert_called_with("testuser", "testpass")
        instance.sendmail.assert_called_once()

    @patch('smtplib.SMTP_SSL')
    def test_send_email_ssl_success(self, mock_smtp_ssl):
        """Test successful email sending via SMTP_SSL."""
        # Arrange
        self.notifier.ssl = True
        instance = mock_smtp_ssl.return_value
        
        # Act
        success = self.notifier._send_email("Test Subject", "<p>Hello</p>")

        # Assert
        self.assertTrue(success)
        instance.login.assert_called_with("testuser", "testpass")
        instance.sendmail.assert_called_once()

    @patch('smartbrief.notifier.logger')
    @patch('smtplib.SMTP', side_effect=Exception("Connection failed"))
    def test_send_email_failure(self, mock_smtp, mock_logger):
        """Test that _send_email returns False and logs an error on failure."""
        # Act
        success = self.notifier._send_email("Fail Subject", "<p>Fail</p>")

        # Assert
        self.assertFalse(success)
        mock_logger.error.assert_called_with("发送邮件时出错: Connection failed")

    @patch('time.sleep') # Mock time.sleep to speed up the test
    @patch('smartbrief.notifier.Notifier._send_email')
    def test_send_briefing_retry_logic(self, mock_send_email, mock_sleep):
        """Test the retry logic in send_scheduled_briefing."""
        # Arrange
        mock_send_email.side_effect = [False, False, True] # Fails twice, succeeds on the third try

        # Act
        success = self.notifier.send_scheduled_briefing({}, [], 0, 0)

        # Assert
        self.assertTrue(success)
        self.assertEqual(mock_send_email.call_count, 3)
        mock_sleep.assert_has_calls([patch.call(1), patch.call(2)])

    @patch('time.sleep')
    @patch('smartbrief.notifier.Notifier._send_email')
    def test_send_briefing_max_retries_failed(self, mock_send_email, mock_sleep):
        """Test that sending fails after the maximum number of retries."""
        # Arrange
        mock_send_email.return_value = False # Always fail

        # Act
        success = self.notifier.send_scheduled_briefing({}, [], 0, 0)

        # Assert
        self.assertFalse(success)
        self.assertEqual(mock_send_email.call_count, 3)

    @patch('builtins.open', new_callable=mock_open)
    @patch('os.makedirs')
    @patch('smartbrief.notifier.Notifier._send_email')
    def test_send_scheduled_briefing_saves_on_success(self, mock_send_email, mock_makedirs, mock_file):
        """
        Test that send_scheduled_briefing calls _save_briefing on successful email send.
        """
        # --- Arrange ---
        mock_send_email.return_value = True

        # --- Act ---
        success = self.notifier.send_scheduled_briefing(
            self.sample_briefing_analysis,
            self.sample_briefing_articles,
            123,
            0.0123
        )

        # --- Assert ---
        self.assertTrue(success)
        mock_send_email.assert_called_once()
        
        # Verify directory creation and file writing
        mock_makedirs.assert_called_once()
        mock_file.assert_called_once()
        
        # Check the content written to the file
        handle = mock_file()
        written_content = handle.write.call_args[0][0]
        
        self.assertIn("# 科技财经简报", written_content)
        self.assertIn("A calm week in the markets.", written_content) # From review
        self.assertIn("Article 2 (High)", written_content) # From article title
        self.assertIn("[阅读原文](http://example.com/2)", written_content)


    # --- Integration Test ---
    @unittest.skipIf(os.environ.get("NO_INTEGRATION_TESTS"), "Skipping real email sending test")
    def test_send_real_email(self):
        """
        Integration test: Attempts to send a real email using configuration from config.yaml.
        This test requires valid SMTP credentials and network connectivity.
        """
        print("\n--- Running real email sending test ---")
        try:
            with open("config/config.yaml", 'r', encoding='utf-8') as f:
                config = yaml.safe_load(f)
            
            if "smtp" not in config or not all(key in config["smtp"] for key in ["server", "port", "username", "password", "sender_email", "receiver_email"]):
                self.fail("SMTP configuration missing or incomplete in config/config.yaml.")

            real_notifier = Notifier(config)
            analysis = {'review': 'Review of the week.', 'focus_points': []}
            articles = [
                {"title": "Test Article 1", "summary": "Summary 1.", "link": "http://test.com/1", "importance": "High"}
            ]
            
            print(f"Attempting to send real email to {config['smtp']['receiver_email']}...")
            success = real_notifier.send_scheduled_briefing(analysis, articles, 100, 0.001)
            self.assertTrue(success, "send_scheduled_briefing should return True on success.")
            print("Real email sending attempt finished. Check your inbox and the 'briefs' directory.")

        except FileNotFoundError:
            self.fail("config/config.yaml not found.")
        except Exception as e:
            self.fail(f"Real email sending test failed: {e}")

if __name__ == '__main__':
    unittest.main(argv=['first-arg-is-ignored'], exit=False)
