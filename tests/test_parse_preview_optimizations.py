import unittest
import os
from unittest.mock import patch

import config
from core.document_parser import DocumentParser
from core.parsers.pdf_parser import PDFPage, PDFParser, PDFResult
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class FakePdfPage:
    def get_text(self, mode):
        return "普通文本页"

    def find_tables(self):
        raise AssertionError("默认快速模式不应执行逐页表格探测")

    def get_images(self, full=True):
        return []


class FakePdfDocument:
    is_encrypted = False
    metadata = {}

    def __len__(self):
        return 1

    def __getitem__(self, index):
        return FakePdfPage()

    def close(self):
        pass


class ParsePreviewOptimizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_default_pdf_settings_use_fast_mode(self):
        parser = DocumentParser()

        self.assertEqual(config.DEFAULT_SETTINGS["page_sleep_ms"], 0)
        self.assertEqual(parser.page_sleep_ms, 0)
        self.assertFalse(parser.extract_pdf_tables)
        self.assertFalse(parser._pdf_parser.extract_tables)

    def test_fast_pdf_mode_skips_per_page_table_detection(self):
        parser = PDFParser(use_ocr=False, extract_tables=False)
        result = PDFResult(file_path="dummy.pdf")

        with patch("fitz.open", return_value=FakePdfDocument()):
            parsed = parser._parse_with_pymupdf("dummy.pdf", result)

        self.assertEqual(parsed.pages[0].text, "普通文本页")
        self.assertEqual(parsed.pages[0].page_number, 1)

    def test_search_page_marker_can_be_used_as_exact_pdf_page(self):
        from gui.pages.search_page import SearchPage, SearchResultDialog

        result = {
            "page_number": 8,
            "content": "[第3页]\n旧的分块内容",
        }

        self.assertEqual(SearchResultDialog._infer_page_number(result), 8)

        page = SearchPage()
        self.assertTrue(hasattr(page, "preview_text"))
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
