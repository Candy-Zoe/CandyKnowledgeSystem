import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel
from PySide6.QtWidgets import QApplication

from gui.pages.cards_page import CardsPage


class CardPageServiceStub:
    def __init__(self):
        self.cards = [
            {"id": 1, "title": "事务一致性", "conclusion": "保持一致", "folder_name": "数据库", "is_favorite": True, "source_count": 1, "relation_count": 0, "updated_at": "2026-12-29"},
            {"id": 2, "title": "隔离级别", "conclusion": "并发控制", "folder_name": "数据库", "is_favorite": False, "source_count": 0, "relation_count": 1, "updated_at": "2026-12-28"},
        ]
        self.folders = [{"id": 9, "name": "数据库", "card_count": 2}]
        self.update_calls = []
        self.relation_calls = []

    def list_folders(self):
        return self.folders

    def list_cards(self, **kwargs):
        return self.cards

    def get_card(self, card_id):
        item = next(card for card in self.cards if card["id"] == card_id)
        return {
            **item,
            "highlight": "重点片段",
            "conclusion": item["conclusion"],
            "notes": "备注",
            "folder_id": 9,
            "sources": [],
            "related_cards": [],
        }

    def update_card(self, card_id, **fields):
        self.update_calls.append((card_id, fields))
        return self.get_card(card_id)

    def delete_card(self, card_id):
        return True

    def create_folder(self, name):
        return 10

    def add_relation(self, first, second):
        self.relation_calls.append((first, second))
        return True

    def remove_relation(self, first, second):
        return True

    def export_card_markdown(self, card_id):
        return f"# card-{card_id}\n"

    def export_folder_markdown(self, folder_id):
        return f"# folder-{folder_id}\n"


class KnowledgeCardsGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_page_exposes_card_filters_and_management_controls(self):
        page = CardsPage()
        self.assertTrue(hasattr(page, "keyword_input"))
        self.assertTrue(hasattr(page, "folder_combo"))
        self.assertTrue(hasattr(page, "favorite_only"))
        self.assertTrue(hasattr(page, "export_card_btn"))
        self.assertIn("重点片段", [page.table.horizontalHeaderItem(i).text() for i in range(page.table.columnCount())])
        page.deleteLater()

    def test_refresh_cards_passes_filters_to_service_and_populates_rows(self):
        page = CardsPage()
        service = CardPageServiceStub()
        page.service = service
        page.folder_combo.addItem("数据库", 9)
        page.folder_combo.setCurrentIndex(1)
        page.keyword_input.setText("事务")
        page.favorite_only.setChecked(True)

        page.refresh_cards()

        self.assertEqual(page.table.rowCount(), 2)
        self.assertEqual(page.table.item(0, 1).text(), "事务一致性")
        page.deleteLater()

    def test_edit_selected_card_sends_all_editable_fields(self):
        page = CardsPage()
        service = CardPageServiceStub()
        page.service = service
        page.refresh_cards()
        page.table.selectRow(0)

        with patch("gui.pages.cards_page.CardDetailDialog.exec", return_value=True):
            with patch("gui.pages.cards_page.CardDetailDialog.values", return_value={
                "title": "新标题", "highlight": "新重点", "conclusion": "新结论", "notes": "新备注", "folder_id": 9, "is_favorite": False,
            }):
                page.edit_selected_card()

        self.assertEqual(service.update_calls[0], (1, {
            "title": "新标题", "highlight": "新重点", "conclusion": "新结论", "notes": "新备注", "folder_id": 9, "is_favorite": False,
        }))
        page.deleteLater()

    def test_selecting_two_cards_creates_relation(self):
        page = CardsPage()
        service = CardPageServiceStub()
        page.service = service
        page.refresh_cards()
        page.table.selectRow(0)
        page.table.selectionModel().select(
            page.table.model().index(1, 0),
            QItemSelectionModel.Select | QItemSelectionModel.Rows,
        )

        page.relate_selected_cards()

        self.assertEqual(service.relation_calls, [(1, 2)])
        page.deleteLater()

    def test_export_card_writes_utf8_markdown(self):
        page = CardsPage()
        page.service = CardPageServiceStub()
        page.refresh_cards()
        page.table.selectRow(0)
        target = Path(tempfile.gettempdir()) / "knowledge-card-test.md"
        try:
            with patch("gui.pages.cards_page.QFileDialog.getSaveFileName", return_value=(str(target), "Markdown (*.md)")):
                page.export_selected_card()
            self.assertEqual(target.read_text(encoding="utf-8"), "# card-1\n")
        finally:
            if target.exists():
                target.unlink()
            page.deleteLater()


if __name__ == "__main__":
    unittest.main()
