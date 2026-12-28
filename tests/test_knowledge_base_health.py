import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager
from core.knowledge_base_service import KnowledgeBaseService

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from gui.pages.knowledge_bases_page import KnowledgeBasesPage


class KnowledgeBaseHealthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "health.db"))
        self.service = KnowledgeBaseService(self.db)
        self.kb_id = self.db.create_knowledge_base("研发资料")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_empty_knowledge_base_has_zero_health_counts(self):
        report = self.service.get_maintenance_report(self.kb_id)
        self.assertEqual(report["document_count"], 0)
        self.assertEqual(report["failed_count"], 0)
        self.assertEqual(report["empty_count"], 0)
        self.assertEqual(report["duplicate_group_count"], 0)

    def test_report_counts_failed_empty_and_duplicate_documents(self):
        first = self.db.create_document("a.md", "a.md", "md", 12, "/same/a.md", self.kb_id)
        second = self.db.create_document("b.md", "b.md", "md", 12, "/same/a.md", self.kb_id)
        failed = self.db.create_document("bad.pdf", "bad.pdf", "pdf", 20, "/bad.pdf", self.kb_id)
        self.db.update_document_status(failed, "failed", "解析失败")
        self.db.update_document_status(first, "completed")
        self.db.update_document_chunks(first, 2)
        self.db.update_document_status(second, "completed")

        report = self.db.get_maintenance_report(self.kb_id)
        self.assertEqual(report["document_count"], 3)
        self.assertEqual(report["failed_count"], 1)
        self.assertEqual(report["empty_count"], 1)
        self.assertEqual(report["duplicate_group_count"], 1)

    def test_duplicate_lookup_returns_other_documents_with_same_path_and_size(self):
        first = self.db.create_document("a.md", "a.md", "md", 12, "/same/a.md", self.kb_id)
        second = self.db.create_document("b.md", "b.md", "md", 12, "/same/a.md", self.kb_id)

        duplicates = self.db.find_duplicate_documents(first)

        self.assertEqual([document["id"] for document in duplicates], [second])
        self.assertEqual(duplicates[0]["file_path"], "/same/a.md")

    def test_knowledge_base_page_exposes_health_check(self):
        page = KnowledgeBasesPage()
        self.assertTrue(hasattr(page, "health_btn"))
        self.assertTrue(hasattr(page, "health_label"))
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
