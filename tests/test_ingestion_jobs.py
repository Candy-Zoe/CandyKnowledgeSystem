import os
import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager
from core.knowledge_base_service import KnowledgeBaseService


class IngestionJobDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "jobs.db"))

    def tearDown(self):
        self.temp_dir.cleanup()

    def make_file(self, name, content="source"):
        path = Path(self.temp_dir.name) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_create_job_deduplicates_paths_and_lists_items(self):
        first = self.make_file("first.txt")
        second = self.make_file("second.pdf")

        job_id = self.db.create_ingestion_job([first, first, second], kb_id=7)

        job = self.db.get_ingestion_job(job_id)
        items = self.db.list_ingestion_job_items(job_id)
        jobs = self.db.list_ingestion_jobs()

        self.assertEqual(job["kb_id"], 7)
        self.assertEqual(job["status"], "queued")
        self.assertEqual(job["total_items"], 2)
        self.assertEqual([item["status"] for item in items], ["queued", "queued"])
        self.assertEqual([item["file_name"] for item in items], ["first.txt", "second.pdf"])
        self.assertEqual(jobs[0]["id"], job_id)

    def test_update_item_recalculates_job_counters(self):
        first = self.make_file("first.txt")
        second = self.make_file("second.txt")
        job_id = self.db.create_ingestion_job([first, second])
        items = self.db.list_ingestion_job_items(job_id)

        self.db.set_ingestion_job_status(job_id, "running")
        self.db.update_ingestion_job_item(
            items[0]["id"], status="completed", progress=100, doc_id=11, message="处理完成"
        )
        self.db.update_ingestion_job_item(
            items[1]["id"], status="failed", progress=100, error_message="无法解析"
        )

        job = self.db.get_ingestion_job(job_id)
        refreshed = self.db.list_ingestion_job_items(job_id)
        self.assertEqual(job["completed_items"], 1)
        self.assertEqual(job["failed_items"], 1)
        self.assertEqual(job["skipped_items"], 0)
        self.assertEqual(refreshed[0]["doc_id"], 11)
        self.assertEqual(refreshed[1]["error_message"], "无法解析")

    def test_recover_interrupted_jobs_resets_running_item_to_queued(self):
        path = self.make_file("recover.txt")
        job_id = self.db.create_ingestion_job([path])
        item = self.db.list_ingestion_job_items(job_id)[0]
        self.db.set_ingestion_job_status(job_id, "running")
        self.db.update_ingestion_job_item(item["id"], status="processing", progress=42)

        changed = self.db.recover_interrupted_jobs()

        self.assertEqual(changed, 1)
        self.assertEqual(self.db.get_ingestion_job(job_id)["status"], "interrupted")
        recovered = self.db.list_ingestion_job_items(job_id)[0]
        self.assertEqual(recovered["status"], "queued")
        self.assertEqual(recovered["progress"], 0)
        self.assertIn("中断", recovered["message"])

    def test_processing_item_records_attempt_and_duration(self):
        path = self.make_file("timed.txt")
        job_id = self.db.create_ingestion_job([path])
        item_id = self.db.list_ingestion_job_items(job_id)[0]["id"]

        self.db.update_ingestion_job_item(item_id, status="processing", attempt_count=1)
        self.db.update_ingestion_job_item(item_id, status="completed", progress=100)

        item = self.db.list_ingestion_job_items(job_id)[0]
        self.assertEqual(item["attempt_count"], 1)
        self.assertIsNotNone(item["started_at"])
        self.assertIsNotNone(item["finished_at"])
        self.assertIsNotNone(item["duration_ms"])

    def test_old_document_without_mtime_is_not_reused_for_incremental_import(self):
        path = self.make_file("legacy.txt")
        doc_id = self.db.create_document(
            "legacy.txt", "legacy.txt", "txt", os.path.getsize(path), path
        )
        self.db.update_document_status(doc_id, "completed")

        found = self.db.find_completed_document(path, os.path.getsize(path), 12345)

        self.assertIsNone(found)

    def test_delete_finished_job_only_removes_terminal_job(self):
        path = self.make_file("delete.txt")
        queued_id = self.db.create_ingestion_job([path])
        done_id = self.db.create_ingestion_job([path])
        self.db.set_ingestion_job_status(done_id, "completed")

        self.assertFalse(self.db.delete_ingestion_job(queued_id))
        self.assertTrue(self.db.delete_ingestion_job(done_id))
        self.assertIsNone(self.db.get_ingestion_job(done_id))

    def test_service_delegates_job_queries(self):
        class RecordingDatabase:
            def list_ingestion_jobs(self, limit=50, status=None):
                return [{"limit": limit, "status": status}]

            def get_ingestion_job(self, job_id):
                return {"id": job_id}

            def list_ingestion_job_items(self, job_id):
                return [{"job_id": job_id}]

        service = KnowledgeBaseService(RecordingDatabase())

        self.assertEqual(service.list_ingestion_jobs(10, "failed"), [{"limit": 10, "status": "failed"}])
        self.assertEqual(service.get_ingestion_job(3), {"id": 3})
        self.assertEqual(service.list_ingestion_job_items(3), [{"job_id": 3}])


if __name__ == "__main__":
    unittest.main()
