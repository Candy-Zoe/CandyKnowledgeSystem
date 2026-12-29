"""Persistent orchestration for batch document ingestion jobs."""

import os
from pathlib import Path


class IngestionJobService:
    """Schedule files through the existing single-file ingestion service."""

    def __init__(self, ingestion_service, database):
        self.ingestion_service = ingestion_service
        self.database = database

    def create_job(self, file_paths, kb_id=None) -> dict:
        job_id = self.database.create_ingestion_job(file_paths, kb_id=kb_id)
        return self.database.get_ingestion_job(job_id)

    def get_job(self, job_id):
        return self.database.get_ingestion_job(job_id)

    def list_jobs(self, limit=50, status=None):
        return self.database.list_ingestion_jobs(limit=limit, status=status)

    def list_items(self, job_id):
        return self.database.list_ingestion_job_items(job_id)

    def pause_job(self, job_id):
        job = self.get_job(job_id)
        if job and job.get("status") in {"queued", "running"}:
            self.database.set_ingestion_job_status(job_id, "paused")
            return True
        return False

    def resume_job(self, job_id):
        job = self.get_job(job_id)
        if job and job.get("status") in {"paused", "interrupted"}:
            self.database.set_ingestion_job_status(job_id, "queued")
            return True
        return False

    def cancel_job(self, job_id):
        job = self.get_job(job_id)
        if not job or job.get("status") in {"completed", "cancelled"}:
            return False
        self._cancel_queued_items(job_id)
        self.database.set_ingestion_job_status(job_id, "cancelled")
        return True

    def retry_failed_items(self, job_id) -> int:
        items = self.list_items(job_id)
        count = 0
        for item in items:
            if item.get("status") != "failed":
                continue
            if self.retry_item(job_id, item["id"]):
                count += 1
        if count:
            self.database.set_ingestion_job_status(job_id, "queued")
        return count

    def retry_item(self, job_id, item_id) -> bool:
        item = next((item for item in self.list_items(job_id) if item["id"] == item_id), None)
        if not item or item.get("status") != "failed":
            return False
        self.database.update_ingestion_job_item(
            item_id,
            status="queued",
            progress=0,
            message="等待重试",
            error_message="",
        )
        self.database.set_ingestion_job_status(job_id, "queued")
        return True

    def delete_finished_job(self, job_id) -> bool:
        return self.database.delete_ingestion_job(job_id)

    def set_job_failed(self, job_id, message):
        self.database.set_ingestion_job_status(job_id, "failed", message)

    def run_job(
        self,
        job_id,
        should_pause=None,
        should_cancel=None,
        on_progress=None,
    ) -> dict:
        job = self.get_job(job_id)
        if not job:
            return {"id": job_id, "status": "rejected", "message": "任务不存在"}
        if job.get("status") in {"completed", "cancelled"}:
            return job

        items = self.list_items(job_id)
        if not items:
            self.database.set_ingestion_job_status(job_id, "completed")
            return self.get_job(job_id)

        self.database.set_ingestion_job_status(job_id, "running")
        for index, item in enumerate(items):
            if item.get("status") != "queued":
                continue
            if should_cancel and should_cancel():
                self._cancel_queued_items(job_id)
                self.database.set_ingestion_job_status(job_id, "cancelled")
                break
            if should_pause and should_pause():
                self.database.set_ingestion_job_status(job_id, "paused")
                break

            try:
                self._process_item(job, item, index, on_progress)
            except Exception as exc:
                message = str(exc)
                try:
                    self.database.update_ingestion_job_item(
                        item["id"],
                        status="failed",
                        progress=100,
                        message=message,
                        error_message=message,
                    )
                except Exception:
                    self.database.set_ingestion_job_status(job_id, "failed", message)
                self._notify(
                    on_progress,
                    job["id"],
                    item["id"],
                    index,
                    100,
                    message,
                    "failed",
                    doc_id=item.get("doc_id"),
                )

        current_items = self.list_items(job_id)
        if self.get_job(job_id).get("status") == "paused":
            return self.get_job(job_id)
        if self.get_job(job_id).get("status") == "cancelled":
            return self.get_job(job_id)
        if any(item.get("status") == "queued" for item in current_items):
            self.database.set_ingestion_job_status(job_id, "queued")
        elif any(item.get("status") == "failed" for item in current_items):
            self.database.set_ingestion_job_status(job_id, "failed")
        else:
            self.database.set_ingestion_job_status(job_id, "completed")
        return self.get_job(job_id)

    def _process_item(self, job, item, file_index, on_progress):
        file_path = item.get("file_path", "")
        try:
            path = Path(file_path)
            stat = path.stat()
            existing = self._find_unchanged_document(file_path, stat.st_size, stat.st_mtime_ns)
            if existing:
                self.database.update_ingestion_job_item(
                    item["id"],
                    status="skipped",
                    progress=100,
                    doc_id=existing.get("id"),
                    message="文件未变化，已跳过解析",
                    error_message="",
                )
                self._notify(
                    on_progress,
                    job["id"],
                    item["id"],
                    file_index,
                    100,
                    "文件未变化，已跳过解析",
                    "skipped",
                    doc_id=existing.get("id"),
                )
                return
        except OSError:
            pass

        self.database.update_ingestion_job_item(
            item["id"], status="processing", progress=0, message="准备解析", error_message=""
            , attempt_count=int(item.get("attempt_count") or 0) + 1
        )
        try:
            result = self.ingestion_service.ingest_file(
                file_path,
                kb_id=job.get("kb_id"),
                on_progress=lambda info: self._notify(
                    on_progress,
                    job["id"],
                    item["id"],
                    file_index,
                    info.get("percent", 0),
                    info.get("message", ""),
                    "processing",
                    doc_id=item.get("doc_id"),
                ),
                file_index=file_index,
            )
        except Exception as exc:
            result = {
                "status": "failed",
                "doc_id": 0,
                "message": str(exc),
                "total_chunks": 0,
            }
        status = result.get("status", "failed")
        message = result.get("message", "")
        self.database.update_ingestion_job_item(
            item["id"],
            status=status,
            progress=100,
            doc_id=result.get("doc_id") or None,
            message=message,
            error_message=message if status == "failed" else "",
        )
        self._notify(
            on_progress,
            job["id"],
            item["id"],
            file_index,
            100,
            message,
            status,
            doc_id=result.get("doc_id") or item.get("doc_id"),
        )

    def _find_unchanged_document(self, file_path, file_size, file_mtime_ns):
        finder = getattr(self.database, "find_completed_document", None)
        if not finder:
            return None
        try:
            return finder(file_path, file_size, file_mtime_ns)
        except TypeError:
            return finder(file_path, file_size)

    def _cancel_queued_items(self, job_id):
        for item in self.list_items(job_id):
            if item.get("status") == "queued":
                self.database.update_ingestion_job_item(
                    item["id"], status="cancelled", progress=0, message="任务已取消", error_message=""
                )

    @staticmethod
    def _notify(callback, job_id, item_id, file_index, percent, message, status, doc_id=None):
        if callback:
            callback({
                "job_id": job_id,
                "item_id": item_id,
                "file_index": file_index,
                "percent": percent,
                "message": message,
                "status": status,
                "doc_id": doc_id or 0,
            })
