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
        self.assertTrue(hasattr(page, "file_type_filter"))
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
            def __init__(self):
                self.calls = []

            def list_documents(self, **filters):
                self.calls.append(filters)
                docs = [
                    {"id": 1, "original_name": "a.md", "kb_names": "默认", "file_type": "md", "file_size": 1, "total_chunks": 1, "status": "completed", "tags": "python, 重点", "is_favorite": False, "created_at": ""},
                    {"id": 2, "original_name": "b.md", "kb_names": "默认", "file_type": "md", "file_size": 1, "total_chunks": 1, "status": "completed", "tags": "会议", "is_favorite": False, "created_at": ""},
                ]
                if filters.get("tag"):
                    docs = [doc for doc in docs if filters["tag"] in doc["tags"].split(", ")]
                return docs

            def list_documents_by_knowledge_base(self, kb_id, **filters):
                self.calls.append(filters)
                return self.list_documents()

            def list_file_types(self, kb_id=None):
                return ["md", "pdf"]

        page = DocumentsPage()
        page.service = DocumentListService()
        page.tag_filter.setText("python")
        page.filter_documents()
        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.table.item(0, 1).text(), "a.md")
        self.assertEqual(page.service.calls[-1], {"tag": "python"})
        page.deleteLater()

    def test_documents_page_passes_all_filters_to_service(self):
        class FilterRecordingService:
            def __init__(self):
                self.calls = []

            def list_documents(self, **filters):
                self.calls.append(("all", filters))
                return []

            def list_documents_by_knowledge_base(self, kb_id, **filters):
                self.calls.append((kb_id, filters))
                return []

        page = DocumentsPage()
        page.service = FilterRecordingService()
        page.search_input.setText("guide")
        page.tag_filter.setText("重点")
        page.status_filter.setCurrentIndex(page.status_filter.findData("failed"))
        page.favorite_only.setChecked(True)
        page.file_type_filter.addItem("PDF", "pdf")
        page.file_type_filter.setCurrentIndex(page.file_type_filter.findData("pdf"))
        page.filter_documents()

        self.assertEqual(
            page.service.calls[-1],
            (
                "all",
                {
                    "keyword": "guide",
                    "tag": "重点",
                    "status": "failed",
                    "file_type": "pdf",
                    "favorite_only": True,
                },
            ),
        )
        page.deleteLater()

    def test_list_documents_filters_keyword_tag_status_type_and_favorite(self):
        filtered_id = self.db.create_document(
            "python-guide.pdf",
            "python-guide.pdf",
            "pdf",
            100,
            "/tmp/python-guide.pdf",
        )
        self.db.update_document_status(filtered_id, "completed")
        self.db.set_document_tags(filtered_id, ["重点"])
        self.db.set_document_favorite(filtered_id, True)
        other_id = self.db.create_document(
            "python-notes.md",
            "python-notes.md",
            "md",
            100,
            "/tmp/python-notes.md",
        )
        self.db.update_document_status(other_id, "failed")
        self.db.set_document_tags(other_id, ["普通"])

        docs = self.db.list_documents(
            keyword="guide",
            tag="重点",
            status="completed",
            file_type=".pdf",
            favorite_only=True,
        )

        self.assertEqual([doc["id"] for doc in docs], [filtered_id])

    def test_list_documents_supports_empty_status_and_pagination(self):
        empty_id = self.db.create_document(
            "empty.md", "empty.md", "md", 0, "/tmp/empty.md"
        )
        self.db.update_document_status(empty_id, "completed")
        full_id = self.db.create_document(
            "full.md", "full.md", "md", 0, "/tmp/full.md"
        )
        self.db.update_document_status(full_id, "completed")
        self.db.update_document_chunks(full_id, 2)

        docs = self.db.list_documents(status="empty", limit=1, offset=0)

        self.assertEqual([doc["id"] for doc in docs], [empty_id])
        self.assertEqual(len(self.db.list_documents(status="empty", offset=1)), 0)

    def test_list_documents_by_knowledge_base_accepts_filters(self):
        kb_id = self.db.create_knowledge_base("研发资料")
        doc_id = self.db.create_document(
            "research.pdf", "research.pdf", "pdf", 10, "/tmp/research.pdf", kb_id=kb_id
        )
        self.db.set_document_tags(doc_id, ["研究"])

        docs = self.db.list_documents_by_knowledge_base(
            kb_id,
            tag="研究",
            file_type="pdf",
        )

        self.assertEqual([doc["id"] for doc in docs], [doc_id])


if __name__ == "__main__":
    unittest.main()
