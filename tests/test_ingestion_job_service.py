import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager
from core.ingestion_job_service import IngestionJobService
from core.ingestion_service import IngestionService


class FakeParser:
    def __init__(self, failures=None):
        self.failures = failures or set()
        self.calls = []

    def parse(self, file_path, file_type):
        self.calls.append(file_path)
        if file_path in self.failures:
            raise RuntimeError("无法解析")
        return f"parsed {Path(file_path).name}"


class FakeTextProcessor:
    def chunk_text(self, text):
        return [{"chunk_index": 0, "content": text, "token_count": 1}]


class IngestionJobServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "jobs.db"))
        self.parser = FakeParser()
        ingestion = IngestionService(self.parser, FakeTextProcessor(), self.db)
        self.service = IngestionJobService(ingestion, self.db)

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_file(self, name, content="source"):
        path = Path(self.temp_dir.name) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_run_job_continues_after_file_failure_and_updates_summary(self):
        first = self.make_file("good.txt")
        second = self.make_file("broken.txt")
        self.parser.failures.add(second)
        job = self.service.create_job([first, second], kb_id=3)

        result = self.service.run_job(job["id"])

        self.assertEqual(result["status"], "failed")
        items = self.db.list_ingestion_job_items(job["id"])
        self.assertEqual([item["status"] for item in items], ["completed", "failed"])
        summary = self.db.get_ingestion_job(job["id"])
        self.assertEqual(summary["completed_items"], 1)
        self.assertEqual(summary["failed_items"], 1)

    def test_cancel_callback_marks_remaining_items_cancelled(self):
        first = self.make_file("first.txt")
        second = self.make_file("second.txt")
        completed = {"value": False}

        def on_progress(info):
            if info["status"] == "completed":
                completed["value"] = True

        job = self.service.create_job([first, second])
        result = self.service.run_job(
            job["id"],
            should_cancel=lambda: completed["value"],
            on_progress=on_progress,
        )

        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(
            [item["status"] for item in self.db.list_ingestion_job_items(job["id"])],
            ["completed", "cancelled"],
        )

    def test_pause_callback_leaves_queued_items_for_resume(self):
        first = self.make_file("pause-first.txt")
        second = self.make_file("pause-second.txt")
        job = self.service.create_job([first, second])

        paused = self.service.run_job(job["id"], should_pause=lambda: True)

        self.assertEqual(paused["status"], "paused")
        self.assertEqual(
            [item["status"] for item in self.db.list_ingestion_job_items(job["id"])],
            ["queued", "queued"],
        )
        self.service.resume_job(job["id"])
        resumed = self.service.run_job(job["id"])
        self.assertEqual(resumed["status"], "completed")

    def test_retry_failed_items_only_requeues_failed_items(self):
        good = self.make_file("good.txt")
        broken = self.make_file("broken.txt")
        self.parser.failures.add(broken)
        job = self.service.create_job([good, broken])
        self.service.run_job(job["id"])

        self.parser.failures.clear()
        self.assertEqual(self.service.retry_failed_items(job["id"]), 1)
        items_before = self.db.list_ingestion_job_items(job["id"])
        self.assertEqual([item["status"] for item in items_before], ["completed", "queued"])

        result = self.service.run_job(job["id"])

        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(self.parser.calls), 3)

    def test_retry_single_failed_item_only_requeues_selected_item(self):
        good = self.make_file("single-good.txt")
        broken = self.make_file("single-broken.txt")
        self.parser.failures.add(broken)
        job = self.service.create_job([good, broken])
        self.service.run_job(job["id"])
        failed_item = next(
            item for item in self.db.list_ingestion_job_items(job["id"])
            if item["status"] == "failed"
        )

        self.parser.failures.clear()
        self.assertTrue(self.service.retry_item(job["id"], failed_item["id"]))
        items = self.db.list_ingestion_job_items(job["id"])

        self.assertEqual([item["status"] for item in items], ["completed", "queued"])
        self.service.run_job(job["id"])
        self.assertEqual(self.db.get_ingestion_job(job["id"])["status"], "completed")

    def test_progress_completion_includes_document_id(self):
        path = self.make_file("progress-id.txt")
        job = self.service.create_job([path])
        events = []

        self.service.run_job(job["id"], on_progress=events.append)

        completed = [event for event in events if event["status"] == "completed"][-1]
        self.assertGreater(completed["doc_id"], 0)

    def test_item_database_failure_converges_job_to_failed(self):
        path = self.make_file("db-failure.txt")
        real_db = self.db

        class FailingCompletionDatabase:
            def __getattr__(self, name):
                return getattr(real_db, name)

            def update_ingestion_job_item(self, item_id, **updates):
                if updates.get("status") == "completed":
                    raise RuntimeError("任务明细写入失败")
                return real_db.update_ingestion_job_item(item_id, **updates)

        job_service = IngestionJobService(
            IngestionService(self.parser, FakeTextProcessor(), FailingCompletionDatabase()),
            FailingCompletionDatabase(),
        )
        job = job_service.create_job([path])

        result = job_service.run_job(job["id"])

        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.db.list_ingestion_job_items(job["id"])[0]["status"], "failed")

    def test_unchanged_completed_file_is_skipped_without_reparsing(self):
        path = self.make_file("unchanged.txt")
        first_job = self.service.create_job([path])
        self.service.run_job(first_job["id"])
        self.parser.calls.clear()

        second_job = self.service.create_job([path])
        result = self.service.run_job(second_job["id"])

        self.assertEqual(result["status"], "completed")
        self.assertEqual(self.parser.calls, [])
        item = self.db.list_ingestion_job_items(second_job["id"])[0]
        self.assertEqual(item["status"], "skipped")
        self.assertIn("文件未变化", item["message"])

    def test_empty_job_completes_without_starting_parser(self):
        job = self.service.create_job([])

        result = self.service.run_job(job["id"])

        self.assertEqual(result["status"], "completed")
        self.assertEqual(self.db.get_ingestion_job(job["id"])["total_items"], 0)
        self.assertEqual(self.parser.calls, [])


if __name__ == "__main__":
    unittest.main()
