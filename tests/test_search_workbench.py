import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from core.database import DatabaseManager

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from gui.pages.search_page import SearchPage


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


class WorkbenchSearchService:
    def __init__(self):
        self.history_calls = []
        self.items = [
            {"document_id": 1, "original_name": "alpha.md", "file_type": "md", "content": "alpha"},
            {"document_id": 2, "original_name": "beta.md", "file_type": "md", "content": "beta"},
        ]

    def list_knowledge_bases(self):
        return [{"id": 7, "name": "研发资料"}]

    def list_file_types(self, kb_id=None):
        return ["pdf", "md"]

    def search_documents_with_meta(self, keywords, **kwargs):
        offset = kwargs.get("offset", 0)
        limit = kwargs.get("limit", 500)
        results = self.items[offset:offset + limit]
        return {
            "results": results,
            "total": len(self.items),
            "has_more": offset + len(results) < len(self.items),
            "scanned_documents": len(self.items),
            "duration_ms": 1.0,
            "truncated": False,
        }

    def record_search_history(self, criteria, max_items=20):
        self.history_calls.append((criteria, max_items))

    def list_search_history(self, limit=20):
        return []

    def list_saved_searches(self):
        return []


class SearchWorkbenchGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_search_page_exposes_history_and_saved_search_controls(self):
        page = SearchPage()

        self.assertTrue(hasattr(page, "history_combo"))
        self.assertTrue(hasattr(page, "saved_search_combo"))
        self.assertTrue(hasattr(page, "save_search_btn"))
        self.assertTrue(hasattr(page, "rename_saved_btn"))
        self.assertTrue(hasattr(page, "delete_saved_btn"))
        page.deleteLater()

    def test_search_page_builds_and_applies_search_criteria(self):
        page = SearchPage()
        page.kb_combo.addItem("研发资料", 7)
        page.file_type_combo.addItem("PDF", "pdf")
        page.keyword_input.setText("数据库 事务")
        page.mode_combo.setCurrentIndex(1)
        page.kb_combo.setCurrentIndex(0)
        page.file_type_combo.setCurrentIndex(1)
        page.tag_input.setText("重点")
        page.favorite_only.setChecked(True)
        page.sort_combo.setCurrentIndex(1)

        criteria = page._current_search_criteria()
        page.keyword_input.clear()
        page.mode_combo.setCurrentIndex(0)
        page.kb_combo.setCurrentIndex(-1)
        page.file_type_combo.setCurrentIndex(-1)
        page.tag_input.clear()
        page.favorite_only.setChecked(False)
        page.sort_combo.setCurrentIndex(0)
        page._apply_search_criteria(criteria)

        self.assertEqual(page.keyword_input.text(), "数据库 事务")
        self.assertEqual(page.mode_combo.currentData(), "any")
        self.assertEqual(page.kb_combo.currentData(), 7)
        self.assertEqual(page.file_type_combo.currentData(), "pdf")
        self.assertEqual(page.tag_input.text(), "重点")
        self.assertTrue(page.favorite_only.isChecked())
        self.assertEqual(page.sort_combo.currentData(), "filename")
        page.deleteLater()

    def test_search_records_history_after_successful_search(self):
        page = SearchPage()
        service = WorkbenchSearchService()
        page.service = service
        page.search_page_size = 1
        page.keyword_input.setText("alpha")

        page.search()
        page.load_more_results()

        self.assertEqual(len(service.history_calls), 1)
        self.assertEqual(service.history_calls[0][0]["keywords"], "alpha")
        page.deleteLater()

    def test_search_page_restores_saved_search(self):
        page = SearchPage()
        page.kb_combo.addItem("研发资料", 7)
        page.file_type_combo.addItem("PDF", "pdf")
        page.saved_searches = [{
            "id": 3,
            "name": "数据库资料",
            "criteria": {
                "keywords": "数据库",
                "match_mode": "any",
                "kb_id": 7,
                "file_type": "pdf",
                "tag": "重点",
                "favorite_only": True,
                "sort_by": "filename",
            },
        }]

        page.restore_saved_search(0)

        self.assertEqual(page.keyword_input.text(), "数据库")
        self.assertEqual(page.mode_combo.currentData(), "any")
        self.assertEqual(page.kb_combo.currentData(), 7)
        self.assertEqual(page.file_type_combo.currentData(), "pdf")
        self.assertEqual(page.tag_input.text(), "重点")
        self.assertTrue(page.favorite_only.isChecked())
        self.assertEqual(page.sort_combo.currentData(), "filename")
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
