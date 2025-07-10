# /Users/carpediem/project/SmartBrief/test_database.py

import unittest
import os
import json
from datetime import datetime

# Assuming database.py is in the same directory
from smartbrief.database import Database

class TestDatabase(unittest.TestCase):
    """
    Unit tests for the Database class.
    """

    def setUp(self):
        """
        Set up a temporary database for each test.
        This method is called before each test function is executed.
        """
        self.db_file = "test.db"
        self.config = {"database": {"path": self.db_file}}
        self.db = Database(self.config)
        self.db.initialize_db()

        # Sample data for testing
        self.sample_article_1 = {
            "title": "Test Article 1",
            "link": "http://example.com/1",
            "published_date": datetime(2023, 1, 1, 12, 0, 0),
            "importance": "High",
            "summary": "This is a test summary.",
            "entities": ["test", "example"]
        }
        self.sample_article_2 = {
            "title": "Test Article 2",
            "link": "http://example.com/2",
            "published_date": datetime(2023, 1, 2, 12, 0, 0),
            "importance": "Medium",
            "summary": "Another summary.",
            "entities": ["another", "test"]
        }

    def tearDown(self):
        """
        Clean up by closing the connection and deleting the temporary database file.
        This method is called after each test function is executed.
        """
        self.db.close()
        if os.path.exists(self.db_file):
            os.remove(self.db_file)

    def test_initialization(self):
        """
        Test if the database file and the 'articles' table are created successfully.
        """
        self.assertTrue(os.path.exists(self.db_file))
        # Check if the table exists by trying to query it
        try:
            self.db.conn.execute("SELECT * FROM articles LIMIT 1")
        except Exception as e:
            self.fail(f"Table 'articles' was not created successfully. Error: {e}")

    def test_save_and_check_existence(self):
        """
        Test saving an article and then checking for its existence.
        """
        # --- Act & Assert ---
        self.assertFalse(self.db.article_exists(self.sample_article_1['link']), "Article should not exist before saving.")
        
        article_id = self.db.save_article(self.sample_article_1)
        
        self.assertIsNotNone(article_id, "save_article should return the new row ID.")
        self.assertTrue(self.db.article_exists(self.sample_article_1['link']), "Article should exist after saving.")

    def test_prevent_duplicate_links(self):
        """
        Test that saving an article with a duplicate link is prevented.
        """
        # --- Arrange ---
        self.db.save_article(self.sample_article_1) # Save the first time
        
        # --- Act ---
        # Try to save the same article again
        duplicate_id = self.db.save_article(self.sample_article_1)
        
        # --- Assert ---
        self.assertIsNone(duplicate_id, "Saving a duplicate article should return None.")

    def test_get_unsent_articles(self):
        """
        Test retrieving only articles that have not been sent in a briefing.
        """
        # --- Arrange ---
        id1 = self.db.save_article(self.sample_article_1)
        id2 = self.db.save_article(self.sample_article_2)
        self.assertIsNotNone(id1)
        self.assertIsNotNone(id2)

        # Mark the first article as sent
        self.db.mark_article_as_sent(id1, 'briefing')

        # --- Act ---
        unsent_articles = self.db.get_unsent_articles_for_briefing()

        # --- Assert ---
        self.assertEqual(len(unsent_articles), 1, "Should only retrieve one unsent article.")
        self.assertEqual(unsent_articles[0]['link'], self.sample_article_2['link'], "The retrieved article should be the correct one.")

    def test_mark_article_as_sent(self):
        """
        Test the logic for marking an article as sent for both briefing and alert.
        """
        # --- Arrange ---
        article_id = self.db.save_article(self.sample_article_1)
        self.assertIsNotNone(article_id)

        # --- Act ---
        self.db.mark_article_as_sent(article_id, 'briefing')
        self.db.mark_article_as_sent(article_id, 'alert')

        # --- Assert ---
        # Retrieve the article directly to check its state
        cursor = self.db.conn.execute("SELECT * FROM articles WHERE id = ?", (article_id,))
        updated_article = cursor.fetchone()
        
        self.assertEqual(updated_article['is_sent_in_briefing'], 1, "is_sent_in_briefing should be True (1).")
        self.assertEqual(updated_article['is_sent_as_alert'], 1, "is_sent_as_alert should be True (1).")

    def test_mark_article_invalid_type(self):
        """
        Test that an invalid type for marking as sent raises a ValueError.
        """
        with self.assertRaises(ValueError):
            self.db.mark_article_as_sent(1, 'invalid_type')

    def test_data_retrieval_integrity(self):
        """
        Test if all data is saved and retrieved with the correct types.
        """
        # --- Arrange ---
        self.db.save_article(self.sample_article_1)

        # --- Act ---
        retrieved_articles = self.db.get_unsent_articles_for_briefing()
        article = retrieved_articles[0]

        # --- Assert ---
        self.assertEqual(article['title'], self.sample_article_1['title'])
        self.assertEqual(article['link'], self.sample_article_1['link'])
        self.assertEqual(article['importance'], self.sample_article_1['importance'])
        self.assertEqual(article['summary'], self.sample_article_1['summary'])
        
        # Check if the JSON string is correctly converted back to a list
        retrieved_entities = json.loads(article['entities'])
        self.assertEqual(retrieved_entities, self.sample_article_1['entities'])

if __name__ == '__main__':
    unittest.main(argv=['first-arg-is-ignored'], exit=False)
