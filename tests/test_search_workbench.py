import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core.database import DatabaseManager

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QItemSelectionModel
from PySide6.QtWidgets import QApplication

from gui.pages.search_page import DocumentSearchResultDialog, SearchPage, SearchResultDialog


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
        self.favorite_calls = []
        self.card_calls = []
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

    def set_document_favorite(self, doc_id, favorite):
        self.favorite_calls.append((doc_id, favorite))
        return favorite

    def create_card_from_search_result(self, result, **fields):
        self.card_calls.append((result, fields))
        return 99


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
        page.service = WorkbenchSearchService()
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

    def test_search_still_shows_results_when_history_recording_fails(self):
        page = SearchPage()
        service = WorkbenchSearchService()
        service.record_search_history = lambda *args, **kwargs: (_ for _ in ()).throw(
            RuntimeError("history unavailable")
        )
        page.service = service
        page.keyword_input.setText("alpha")

        page.search()

        self.assertEqual(len(page.results), 2)
        self.assertIn("已加载", page.status_label.text())
        page.deleteLater()

    def test_search_page_restores_saved_search(self):
        page = SearchPage()
        page.service = WorkbenchSearchService()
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

        with patch.object(page, "search") as search:
            page.restore_saved_search(0)

        search.assert_called_once_with()

        self.assertEqual(page.keyword_input.text(), "数据库")
        self.assertEqual(page.mode_combo.currentData(), "any")
        self.assertEqual(page.kb_combo.currentData(), 7)
        self.assertEqual(page.file_type_combo.currentData(), "pdf")
        self.assertEqual(page.tag_input.text(), "重点")
        self.assertTrue(page.favorite_only.isChecked())
        self.assertEqual(page.sort_combo.currentData(), "filename")
        page.deleteLater()

    def test_search_page_restores_history_and_executes_search(self):
        page = SearchPage()
        page.service = WorkbenchSearchService()
        page.kb_combo.addItem("研发资料", 7)
        page.search_history = [{
            "id": 5,
            "criteria": {"keywords": "事务", "kb_id": 7, "file_type": "pdf"},
        }]

        with patch.object(page, "search") as search:
            page.restore_history_search(0)

        self.assertEqual(page.keyword_input.text(), "事务")
        self.assertEqual(page.kb_combo.currentData(), 7)
        self.assertEqual(page.file_type_combo.currentData(), "pdf")
        search.assert_called_once_with()
        page.deleteLater()

    def test_restore_search_refreshes_file_types_for_selected_knowledge_base(self):
        class FilteredService(WorkbenchSearchService):
            def list_file_types(self, kb_id=None):
                return ["pdf"] if kb_id == 7 else ["md"]

        page = SearchPage()
        page.service = FilteredService()
        page.kb_combo.addItem("旧资料", 8)
        page.kb_combo.addItem("研发资料", 7)
        page.file_type_combo.addItem("MD", "md")
        page.saved_searches = [{
            "id": 4,
            "name": "PDF 搜索",
            "criteria": {"keywords": "数据库", "kb_id": 7, "file_type": "pdf"},
        }]

        with patch.object(page, "search"):
            page.restore_saved_search(0)

        self.assertEqual(page.kb_combo.currentData(), 7)
        self.assertEqual(page.file_type_combo.currentData(), "pdf")
        page.deleteLater()

    def test_save_current_search_rejects_empty_keywords(self):
        page = SearchPage()
        page.service = WorkbenchSearchService()
        with patch(
            "gui.pages.search_page.QInputDialog.getText",
            return_value=("空条件", True),
        ):
            with patch("gui.pages.search_page.QMessageBox.information") as info:
                page.save_current_search()

        info.assert_called_once()
        page.deleteLater()

    def test_citation_text_contains_file_page_and_content(self):
        result = {
            "original_name": "guide.pdf",
            "file_path": "C:/docs/guide.pdf",
            "page_number": 3,
            "snippet": "事务会保证一组操作的一致性。",
        }

        citation = SearchResultDialog._citation_text(result)

        self.assertIn("guide.pdf", citation)
        self.assertIn("第 3 页", citation)
        self.assertIn("C:/docs/guide.pdf", citation)
        self.assertIn("事务会保证一组操作的一致性", citation)

    def test_citation_text_uses_chunk_when_page_is_missing(self):
        result = {
            "original_name": "notes.md",
            "file_path": "C:/docs/notes.md",
            "chunk_index": 2,
            "content": "这是第三个知识分块。",
        }

        citation = SearchResultDialog._citation_text(result)

        self.assertIn("notes.md", citation)
        self.assertIn("分块 3", citation)
        self.assertIn("这是第三个知识分块", citation)

    def test_citation_text_falls_back_to_filename_hit_description(self):
        citation = SearchResultDialog._citation_text({
            "original_name": "manual.md",
            "file_path": "C:/docs/manual.md",
        })

        self.assertIn("文件名命中：manual.md", citation)

    def test_copy_citation_shows_warning_when_clipboard_fails(self):
        result = {"original_name": "guide.pdf", "file_path": "C:/docs/guide.pdf"}
        dialog = SearchResultDialog(result)
        with patch("gui.pages.search_page.QApplication.clipboard") as clipboard:
            clipboard.return_value.setText.side_effect = RuntimeError("clipboard unavailable")
            with patch("gui.pages.search_page.QMessageBox.warning") as warning:
                dialog.copy_citation()

        warning.assert_called_once()
        dialog.deleteLater()

    def test_document_dialog_copy_citation_shows_warning_when_clipboard_fails(self):
        result = {"original_name": "guide.pdf", "file_path": "C:/docs/guide.pdf", "chunks": []}
        document_dialog = DocumentSearchResultDialog(result, WorkbenchSearchService())
        with patch("gui.pages.search_page.QApplication.clipboard") as clipboard:
            clipboard.return_value.setText.side_effect = RuntimeError("clipboard unavailable")
            with patch("gui.pages.search_page.QMessageBox.warning") as warning:
                document_dialog.copy_citation()

        warning.assert_called_once()
        document_dialog.deleteLater()

    def test_search_page_supports_extended_multi_row_selection(self):
        page = SearchPage()
        page.results = [
            {"document_id": 1, "original_name": "a.md", "file_type": "md"},
            {"document_id": 2, "original_name": "b.md", "file_type": "md"},
            {"document_id": 3, "original_name": "c.md", "file_type": "md"},
        ]
        page.populate_table()
        page.table.selectRow(0)
        page.table.selectionModel().select(
            page.table.model().index(1, 0),
            QItemSelectionModel.Select | QItemSelectionModel.Rows,
        )

        selected = page._selected_results()

        self.assertEqual([item["document_id"] for item in selected], [1, 2])
        page.deleteLater()

    def test_selected_favorite_skips_filename_only_items(self):
        page = SearchPage()
        service = WorkbenchSearchService()
        page.service = service
        page.results = [
            {"original_name": "filename-only.md", "file_type": "md"},
            {"document_id": 8, "original_name": "real.md", "file_type": "md"},
        ]
        page.populate_table()
        page.table.selectRow(0)
        page.table.selectionModel().select(
            page.table.model().index(1, 0),
            QItemSelectionModel.Select | QItemSelectionModel.Rows,
        )

        page.set_selected_favorite(True)

        self.assertEqual(service.favorite_calls, [(8, True)])
        page.deleteLater()

    def test_export_selected_results_passes_only_selected_rows(self):
        page = SearchPage()
        page.results = [
            {"document_id": 1, "original_name": "a.md", "file_type": "md"},
            {"document_id": 2, "original_name": "b.md", "file_type": "md"},
        ]
        page.populate_table()
        page.table.selectRow(1)
        with patch(
            "gui.pages.search_page.QFileDialog.getSaveFileName",
            return_value=("selected.md", "Markdown (*.md)"),
        ):
            with patch("gui.pages.search_page.ResultExportService.export", return_value=1) as export:
                with patch("gui.pages.search_page.QMessageBox.information"):
                    page.export_selected_results()

        self.assertEqual(export.call_args.args[0], [page.results[1]])
        page.deleteLater()

    def test_selected_search_result_can_be_saved_as_card_with_source(self):
        page = SearchPage()
        service = WorkbenchSearchService()
        page.service = service
        page.results = [{
            "document_id": 8,
            "id": 12,
            "original_name": "guide.pdf",
            "file_path": "C:/docs/guide.pdf",
            "page_number": 3,
            "snippet": "事务保证一致性。",
        }]
        page.populate_table()
        page.table.selectRow(0)

        with patch("gui.pages.search_page.SearchCardDialog.exec", return_value=True):
            with patch("gui.pages.search_page.SearchCardDialog.values", return_value={
                "title": "事务卡片", "conclusion": "保持一致", "notes": "培训材料",
            }):
                page.save_selected_as_card()

        self.assertEqual(len(service.card_calls), 1)
        self.assertEqual(service.card_calls[0][0]["original_name"], "guide.pdf")
        self.assertEqual(service.card_calls[0][1], {
            "title": "事务卡片", "conclusion": "保持一致", "notes": "培训材料",
        })
        page.deleteLater()

    def test_filename_only_search_result_can_be_saved_as_card(self):
        page = SearchPage()
        service = WorkbenchSearchService()
        page.service = service
        page.results = [{"original_name": "manual.md", "file_path": "C:/docs/manual.md"}]
        page.populate_table()
        page.table.selectRow(0)

        with patch("gui.pages.search_page.SearchCardDialog.exec", return_value=True):
            with patch("gui.pages.search_page.SearchCardDialog.values", return_value={
                "title": "手册", "conclusion": "", "notes": "",
            }):
                page.save_selected_as_card()

        self.assertEqual(len(service.card_calls), 1)
        page.deleteLater()

    def test_save_card_button_is_disabled_without_selection(self):
        page = SearchPage()
        page.results = [{"original_name": "manual.md"}]
        page.populate_table()

        self.assertFalse(page.save_card_btn.isEnabled())
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
