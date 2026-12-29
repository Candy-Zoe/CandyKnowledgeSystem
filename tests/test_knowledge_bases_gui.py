import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from gui.pages.knowledge_bases_page import KnowledgeBaseEditDialog, KnowledgeBasesPage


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


if __name__ == "__main__":
    unittest.main()
