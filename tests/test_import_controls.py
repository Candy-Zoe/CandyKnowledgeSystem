import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from gui.pages.upload_page import UploadPage
from gui.workers.upload_worker import UploadWorker


class ImportControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_worker_summarizes_import_statuses(self):
        summary = UploadWorker.summarize_results([
            {"status": "completed"},
            {"status": "completed"},
            {"status": "failed"},
            {"status": "skipped"},
            {"status": "cancelled"},
        ])

        self.assertEqual(
            summary,
            {"completed": 2, "failed": 1, "skipped": 1, "cancelled": 1},
        )

    def test_upload_page_exposes_cancel_and_result_summary_controls(self):
        page = UploadPage()

        self.assertTrue(hasattr(page, "cancel_btn"))
        self.assertTrue(hasattr(page, "result_summary"))
        self.assertFalse(page.cancel_btn.isEnabled())
        page.deleteLater()

    def test_upload_progress_uses_file_and_within_file_percent(self):
        page = UploadPage()
        page.progress_bar.setMaximum(200)

        page.on_progress(1, 50)

        self.assertEqual(page.progress_bar.value(), 150)
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
