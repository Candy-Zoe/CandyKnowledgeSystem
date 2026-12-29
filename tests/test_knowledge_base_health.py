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

    def test_report_lists_actionable_issue_documents(self):
        failed = self.db.create_document("failed.md", "failed.md", "md", 10, "/missing-failed.md", self.kb_id)
        empty = self.db.create_document("empty.md", "empty.md", "md", 11, "/missing-empty.md", self.kb_id)
        duplicate = self.db.create_document("duplicate.md", "duplicate.md", "md", 12, "/same.md", self.kb_id)
        duplicate_copy = self.db.create_document("duplicate-copy.md", "duplicate-copy.md", "md", 12, "/same.md", self.kb_id)
        unassociated = self.db.create_document("unassociated.md", "unassociated.md", "md", 13, "/unassociated.md", self.kb_id)
        self.db.remove_document_from_knowledge_base(unassociated, self.kb_id)
        self.db.update_document_status(failed, "failed", "解析失败")
        self.db.update_document_status(empty, "completed")
        self.db.update_document_status(duplicate, "completed")
        self.db.update_document_status(duplicate_copy, "completed")
        self.db.update_document_chunks(duplicate, 1)
        self.db.update_document_chunks(duplicate_copy, 1)

        report = self.db.get_maintenance_report(self.kb_id)

        self.assertEqual([item["id"] for item in report["failed_documents"]], [failed])
        self.assertEqual([item["id"] for item in report["empty_documents"]], [empty])
        self.assertEqual([item["id"] for item in report["unassociated_documents"]], [])
        self.assertEqual(report["unassociated_count"], 0)
        self.assertEqual(report["duplicate_groups"][0]["document_ids"], [duplicate, duplicate_copy])
        missing_ids = {item["id"] for item in report["missing_source_documents"]}
        self.assertEqual(missing_ids, {failed, empty, duplicate, duplicate_copy})

    def test_report_scopes_issue_lists_to_knowledge_base(self):
        other_kb = self.db.create_knowledge_base("其他资料")
        current_failed = self.db.create_document("current.md", "current.md", "md", 10, "/current.md", self.kb_id)
        other_failed = self.db.create_document("other.md", "other.md", "md", 10, "/other.md", other_kb)
        self.db.update_document_status(current_failed, "failed")
        self.db.update_document_status(other_failed, "failed")

        report = self.db.get_maintenance_report(self.kb_id)

        self.assertEqual([item["id"] for item in report["failed_documents"]], [current_failed])
        self.assertNotIn(other_failed, [item["id"] for item in report["failed_documents"]])

    def test_report_excludes_soft_deleted_documents_from_normal_issues(self):
        deleted = self.db.create_document("deleted.md", "deleted.md", "md", 10, "/deleted.md", self.kb_id)
        self.db.update_document_status(deleted, "failed")
        self.db.soft_delete_document(deleted)

        report = self.db.get_maintenance_report(self.kb_id)

        self.assertNotIn(deleted, [item["id"] for item in report["failed_documents"]])
        self.assertEqual(report["trash_count"], 1)
        self.assertEqual([item["id"] for item in report["trash_documents"]], [deleted])

    def test_report_only_marks_missing_local_sources(self):
        existing_path = Path(self.temp_dir.name) / "exists.md"
        existing_path.write_text("exists", encoding="utf-8")
        existing = self.db.create_document("exists.md", "exists.md", "md", 10, str(existing_path), self.kb_id)
        missing = self.db.create_document("missing.md", "missing.md", "md", 10, str(Path(self.temp_dir.name) / "missing.md"), self.kb_id)
        remote = self.db.create_document("remote.md", "remote.md", "md", 10, "https://example.com/remote.md", self.kb_id)
        empty_path = self.db.create_document("empty-path.md", "empty-path.md", "md", 10, "", self.kb_id)

        report = self.db.get_maintenance_report(self.kb_id)

        self.assertEqual([item["id"] for item in report["missing_source_documents"]], [missing])
        self.assertNotIn(existing, [item["id"] for item in report["missing_source_documents"]])
        self.assertNotIn(remote, [item["id"] for item in report["missing_source_documents"]])
        self.assertNotIn(empty_path, [item["id"] for item in report["missing_source_documents"]])

    def test_report_reuses_joined_knowledge_base_names_without_n_plus_one_queries(self):
        for index in range(3):
            self.db.create_document(
                f"doc-{index}.md", f"doc-{index}.md", "md", 10,
                str(Path(self.temp_dir.name) / f"doc-{index}.md"), self.kb_id,
            )
        traces = []
        original_get_connection = self.db.get_connection

        def tracked_connection():
            connection = original_get_connection()
            connection.set_trace_callback(traces.append)
            return connection

        self.db.get_connection = tracked_connection
        self.db.get_maintenance_report(self.kb_id)

        association_queries = [
            sql for sql in traces
            if "SELECT 1 FROM document_knowledge_bases WHERE document_id" in sql
        ]
        self.assertEqual(association_queries, [])

    def test_knowledge_base_page_exposes_health_check(self):
        page = KnowledgeBasesPage()
        self.assertTrue(hasattr(page, "health_btn"))
        self.assertTrue(hasattr(page, "health_label"))
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
