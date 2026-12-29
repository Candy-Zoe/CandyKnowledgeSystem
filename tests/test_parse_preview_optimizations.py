import unittest
import os
import tempfile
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

    def __init__(self):
        self.closed = False

    def __len__(self):
        return 4

    def __getitem__(self, index):
        return FakePdfPage()

    def close(self):
        self.closed = True

    def load_page(self, index):
        self.loaded_page = index
        return FakeRenderedPage()


class FakeRenderedPage:
    def get_pixmap(self, matrix=None, alpha=False):
        return FakePixmap()


class FakePixmap:
    samples = b"\x00\x00\x00"
    width = 1
    height = 1
    stride = 3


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

    def test_pdf_preview_supports_previous_next_and_page_jump(self):
        from gui.pages.search_page import PdfPagePreviewDialog

        document = FakePdfDocument()
        with patch("fitz.open", return_value=document):
            dialog = PdfPagePreviewDialog("dummy.pdf", 2)

        self.assertEqual(dialog.current_page, 2)
        self.assertEqual(dialog.page_count, 4)
        dialog.go_previous()
        self.assertEqual(dialog.current_page, 1)
        dialog.go_next()
        self.assertEqual(dialog.current_page, 2)
        dialog.page_input.setText("4")
        dialog.jump_to_page()
        self.assertEqual(dialog.current_page, 4)
        self.assertIn("第 4 / 4 页", dialog.page_label.text())
        dialog.deleteLater()

    def test_pdf_preview_clamps_page_and_disables_boundary_buttons(self):
        from gui.pages.search_page import PdfPagePreviewDialog

        document = FakePdfDocument()
        with patch("fitz.open", return_value=document):
            first = PdfPagePreviewDialog("dummy.pdf", 0)
            last = PdfPagePreviewDialog("dummy.pdf", 99)

        self.assertEqual(first.current_page, 1)
        self.assertFalse(first.previous_btn.isEnabled())
        self.assertTrue(first.next_btn.isEnabled())
        self.assertEqual(last.current_page, 4)
        self.assertTrue(last.previous_btn.isEnabled())
        self.assertFalse(last.next_btn.isEnabled())
        first.deleteLater()
        last.deleteLater()

    def test_pdf_preview_rejects_invalid_page_input(self):
        from gui.pages.search_page import PdfPagePreviewDialog

        with patch("fitz.open", return_value=FakePdfDocument()):
            dialog = PdfPagePreviewDialog("dummy.pdf", 2)

        for value in ("", "abc", "99"):
            dialog.page_input.setText(value)
            dialog.jump_to_page()
            self.assertEqual(dialog.current_page, 2)
        dialog.deleteLater()

    def test_pdf_preview_displays_page_counter_and_keeps_system_open_button(self):
        from gui.pages.search_page import PdfPagePreviewDialog

        with patch("fitz.open", return_value=FakePdfDocument()):
            dialog = PdfPagePreviewDialog("dummy.pdf", 2)

        self.assertIn("第 2 / 4 页", dialog.page_label.text())
        self.assertIn("调用系统程序打开 PDF", dialog.system_open_btn.text())
        dialog.deleteLater()

    def test_pdf_preview_closes_document_when_dialog_closes(self):
        from gui.pages.search_page import PdfPagePreviewDialog

        document = FakePdfDocument()
        with patch("fitz.open", return_value=document):
            dialog = PdfPagePreviewDialog("dummy.pdf", 2)

        dialog.close()
        self.assertTrue(document.closed)

    def test_search_result_dialog_keeps_non_pdf_system_open_behavior(self):
        from gui.pages.search_page import SearchResultDialog

        with tempfile.NamedTemporaryFile(suffix=".txt") as handle:
            result = {
                "original_name": "notes.txt",
                "file_type": "txt",
                "file_path": handle.name,
                "content": "普通文本",
            }
            dialog = SearchResultDialog(result)
            with patch("gui.pages.search_page.QDesktopServices.openUrl", return_value=True) as open_url:
                with patch("gui.pages.search_page.PdfPagePreviewDialog") as preview:
                    dialog.open_original()
            open_url.assert_called_once()
            preview.assert_not_called()
            dialog.deleteLater()

    def test_search_result_dialog_starts_pdf_preview_at_hit_page(self):
        from gui.pages.search_page import SearchResultDialog

        with tempfile.NamedTemporaryFile(suffix=".pdf") as handle:
            result = {
                "original_name": "guide.pdf",
                "file_type": "pdf",
                "file_path": handle.name,
                "page_number": 3,
                "content": "[第3页]命中内容",
            }
            dialog = SearchResultDialog(result)
            with patch("gui.pages.search_page.PdfPagePreviewDialog") as preview:
                dialog.open_original()
                preview.assert_called_once_with(handle.name, 3, dialog)
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
