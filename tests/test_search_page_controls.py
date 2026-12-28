import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from gui.pages.search_page import DocumentSearchResultDialog, SearchPage


class PagingSearchService:
    def __init__(self):
        self.items = [
            {"id": 1, "document_id": 1, "original_name": "a.md", "file_type": "md", "content": "alpha"},
            {"id": 2, "document_id": 2, "original_name": "b.md", "file_type": "md", "content": "beta"},
        ]
        self.calls = []
        self.meta_calls = []

    def search_documents(self, keywords, **kwargs):
        self.calls.append((keywords, kwargs))
        offset = kwargs.get("offset", 0)
        limit = kwargs.get("limit", 500)
        return self.items[offset:offset + limit]

    def search_documents_with_meta(self, keywords, **kwargs):
        self.meta_calls.append((keywords, kwargs))
        offset = kwargs.get("offset", 0)
        limit = kwargs.get("limit", 500)
        results = self.items[offset:offset + limit]
        return {
            "results": results,
            "total": len(self.items),
            "has_more": offset + len(results) < len(self.items),
            "scanned_documents": len(self.items),
            "duration_ms": 12.5,
            "truncated": False,
        }

    def get_chunk_context(self, chunk_id, radius=1):
        for item in self.items:
            for chunk in item.get("chunks", []):
                if chunk.get("id") == chunk_id:
                    return {**chunk, "context": [chunk]}
        return {}


class SearchPageControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_search_page_exposes_paging_sorting_and_status_controls(self):
        page = SearchPage()

        self.assertTrue(hasattr(page, "sort_combo"))
        self.assertTrue(hasattr(page, "load_more_btn"))
        self.assertEqual(page.search_offset, 0)
        self.assertFalse(page.has_more_results)
        self.assertTrue(hasattr(page, "export_btn"))
        self.assertFalse(page.export_btn.isEnabled())
        self.assertTrue(hasattr(page, "tag_input"))
        self.assertTrue(hasattr(page, "favorite_only"))
        self.assertIn("标签", [page.table.horizontalHeaderItem(i).text() for i in range(page.table.columnCount())])
        self.assertIn("收藏", [page.table.horizontalHeaderItem(i).text() for i in range(page.table.columnCount())])
        page.deleteLater()

    def test_search_page_sends_asset_filters_and_renders_metadata(self):
        page = SearchPage()
        service = PagingSearchService()
        service.items = [{
            "id": 1, "document_id": 1, "original_name": "a.md", "file_type": "md",
            "content": "alpha", "tags": "python, 重点", "is_favorite": True,
        }]
        page.service = service
        page.search_page_size = 10
        page.keyword_input.setText("alpha")
        page.tag_input.setText("python")
        page.favorite_only.setChecked(True)

        page.search()

        self.assertEqual(service.meta_calls[-1][1]["tag"], "python")
        self.assertTrue(service.meta_calls[-1][1]["favorite_only"])
        self.assertEqual(page.table.item(0, 7).text(), "python, 重点")
        self.assertEqual(page.table.item(0, 8).text(), "是")
        page.deleteLater()

    def test_search_page_appends_next_page_without_replacing_existing_results(self):
        page = SearchPage()
        service = PagingSearchService()
        page.service = service
        page.search_page_size = 1
        page.keyword_input.setText("alpha")

        page.search()
        self.assertEqual([item["id"] for item in page.results], [1])
        self.assertTrue(page.load_more_btn.isEnabled())

        page.load_more_btn.click()

        self.assertEqual([item["id"] for item in page.results], [1, 2])
        self.assertFalse(page.load_more_btn.isEnabled())
        self.assertEqual([call[1]["offset"] for call in service.meta_calls], [0, 1])
        self.assertEqual(page.table.rowCount(), 2)
        page.deleteLater()

    def test_search_page_uses_document_rows_and_renders_hit_summary(self):
        page = SearchPage()
        service = PagingSearchService()
        service.items = [{
            "document_id": 1,
            "original_name": "a.md",
            "file_type": "md",
            "file_path": "C:/docs/a.md",
            "relevance_score": 12.5,
            "matched_chunk_count": 2,
            "matched_pages": [2, 8],
            "match_sources": ["content"],
            "matched_terms": ["alpha"],
            "tags": "重点",
            "is_favorite": True,
            "snippet": "alpha summary",
            "chunks": [],
        }]
        page.service = service
        page.keyword_input.setText("alpha")

        page.search()

        self.assertEqual(service.meta_calls[-1][0], "alpha")
        self.assertEqual(page.table.rowCount(), 1)
        self.assertIn("命中分块", [page.table.horizontalHeaderItem(i).text() for i in range(page.table.columnCount())])
        self.assertEqual(page.table.item(0, 3).text(), "2")
        self.assertEqual(page.table.item(0, 4).text(), "2, 8")
        page.deleteLater()

    def test_document_result_dialog_switches_between_hit_chunks(self):
        result = {
            "document_id": 1,
            "original_name": "a.md",
            "file_type": "md",
            "file_path": "C:/docs/a.md",
            "relevance_score": 10.0,
            "matched_chunk_count": 2,
            "matched_pages": [1, 2],
            "matched_terms": ["alpha"],
            "match_sources": ["content"],
            "chunks": [
                {"id": 11, "document_id": 1, "chunk_index": 0, "content": "first alpha", "page_number": 1, "relevance_score": 8.0},
                {"id": 12, "document_id": 1, "chunk_index": 1, "content": "second alpha", "page_number": 2, "relevance_score": 10.0},
            ],
        }
        service = PagingSearchService()
        service.items = [result]

        dialog = DocumentSearchResultDialog(result, service, keywords=["alpha"])

        self.assertEqual(dialog.chunk_combo.count(), 2)
        self.assertIn("first alpha", dialog.preview_text.toPlainText())
        dialog.chunk_combo.setCurrentIndex(1)
        self.assertIn("second alpha", dialog.preview_text.toPlainText())
        dialog.deleteLater()

    def test_document_result_dialog_supports_filename_only_result(self):
        result = {
            "document_id": 1,
            "original_name": "alpha.md",
            "file_type": "md",
            "file_path": "C:/docs/alpha.md",
            "snippet": "文件名命中：alpha.md；",
            "chunks": [],
        }
        dialog = DocumentSearchResultDialog(result, PagingSearchService(), keywords=["alpha"])

        self.assertEqual(dialog.chunk_combo.count(), 0)
        self.assertIn("文件名命中", dialog.preview_text.toPlainText())
        dialog.deleteLater()

    def test_search_page_uses_search_metadata_and_updates_status(self):
        page = SearchPage()
        service = PagingSearchService()
        service.items = [{
            "document_id": 1,
            "original_name": "a.md",
            "file_type": "md",
            "matched_chunk_count": 1,
            "matched_pages": [2],
            "match_sources": ["content"],
            "matched_terms": ["alpha"],
            "chunks": [],
        }]
        page.service = service
        page.keyword_input.setText("alpha")

        page.search()

        self.assertIn("1 个文档", page.status_label.text())
        self.assertIn("12.5 ms", page.status_label.text())
        self.assertIn("已显示全部结果", page.status_label.text())
        page.deleteLater()

    def test_search_page_disables_next_page_when_has_more_is_false(self):
        page = SearchPage()
        service = PagingSearchService()
        service.items = service.items[:1]
        page.service = service
        page.search_page_size = 1
        page.keyword_input.setText("alpha")

        page.search()

        self.assertFalse(page.load_more_btn.isEnabled())
        page.deleteLater()

    def test_search_page_shows_truncation_warning(self):
        class TruncatedService(PagingSearchService):
            def search_documents_with_meta(self, keywords, **kwargs):
                payload = super().search_documents_with_meta(keywords, **kwargs)
                payload["truncated"] = True
                payload["has_more"] = True
                return payload

        page = SearchPage()
        page.service = TruncatedService()
        page.keyword_input.setText("alpha")

        page.search()

        self.assertIn("结果可能被截断", page.status_label.text())
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
