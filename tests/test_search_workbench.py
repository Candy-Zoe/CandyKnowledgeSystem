import json
import tempfile
import time
import unittest
from pathlib import Path

from core.database import DatabaseManager


class SearchWorkbenchDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "workbench.db"))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_search_history_deduplicates_and_keeps_recent_limit(self):
        first = {"keywords": "alpha", "match_mode": "all"}
        second = {"keywords": "beta", "match_mode": "any"}
        third = {"keywords": "gamma", "match_mode": "all"}

        self.db.record_search_history(first, max_items=2)
        time.sleep(0.001)
        self.db.record_search_history(second, max_items=2)
        time.sleep(0.001)
        self.db.record_search_history(third, max_items=2)
        time.sleep(0.001)
        self.db.record_search_history(first, max_items=2)

        history = self.db.list_search_history(limit=2)

        self.assertEqual([item["criteria"] for item in history], [first, third])
        self.assertEqual(len(history), 2)

    def test_search_history_returns_safe_value_for_invalid_json(self):
        conn = self.db.get_connection()
        conn.execute(
            "INSERT INTO search_history (criteria_json, last_used_at) VALUES (?, ?)",
            ("{broken", "2099-01-01T00:00:00"),
        )
        conn.commit()
        conn.close()

        history = self.db.list_search_history()

        self.assertEqual(history[0]["criteria"], {})

    def test_saved_search_crud_round_trip(self):
        criteria = {
            "keywords": "数据库 事务",
            "match_mode": "all",
            "kb_id": 2,
            "file_type": "pdf",
            "tag": "重点",
            "favorite_only": True,
            "sort_by": "relevance",
        }

        saved_id = self.db.create_saved_search("数据库资料", criteria)
        self.assertGreater(saved_id, 0)
        saved = self.db.list_saved_searches()
        self.assertEqual(saved[0]["id"], saved_id)
        self.assertEqual(saved[0]["name"], "数据库资料")
        self.assertEqual(saved[0]["criteria"], criteria)

        updated = {"keywords": "数据库连接池", "match_mode": "any"}
        self.assertTrue(self.db.update_saved_search(saved_id, "连接池资料", updated))
        self.assertEqual(self.db.list_saved_searches()[0]["criteria"], updated)
        self.assertTrue(self.db.delete_saved_search(saved_id))
        self.assertEqual(self.db.list_saved_searches(), [])
        self.assertFalse(self.db.delete_saved_search(saved_id))

    def test_saved_search_rejects_blank_name(self):
        with self.assertRaises(ValueError):
            self.db.create_saved_search("  ", {"keywords": "alpha"})

        self.assertEqual(self.db.list_saved_searches(), [])


if __name__ == "__main__":
    unittest.main()
