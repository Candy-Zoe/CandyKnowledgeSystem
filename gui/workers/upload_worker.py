from PySide6.QtCore import QObject, Signal
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import config
from core.service_factory import create_ingestion_service
from core.logger import log


class UploadWorker(QObject):
    progress = Signal(int, int)  # (file_index, percent)
    page_progress = Signal(str)  # 当前正在处理的页面信息
    file_done = Signal(int, str, str)  # (doc_id, status, message)
    results_ready = Signal(list)
    all_done = Signal()
    error = Signal(str)

    def __init__(self, file_paths, kb_id=None):
        super().__init__()
        self.file_paths = file_paths
        self.kb_id = kb_id
        self._cancelled = False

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
            service = create_ingestion_service()
            log.info("初始化完成: 数据库、解析器、分块器和导入服务")

            def on_progress(info):
                self.progress.emit(info["file_index"], info["percent"])
                self.page_progress.emit(info["message"])

            results = service.ingest_files(
                self.file_paths,
                kb_id=self.kb_id,
                should_cancel=lambda: self._cancelled,
                on_progress=on_progress,
            )
            for result in results:
                self.file_done.emit(*self.service_result_to_file_done(result))
            self.results_ready.emit(results)

            self.all_done.emit()
            log.info("上传任务全部完成")

        except Exception as e:
            log.error(f"上传任务异常: {e}")
            self.error.emit(str(e))
