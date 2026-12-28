from PySide6.QtCore import QObject, Signal

from core.service_factory import create_knowledge_base_service
from core.logger import log


class ReingestWorker(QObject):
    """Run one document reparse outside the document-management UI thread."""

    progress = Signal(int, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, doc_id, service=None):
        super().__init__()
        self.doc_id = doc_id
        self.service = service

    def run(self):
        try:
            service = self.service or create_knowledge_base_service()

            def on_progress(info):
                self.progress.emit(info.get("percent", 0), info.get("message", ""))

            result = service.reingest_document(self.doc_id, on_progress=on_progress)
            self.finished.emit(result)
        except Exception as exc:
            log.error(f"文档重解析任务异常: {exc}")
            self.error.emit(str(exc))
