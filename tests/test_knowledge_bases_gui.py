import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget

from gui.pages.knowledge_bases_page import HealthIssueDialog, KnowledgeBaseEditDialog, KnowledgeBasesPage
from gui.main_window import MainWindow


class KnowledgeBasePageServiceStub:
    def __init__(self):
        self.update_calls = []
        self.kbs = [{
            "id": 1,
            "name": "默认知识库",
            "description": "默认说明",
            "document_count": 2,
            "chunk_count": 4,
            "total_size": 100,
            "completed_count": 2,
            "failed_count": 0,
            "created_at": "2026-12-29",
        }]

    def list_knowledge_bases(self):
        return self.kbs

    def update_knowledge_base(self, kb_id, name, description=""):
        self.update_calls.append((kb_id, name, description))
        return {"id": kb_id, "name": name, "description": description}

    def list_documents_by_knowledge_base(self, kb_id):
        return []

    def get_maintenance_report(self, kb_id=None):
        return {"document_count": 0, "completed_count": 0, "failed_count": 0, "empty_count": 0, "duplicate_group_count": 0, "chunk_count": 0}


class KnowledgeBasesGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_page_exposes_edit_button_and_dialog_fields(self):
        page = KnowledgeBasesPage()
        self.assertTrue(hasattr(page, "edit_btn"))
        dialog = KnowledgeBaseEditDialog({"name": "研发资料", "description": "说明"})
        self.assertEqual(dialog.name_edit.text(), "研发资料")
        self.assertEqual(dialog.description_edit.toPlainText(), "说明")
        dialog.deleteLater()
        page.deleteLater()

    def test_confirm_edit_updates_selected_knowledge_base_and_refreshes(self):
        page = KnowledgeBasesPage()
        service = KnowledgeBasePageServiceStub()
        page.service = service
        page.load_data()
        page.table.selectRow(0)

        with patch("gui.pages.knowledge_bases_page.KnowledgeBaseEditDialog.exec", return_value=True):
            with patch("gui.pages.knowledge_bases_page.KnowledgeBaseEditDialog.values", return_value={
                "name": "新默认库", "description": "更新后的说明",
            }):
                with patch.object(page, "load_data", wraps=page.load_data) as load_data:
                    page.edit_selected()

        self.assertEqual(service.update_calls, [(1, "新默认库", "更新后的说明")])
        self.assertTrue(load_data.called)
        page.deleteLater()

    def test_cancel_edit_does_not_update_knowledge_base(self):
        page = KnowledgeBasesPage()
        service = KnowledgeBasePageServiceStub()
        page.service = service
        page.load_data()
        page.table.selectRow(0)

        with patch("gui.pages.knowledge_bases_page.KnowledgeBaseEditDialog.exec", return_value=False):
            page.edit_selected()

        self.assertEqual(service.update_calls, [])
        page.deleteLater()

    def test_health_report_exposes_actionable_issue_choices(self):
        page = KnowledgeBasesPage()
        service = KnowledgeBasePageServiceStub()
        service.get_maintenance_report = lambda kb_id=None: {
            "document_count": 4,
            "completed_count": 2,
            "failed_count": 1,
            "empty_count": 1,
            "duplicate_group_count": 1,
            "chunk_count": 2,
            "unassociated_count": 1,
            "trash_count": 1,
            "failed_documents": [{"id": 1, "original_name": "failed.md", "status": "failed", "file_path": "/failed.md", "kb_names": "研发资料"}],
            "empty_documents": [{"id": 2, "original_name": "empty.md", "status": "completed", "file_path": "/empty.md", "kb_names": "研发资料"}],
            "unassociated_documents": [{"id": 3, "original_name": "unassociated.md", "status": "completed", "file_path": "/unassociated.md", "kb_names": ""}],
            "duplicate_groups": [{"file_path": "/same.md", "file_size": 10, "document_ids": [1, 4], "documents": [
                {"id": 1, "original_name": "failed.md", "status": "failed", "file_path": "/same.md", "kb_names": "研发资料"},
                {"id": 4, "original_name": "copy.md", "status": "completed", "file_path": "/same.md", "kb_names": "研发资料"},
            ]}],
            "missing_source_documents": [],
            "trash_documents": [{"id": 5, "original_name": "trash.md", "status": "failed", "file_path": "/trash.md", "kb_names": "研发资料"}],
        }
        page.service = service

        with patch("gui.pages.knowledge_bases_page.QMessageBox.information"):
            page.show_health_report()

        self.assertGreaterEqual(page.health_issue_combo.count(), 6)
        self.assertEqual(page.health_issue_combo.itemData(0), "failed_documents")
        self.assertIn("失败文档", page.health_issue_combo.itemText(0))
        self.assertTrue(any("未关联文档" in page.health_issue_combo.itemText(i) for i in range(page.health_issue_combo.count())))
        page.deleteLater()

    def test_health_issue_dialog_lists_problem_documents(self):
        dialog = HealthIssueDialog("失败文档", [{
            "id": 9,
            "original_name": "failed.md",
            "status": "failed",
            "file_path": "/failed.md",
            "kb_names": "研发资料",
        }])

        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(dialog.table.item(0, 0).text(), "9")
        self.assertEqual(dialog.table.item(0, 1).text(), "failed.md")
        dialog.deleteLater()

    def test_health_issue_uses_parent_navigation_when_available(self):
        class Host(QWidget):
            def __init__(self):
                super().__init__()
                self.calls = []

            def navigate_to(self, page_id, document_filter=None):
                self.calls.append((page_id, document_filter))

        host = Host()
        page = KnowledgeBasesPage(host)
        page.health_issue_data = {
            "failed_documents": [{"id": 9, "original_name": "failed.md"}],
        }
        page.health_issue_combo.addItem("失败文档 (1)", "failed_documents")

        page.open_health_issue()

        self.assertEqual(host.calls, [("documents", {"document_ids": [9], "view": "normal"})])
        page.deleteLater()
        host.deleteLater()

    def test_main_window_passes_external_document_filter_to_documents_page(self):
        window = MainWindow()
        page = QWidget()
        page.calls = []
        page.apply_external_filter = lambda filters: page.calls.append(filters)
        window.create_page = lambda page_id: page

        window.navigate_to("documents", document_filter={"document_ids": [9]})

        self.assertEqual(page.calls, [{"document_ids": [9]}])
        window.deleteLater()


if __name__ == "__main__":
    unittest.main()
