import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager
from core.knowledge_base_service import KnowledgeBaseService

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from gui.pages.documents_page import DocumentDetailDialog, DocumentsPage


class DocumentMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "metadata.db"))
        self.service = KnowledgeBaseService(self.db)
        self.doc_id = self.db.create_document(
            "guide.md", "guide.md", "md", 100, "/tmp/guide.md"
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_old_document_returns_empty_metadata(self):
        metadata = self.db.get_document_annotations(self.doc_id)
        self.assertEqual(metadata, {"tags": [], "is_favorite": False, "note": ""})
        doc = self.db.get_document(self.doc_id)
        self.assertEqual(doc["tags"], "")
        self.assertFalse(doc["is_favorite"])
        self.assertEqual(doc["note"], "")

    def test_tags_are_trimmed_deduplicated_and_sorted(self):
        tags = self.service.set_document_tags(
            self.doc_id, ["  重点 ", "python", "重点", "", "  python"]
        )

        self.assertEqual(tags, ["python", "重点"])
        self.assertEqual(self.db.get_document_annotations(self.doc_id)["tags"], ["python", "重点"])
        self.assertEqual(self.db.get_document(self.doc_id)["tags"], "python, 重点")

    def test_favorite_and_note_are_persisted(self):
        self.assertTrue(self.service.set_document_favorite(self.doc_id, True))
        self.assertEqual(self.service.set_document_note(self.doc_id, "用于新人培训"), "用于新人培训")

        metadata = self.db.get_document_annotations(self.doc_id)
        self.assertTrue(metadata["is_favorite"])
        self.assertEqual(metadata["note"], "用于新人培训")
        doc = self.db.get_document(self.doc_id)
        self.assertTrue(doc["is_favorite"])
        self.assertEqual(doc["note"], "用于新人培训")

    def test_document_detail_dialog_exposes_metadata_controls(self):
        dialog = DocumentDetailDialog(
            {"original_name": "guide.md", "file_type": "md", "status": "completed", "tags": "python, 重点", "is_favorite": True, "note": "说明"},
            "正文",
        )
        self.assertEqual(dialog.tag_input.text(), "python, 重点")
        self.assertTrue(dialog.favorite_check.isChecked())
        self.assertEqual(dialog.note_edit.toPlainText(), "说明")
        self.assertTrue(dialog.save_btn.isEnabled())
        dialog.deleteLater()

    def test_document_detail_dialog_can_show_duplicate_warning(self):
        dialog = DocumentDetailDialog(
            {"original_name": "guide.md", "file_type": "md", "status": "failed"},
            "正文",
            duplicate_docs=[{"id": 9, "original_name": "guide-copy.md"}],
        )
        self.assertIn("重复", dialog.duplicate_label.text())
        dialog.deleteLater()

    def test_documents_page_has_favorite_filter_and_metadata_columns(self):
        page = DocumentsPage()
        self.assertTrue(hasattr(page, "favorite_only"))
        self.assertTrue(hasattr(page, "tag_filter"))
        self.assertTrue(hasattr(page, "status_filter"))
        self.assertTrue(hasattr(page, "reparse_btn"))
        self.assertIn("标签", [page.table.horizontalHeaderItem(i).text() for i in range(page.table.columnCount())])
        self.assertIn("收藏", [page.table.horizontalHeaderItem(i).text() for i in range(page.table.columnCount())])
        page.deleteLater()

    def test_documents_page_status_filter_can_find_empty_chunks(self):
        page = DocumentsPage()
        page.status_filter.setCurrentIndex(page.status_filter.findData("empty"))
        docs = [
            {"id": 1, "original_name": "empty.md", "total_chunks": 0, "status": "completed", "tags": "", "is_favorite": False},
            {"id": 2, "original_name": "ready.md", "total_chunks": 2, "status": "completed", "tags": "", "is_favorite": False},
        ]
        self.assertEqual([doc["id"] for doc in page._apply_filters(docs)], [1])
        page.deleteLater()

    def test_documents_page_only_allows_reparse_for_abnormal_documents(self):
        self.assertTrue(DocumentsPage._is_reparseable({"status": "failed", "total_chunks": 0}))
        self.assertTrue(DocumentsPage._is_reparseable({"status": "completed", "total_chunks": 0}))
        self.assertFalse(DocumentsPage._is_reparseable({"status": "completed", "total_chunks": 2}))

    def test_documents_page_filters_by_tag(self):
        class DocumentListService:
            def list_documents(self):
                return [
                    {"id": 1, "original_name": "a.md", "kb_names": "默认", "file_type": "md", "file_size": 1, "total_chunks": 1, "status": "completed", "tags": "python, 重点", "is_favorite": False, "created_at": ""},
                    {"id": 2, "original_name": "b.md", "kb_names": "默认", "file_type": "md", "file_size": 1, "total_chunks": 1, "status": "completed", "tags": "会议", "is_favorite": False, "created_at": ""},
                ]

            def list_documents_by_knowledge_base(self, kb_id):
                return self.list_documents()

        page = DocumentsPage()
        page.service = DocumentListService()
        page.tag_filter.setText("python")
        page.filter_documents()
        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.table.item(0, 1).text(), "a.md")
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
