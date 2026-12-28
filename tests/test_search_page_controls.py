import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from gui.pages.search_page import SearchPage


class PagingSearchService:
    def __init__(self):
        self.items = [
            {"id": 1, "document_id": 1, "original_name": "a.md", "file_type": "md", "content": "alpha"},
            {"id": 2, "document_id": 2, "original_name": "b.md", "file_type": "md", "content": "beta"},
        ]
        self.calls = []

    def search_content(self, keywords, **kwargs):
        self.calls.append((keywords, kwargs))
        offset = kwargs.get("offset", 0)
        limit = kwargs.get("limit", 500)
        return self.items[offset:offset + limit]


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

        self.assertEqual(service.calls[-1][1]["tag"], "python")
        self.assertTrue(service.calls[-1][1]["favorite_only"])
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
        self.assertEqual([call[1]["offset"] for call in service.calls], [0, 1])
        self.assertEqual(page.table.rowCount(), 2)
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
