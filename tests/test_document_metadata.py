import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.database import DatabaseManager
from core.knowledge_base_service import KnowledgeBaseService

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QMessageBox, QTableWidget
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

    def test_document_detail_dialog_loads_and_checks_current_knowledge_base_links(self):
        class AssociationDialogService:
            def list_knowledge_bases(self):
                return [
                    {"id": 1, "name": "默认知识库"},
                    {"id": 2, "name": "研发资料"},
                    {"id": 3, "name": "培训资料"},
                ]

            def list_document_knowledge_base_ids(self, doc_id):
                return [1, 3]

        dialog = DocumentDetailDialog(
            {"id": 9, "original_name": "guide.md", "file_type": "md", "status": "completed"},
            "正文",
            service=AssociationDialogService(),
        )

        self.assertTrue(dialog.knowledge_base_checks[1].isChecked())
        self.assertFalse(dialog.knowledge_base_checks[2].isChecked())
        self.assertTrue(dialog.knowledge_base_checks[3].isChecked())
        self.assertEqual(dialog.association_save_btn.text(), "保存知识库关联")
        dialog.deleteLater()

    def test_document_detail_dialog_saves_only_changed_knowledge_base_links(self):
        class AssociationDialogService:
            def __init__(self):
                self.calls = []

            def list_knowledge_bases(self):
                return [{"id": 1, "name": "研发资料"}, {"id": 2, "name": "培训资料"}]

            def list_document_knowledge_base_ids(self, doc_id):
                return [1]

            def add_document_to_knowledge_base(self, doc_id, kb_id):
                self.calls.append(("add", doc_id, kb_id))
                return True

            def remove_document_from_knowledge_base(self, doc_id, kb_id):
                self.calls.append(("remove", doc_id, kb_id))
                return True

        service = AssociationDialogService()
        doc = {"id": 9, "original_name": "guide.md", "file_type": "md", "status": "completed"}
        dialog = DocumentDetailDialog(doc, "正文", service=service)
        dialog.knowledge_base_checks[1].setChecked(False)
        dialog.knowledge_base_checks[2].setChecked(True)

        with patch.object(QMessageBox, "information"):
            dialog.save_knowledge_base_links()

        self.assertEqual(service.calls, [("add", 9, 2), ("remove", 9, 1)])
        self.assertEqual(doc["kb_names"], "培训资料")
        dialog.deleteLater()

    def test_document_detail_dialog_does_not_write_when_knowledge_base_links_are_unchanged(self):
        class AssociationDialogService:
            def __init__(self):
                self.calls = []

            def list_knowledge_bases(self):
                return [{"id": 1, "name": "研发资料"}]

            def list_document_knowledge_base_ids(self, doc_id):
                return [1]

            def add_document_to_knowledge_base(self, doc_id, kb_id):
                self.calls.append(("add", doc_id, kb_id))

            def remove_document_from_knowledge_base(self, doc_id, kb_id):
                self.calls.append(("remove", doc_id, kb_id))

        service = AssociationDialogService()
        dialog = DocumentDetailDialog(
            {"id": 9, "original_name": "guide.md", "file_type": "md", "status": "completed"},
            "正文",
            service=service,
        )

        with patch.object(QMessageBox, "information"):
            dialog.save_knowledge_base_links()

        self.assertEqual(service.calls, [])
        dialog.deleteLater()

    def test_document_detail_dialog_keeps_open_when_association_save_fails(self):
        class AssociationDialogService:
            def list_knowledge_bases(self):
                return [{"id": 1, "name": "研发资料"}]

            def list_document_knowledge_base_ids(self, doc_id):
                return [1]

            def remove_document_from_knowledge_base(self, doc_id, kb_id):
                raise RuntimeError("关联保存失败")

        dialog = DocumentDetailDialog(
            {"id": 9, "original_name": "guide.md", "file_type": "md", "status": "completed"},
            "正文",
            service=AssociationDialogService(),
        )
        dialog.knowledge_base_checks[1].setChecked(False)

        with patch.object(QMessageBox, "warning") as warning:
            dialog.save_knowledge_base_links()

        warning.assert_called_once()
        self.assertEqual(dialog.result(), 0)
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

    def test_documents_page_exposes_separate_association_remove_and_global_delete_actions(self):
        page = DocumentsPage()
        self.assertEqual(page.remove_btn.text(), "从知识库移除")
        self.assertEqual(page.hard_delete_btn.text(), "移入回收站")
        self.assertEqual(page.restore_btn.text(), "恢复文档")
        self.assertEqual(page.purge_btn.text(), "永久删除")
        self.assertEqual(page.view_filter.currentData(), "normal")
        page.deleteLater()

    def test_documents_page_loads_deleted_documents_in_trash_view(self):
        class TrashListService:
            def __init__(self):
                self.calls = []

            def list_deleted_documents(self, **filters):
                self.calls.append(filters)
                return []

        service = TrashListService()
        page = DocumentsPage()
        page.service = service
        page.view_filter.setCurrentIndex(page.view_filter.findData("trash"))
        page.load_documents()

        self.assertEqual(service.calls[-1], {})
        self.assertTrue(page.remove_btn.isHidden())
        self.assertFalse(page.restore_btn.isHidden())
        self.assertFalse(page.purge_btn.isHidden())
        page.deleteLater()

    def test_documents_page_moves_selected_document_to_trash(self):
        class TrashActionService:
            def __init__(self):
                self.calls = []

            def soft_delete_document(self, doc_id):
                self.calls.append(doc_id)
                return True

        service = TrashActionService()
        page = DocumentsPage()
        page.service = service
        page._selected_doc_ids = lambda: [9]
        page.load_documents = lambda: None

        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            page.soft_delete_selected()

        self.assertEqual(service.calls, [9])
        page.deleteLater()

    def test_documents_page_restores_selected_trash_document(self):
        class TrashActionService:
            def __init__(self):
                self.calls = []

            def restore_document(self, doc_id):
                self.calls.append(doc_id)
                return True

        service = TrashActionService()
        page = DocumentsPage()
        page.service = service
        page._selected_doc_ids = lambda: [9]
        page.load_documents = lambda: None

        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            page.restore_selected()

        self.assertEqual(service.calls, [9])
        page.deleteLater()

    def test_documents_page_permanently_deletes_selected_trash_document(self):
        class TrashActionService:
            def __init__(self):
                self.calls = []

            def delete_document(self, doc_id):
                self.calls.append(doc_id)
                return True

        service = TrashActionService()
        page = DocumentsPage()
        page.service = service
        page._selected_doc_ids = lambda: [9]
        page.load_documents = lambda: None

        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            page.purge_selected()

        self.assertEqual(service.calls, [9])
        page.deleteLater()

    def test_remove_from_specific_knowledge_base_only_removes_current_association(self):
        class AssociationService:
            def __init__(self):
                self.calls = []

            def remove_document_from_knowledge_base(self, doc_id, kb_id):
                self.calls.append((doc_id, kb_id))
                return True

        service = AssociationService()
        page = DocumentsPage()
        page.service = service
        page.kb_filter.addItem("所有知识库", None)
        page.kb_filter.addItem("研发资料", 7)
        page.kb_filter.setCurrentIndex(1)
        page._selected_doc_ids = lambda: [9]
        page.load_documents = lambda: None

        with patch.object(QMessageBox, "information"):
            page.remove_from_knowledge_base()

        self.assertEqual(service.calls, [(9, 7)])
        page.deleteLater()

    def test_remove_from_all_knowledge_bases_requires_a_target_choice(self):
        class AssociationService:
            def __init__(self):
                self.calls = []

            def remove_document_from_knowledge_base(self, doc_id, kb_id):
                self.calls.append((doc_id, kb_id))
                return True

        service = AssociationService()
        page = DocumentsPage()
        page.service = service
        page.kb_filter.addItem("所有知识库", None)
        page._selected_doc_ids = lambda: [9]
        page._choose_knowledge_base = lambda title: 8
        page.load_documents = lambda: None

        with patch.object(QMessageBox, "information"):
            page.remove_from_knowledge_base()

        self.assertEqual(service.calls, [(9, 8)])
        page.deleteLater()

    def test_delete_action_moves_document_to_trash_after_explicit_confirmation(self):
        class DeleteService:
            def __init__(self):
                self.calls = []

            def soft_delete_document(self, doc_id):
                self.calls.append(doc_id)
                return True

        service = DeleteService()
        page = DocumentsPage()
        page.service = service
        page._selected_doc_ids = lambda: [9]
        page.load_documents = lambda: None

        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            page.delete_selected()

        self.assertEqual(service.calls, [9])
        page.deleteLater()

    def test_documents_page_exposes_batch_action_toolbar_and_selection_count(self):
        page = DocumentsPage()

        self.assertTrue(hasattr(page, "selected_count_label"))
        self.assertTrue(hasattr(page, "batch_action_combo"))
        self.assertTrue(hasattr(page, "batch_action_btn"))
        self.assertEqual(page.selected_count_label.text(), "已选 0 项")
        self.assertEqual(page.table.selectionMode(), QTableWidget.ExtendedSelection)
        page.deleteLater()

    def test_batch_favorite_action_delegates_and_refreshes(self):
        class BatchService:
            def __init__(self):
                self.calls = []

            def batch_set_document_favorite(self, doc_ids, favorite):
                self.calls.append((doc_ids, favorite))
                return {"requested": 2, "succeeded": 2, "skipped": 0, "failed": 0, "errors": []}

        page = DocumentsPage()
        page.service = BatchService()
        page._selected_doc_ids = lambda: [9, 10]
        page.load_documents = lambda: setattr(page, "refreshed", True)

        with patch.object(QMessageBox, "information"):
            page.batch_set_favorite(True)

        self.assertEqual(page.service.calls, [([9, 10], True)])
        self.assertTrue(page.refreshed)
        page.deleteLater()

    def test_batch_add_to_knowledge_base_uses_selected_target(self):
        class BatchService:
            def __init__(self):
                self.calls = []

            def batch_add_documents_to_knowledge_base(self, doc_ids, kb_id):
                self.calls.append((doc_ids, kb_id))
                return {"requested": 2, "succeeded": 2, "skipped": 0, "failed": 0, "errors": []}

        page = DocumentsPage()
        page.service = BatchService()
        page._selected_doc_ids = lambda: [9, 10]
        page._choose_knowledge_base = lambda title: 7
        page.load_documents = lambda: setattr(page, "refreshed", True)

        with patch.object(QMessageBox, "information"):
            page.batch_add_to_knowledge_base()

        self.assertEqual(page.service.calls, [([9, 10], 7)])
        self.assertTrue(page.refreshed)
        page.deleteLater()

    def test_batch_trash_action_requires_confirmation_and_uses_batch_service(self):
        class BatchService:
            def __init__(self):
                self.calls = []

            def batch_soft_delete_documents(self, doc_ids):
                self.calls.append(doc_ids)
                return {"requested": 2, "succeeded": 2, "skipped": 0, "failed": 0, "errors": []}

        page = DocumentsPage()
        page.service = BatchService()
        page._selected_doc_ids = lambda: [9, 10]
        page.load_documents = lambda: setattr(page, "refreshed", True)

        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            with patch.object(QMessageBox, "information"):
                page.batch_soft_delete_selected()

        self.assertEqual(page.service.calls, [[9, 10]])
        self.assertTrue(page.refreshed)
        page.deleteLater()

    def test_batch_action_with_no_selection_shows_prompt(self):
        page = DocumentsPage()
        page._selected_doc_ids = lambda: []

        with patch.object(QMessageBox, "information") as information:
            page.batch_set_favorite(True)

        self.assertTrue(information.called)
        page.deleteLater()

    def test_documents_page_applies_external_health_issue_filter(self):
        class FilterService:
            def list_documents(self, **filters):
                return [
                    {"id": 1, "original_name": "one.md", "kb_names": "默认", "file_type": "md", "file_size": 1, "total_chunks": 1, "status": "failed", "tags": "", "is_favorite": False, "created_at": ""},
                    {"id": 2, "original_name": "two.md", "kb_names": "默认", "file_type": "md", "file_size": 1, "total_chunks": 1, "status": "failed", "tags": "", "is_favorite": False, "created_at": ""},
                ]

        page = DocumentsPage()
        page.service = FilterService()

        page.apply_external_filter({"document_ids": [2], "view": "normal"})

        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.table.item(0, 0).text(), "2")
        page.deleteLater()

    def test_documents_page_keeps_external_filter_when_switching_to_trash_view(self):
        class TrashFilterService:
            def list_deleted_documents(self, **filters):
                return [
                    {"id": 1, "original_name": "one.md", "kb_names": "默认", "file_type": "md", "file_size": 1, "total_chunks": 1, "status": "failed", "tags": "", "is_favorite": False, "created_at": ""},
                    {"id": 2, "original_name": "two.md", "kb_names": "默认", "file_type": "md", "file_size": 1, "total_chunks": 1, "status": "failed", "tags": "", "is_favorite": False, "created_at": ""},
                ]

        page = DocumentsPage()
        page.service = TrashFilterService()

        page.apply_external_filter({"document_ids": [2], "view": "trash"})

        self.assertEqual(page.table.rowCount(), 1)
        self.assertEqual(page.table.item(0, 0).text(), "2")
        page.deleteLater()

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
