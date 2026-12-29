from PySide6.QtCore import QObject, Signal
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import config
from core.service_factory import create_ingestion_job_service
from core.logger import log


class UploadWorker(QObject):
    progress = Signal(int, int)  # (file_index, percent)
    page_progress = Signal(str)  # 当前正在处理的页面信息
    file_done = Signal(int, str, str)  # (doc_id, status, message)
    results_ready = Signal(list)
    item_status = Signal(object)
    job_progress = Signal(int, int, str)  # (job_id, percent, message)
    all_done = Signal()
    error = Signal(str)

    def __init__(self, file_paths, kb_id=None, job_id=None, job_service=None):
        super().__init__()
        self.file_paths = file_paths
        self.kb_id = kb_id
        self.job_id = job_id
        self.job_service = job_service
        self._cancelled = False
        self._pause_requested = False

    @staticmethod
    def service_result_to_file_done(result):
        """Convert a service result to the existing Qt signal payload."""
        return (
            result.get("doc_id", 0),
            result.get("status", "failed"),
            result.get("message", ""),
        )

    def cancel(self):
        self._cancelled = True

    def pause(self):
        self._pause_requested = True

    def resume(self):
        self._pause_requested = False

    @staticmethod
    def summarize_results(results):
        summary = {"completed": 0, "failed": 0, "skipped": 0, "cancelled": 0}
        for result in results:
            status = result.get("status")
            if status in summary:
                summary[status] += 1
        return summary

    def run(self):
        log.info(f"开始上传任务，共 {len(self.file_paths)} 个文件")
        try:
            service = self.job_service or create_ingestion_job_service()
            if self.job_id is None:
                job = service.create_job(self.file_paths, kb_id=self.kb_id)
                self.job_id = job["id"]
            log.info(f"初始化完成: 文件处理任务 {self.job_id}")

            def on_progress(info):
                self.progress.emit(info["file_index"], info["percent"])
                self.page_progress.emit(info["message"])
                self.item_status.emit(info)
                if info.get("status") in {"completed", "failed", "skipped", "cancelled"}:
                    self.file_done.emit(
                        info.get("doc_id", 0),
                        info.get("status", "failed"),
                        info.get("message", ""),
                    )
                job_state = service.get_job(self.job_id) or {}
                total = int(job_state.get("total_items") or 0)
                done = sum(
                    int(job_state.get(key) or 0)
                    for key in ("completed_items", "failed_items", "skipped_items", "cancelled_items")
                )
                percent = int(done * 100 / total) if total else 100
                self.job_progress.emit(self.job_id, percent, info.get("message", ""))

            service.run_job(
                self.job_id,
                should_pause=lambda: self._pause_requested,
                should_cancel=lambda: self._cancelled,
                on_progress=on_progress,
            )
            items = service.list_items(self.job_id)
            self.results_ready.emit(items)

            self.all_done.emit()
            log.info(f"文件处理任务完成: {self.job_id}")

        except Exception as e:
            log.error(f"上传任务异常: {e}")
            try:
                if self.job_id and self.job_service:
                    self.job_service.set_job_failed(self.job_id, str(e))
            except Exception:
                pass
            self.error.emit(str(e))
            self.all_done.emit()
