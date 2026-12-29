import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from gui.pages.upload_page import UploadPage
from gui.workers.upload_worker import UploadWorker


class FakeJobService:
    def __init__(self):
        self.recover_calls = 0
        self.jobs = [{
            "id": 5,
            "status": "paused",
            "total_items": 2,
            "completed_items": 1,
            "failed_items": 0,
            "skipped_items": 0,
            "cancelled_items": 0,
        }]
        self.items = [{
            "id": 51,
            "job_id": 5,
            "file_name": "guide.pdf",
            "status": "completed",
            "progress": 100,
            "message": "处理完成",
            "error_message": "",
        }, {
            "id": 52,
            "job_id": 5,
            "file_name": "broken.pdf",
            "status": "queued",
            "progress": 0,
            "message": "",
            "error_message": "",
        }]

    def list_jobs(self, limit=50, status=None):
        return self.jobs

    def recover_interrupted_jobs(self):
        self.recover_calls += 1
        return 0

    def get_job(self, job_id):
        return next((job for job in self.jobs if job["id"] == job_id), None)

    def list_items(self, job_id):
        return self.items

    def resume_job(self, job_id):
        return True

    def retry_failed_items(self, job_id):
        return 1


class IngestionWorkbenchGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_upload_page_exposes_processing_center_controls(self):
        page = UploadPage()

        self.assertTrue(hasattr(page, "job_history_combo"))
        self.assertTrue(hasattr(page, "job_table"))
        self.assertTrue(hasattr(page, "pause_btn"))
        self.assertTrue(hasattr(page, "resume_btn"))
        self.assertTrue(hasattr(page, "cancel_btn"))
        self.assertTrue(hasattr(page, "retry_btn"))
        self.assertTrue(hasattr(page, "retry_item_btn"))
        self.assertTrue(hasattr(page, "delete_job_btn"))
        self.assertFalse(page.pause_btn.isEnabled())
        page.deleteLater()

    def test_upload_page_renders_job_items_and_summary(self):
        page = UploadPage()
        page.job_service = FakeJobService()

        page.current_job_id = 5
        page.populate_job_items(page.job_service.items)
        page.update_job_summary(page.job_service.jobs[0])

        self.assertEqual(page.job_table.rowCount(), 2)
        self.assertEqual(page.job_table.item(0, 0).text(), "guide.pdf")
        self.assertEqual(page.job_table.item(0, 1).text(), "已完成")
        self.assertIn("完成 1", page.result_summary.text())
        page.deleteLater()

    def test_item_progress_updates_matching_row(self):
        page = UploadPage()
        page.populate_job_items([{
            "id": 21,
            "file_name": "guide.pdf",
            "status": "queued",
            "progress": 0,
            "message": "",
            "error_message": "",
        }])

        page.on_item_status({
            "item_id": 21,
            "file_index": 0,
            "percent": 42,
            "status": "processing",
            "message": "正在解析",
        })

        self.assertEqual(page.job_table.item(0, 1).text(), "处理中")
        self.assertEqual(page.job_table.item(0, 2).text(), "42%")
        self.assertIn("正在解析", page.job_table.item(0, 3).text())
        page.deleteLater()

    def test_load_job_history_selects_paused_job_and_enables_resume(self):
        page = UploadPage()
        page.job_service = FakeJobService()

        page.load_job_history()
        page.job_history_combo.setCurrentIndex(1)

        self.assertEqual(page.job_history_combo.currentData(), 5)
        self.assertTrue(page.resume_btn.isEnabled())
        page.deleteLater()

    def test_load_job_history_recovers_interrupted_jobs_before_listing(self):
        page = UploadPage()
        page.job_service = FakeJobService()

        page.load_job_history()

        self.assertEqual(page.job_service.recover_calls, 1)
        page.deleteLater()

    def test_worker_control_flags_are_safe_before_thread_starts(self):
        worker = UploadWorker([], job_id=3)

        worker.pause()
        self.assertTrue(worker._pause_requested)
        worker.resume()
        self.assertFalse(worker._pause_requested)
        worker.cancel()
        self.assertTrue(worker._cancelled)

    def test_worker_emits_all_done_when_job_service_raises(self):
        class FailingJobService:
            def run_job(self, *args, **kwargs):
                raise RuntimeError("worker failure")

        worker = UploadWorker([], job_id=3, job_service=FailingJobService())
        errors = []
        completed = []
        worker.error.connect(errors.append)
        worker.all_done.connect(lambda: completed.append(True))

        worker.run()

        self.assertEqual(errors, ["worker failure"])
        self.assertEqual(completed, [True])


if __name__ == "__main__":
    unittest.main()
