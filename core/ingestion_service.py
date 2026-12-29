"""Application service for turning files into indexed knowledge-base chunks."""

import os
from pathlib import Path
from typing import Callable, Optional

from core.logger import log


class IngestionService:
    """Coordinate parsing, chunking, and persistence for document ingestion.

    The service deliberately has no Qt dependency.  A GUI worker can translate
    the progress callbacks and result dictionaries into signals, while scripts
    and tests can call the same workflow directly.
    """

    def __init__(
        self,
        parser,
        text_processor,
        database,
        logger=None,
        max_file_size_bytes: Optional[int] = None,
    ):
        self.parser = parser
        self.text_processor = text_processor
        self.database = database
        self.logger = logger or log
        self.max_file_size_bytes = max_file_size_bytes

    def ingest_file(
        self,
        file_path: str,
        kb_id: Optional[int] = None,
        on_progress: Optional[Callable[[dict], None]] = None,
        file_index: int = 0,
    ) -> dict:
        """Import one file and return a stable, UI-independent result."""
        path = Path(file_path)
        filename = path.name
        try:
            file_size = path.stat().st_size
            file_mtime_ns = path.stat().st_mtime_ns
        except OSError as exc:
            return self._failed_result(file_path, 0, str(exc), on_progress, file_index)

        if self.max_file_size_bytes is not None and file_size > self.max_file_size_bytes:
            message = (
                f"文件过大 ({file_size // 1024 // 1024}MB > "
                f"{self.max_file_size_bytes // 1024 // 1024}MB)"
            )
            return self._failed_result(file_path, 0, message, on_progress, file_index)

        find_completed = getattr(self.database, "find_completed_document", None)
        if find_completed:
            try:
                existing = find_completed(str(path), file_size, file_mtime_ns)
            except TypeError:
                existing = find_completed(str(path), file_size)
            if existing:
                if kb_id:
                    link_document = getattr(self.database, "add_document_to_knowledge_base", None)
                    if link_document:
                        link_document(existing["id"], kb_id)
                message = f"已跳过：文件已导入（文档 ID {existing['id']}）"
                self._notify(on_progress, file_index, 100, message)
                return {
                    "file_path": file_path,
                    "doc_id": existing["id"],
                    "status": "skipped",
                    "message": message,
                    "total_chunks": existing.get("total_chunks", 0),
                }

        file_type = path.suffix.lower().lstrip(".")
        if not file_type and path.name.lower() in ("dockerfile", "makefile"):
            file_type = path.name.lower()

        doc_id = 0
        try:
            doc_id = self.database.create_document(
                filename=filename,
                original_name=filename,
                file_type=file_type,
                file_size=file_size,
                file_path=str(path),
                kb_id=kb_id,
                file_mtime_ns=file_mtime_ns,
            )
            self.database.update_document_status(doc_id, "processing")
            self._notify(on_progress, file_index, 0, "正在解析文档...")

            text = self.parser.parse(str(path), file_type)
            if not text:
                return self._failed_result(
                    file_path, doc_id, "无法提取文本内容", on_progress, file_index
                )

            self._notify(on_progress, file_index, 30, "正在分块...")
            chunks = self.text_processor.chunk_text(text)
            if not chunks:
                return self._failed_result(
                    file_path, doc_id, "文本分块失败", on_progress, file_index
                )

            self._notify(on_progress, file_index, 80, "正在保存到数据库...")
            self.database.create_chunks(doc_id, chunks)
            self.database.update_document_chunks(doc_id, len(chunks))
            self.database.update_document_status(doc_id, "completed")
            self._notify(on_progress, file_index, 100, "处理完成")
            return {
                "file_path": file_path,
                "doc_id": doc_id,
                "status": "completed",
                "message": f"成功处理 {len(chunks)} 个分块",
                "total_chunks": len(chunks),
            }
        except Exception as exc:
            message = str(exc)
            self.logger.error(f"{filename}: 处理失败 - {message}")
            if doc_id:
                try:
                    self.database.update_document_status(doc_id, "failed", message)
                except Exception as status_exc:
                    self.logger.error(f"更新文档失败状态失败: {status_exc}")
            self._notify(on_progress, file_index, 100, message)
            return {
                "file_path": file_path,
                "doc_id": doc_id,
                "status": "failed",
                "message": message,
                "total_chunks": 0,
            }

    def reingest_document(
        self,
        doc_id: int,
        on_progress: Optional[Callable[[dict], None]] = None,
        file_index: int = 0,
    ) -> dict:
        """Re-parse an abnormal document in place, preserving its identity and metadata."""
        document = self.database.get_document(doc_id)
        if not document:
            return {
                "doc_id": doc_id,
                "file_path": "",
                "status": "rejected",
                "message": "文档不存在",
                "total_chunks": 0,
            }

        status = document.get("status")
        total_chunks = int(document.get("total_chunks") or 0)
        allowed = status in {"failed", "cancelled"} or (status == "completed" and total_chunks == 0)
        if not allowed:
            return {
                "doc_id": doc_id,
                "file_path": document.get("file_path", ""),
                "status": "rejected",
                "message": "只有失败、取消或空分块文档可以重解析",
                "total_chunks": total_chunks,
            }

        file_path = document.get("file_path", "")
        path = Path(file_path)
        try:
            file_size = path.stat().st_size
            file_mtime_ns = path.stat().st_mtime_ns
        except OSError as exc:
            return self._reingest_failed(document, str(exc), on_progress, file_index)

        if self.max_file_size_bytes is not None and file_size > self.max_file_size_bytes:
            message = (
                f"文件过大 ({file_size // 1024 // 1024}MB > "
                f"{self.max_file_size_bytes // 1024 // 1024}MB)"
            )
            return self._reingest_failed(document, message, on_progress, file_index)

        file_type = document.get("file_type") or path.suffix.lower().lstrip(".")
        try:
            update_file_info = getattr(self.database, "update_document_file_info", None)
            if update_file_info:
                try:
                    update_file_info(doc_id, file_size, file_type, file_mtime_ns)
                except TypeError:
                    update_file_info(doc_id, file_size, file_type)
            self.database.delete_document_chunks(doc_id)
            self.database.update_document_chunks(doc_id, 0)
            self.database.update_document_status(doc_id, "processing")
            self._notify(on_progress, file_index, 0, "正在重新解析文档...")
            text = self.parser.parse(str(path), file_type)
            if not text:
                return self._reingest_failed(document, "无法提取文本内容", on_progress, file_index)
            self._notify(on_progress, file_index, 30, "正在重新分块...")
            chunks = self.text_processor.chunk_text(text)
            if not chunks:
                return self._reingest_failed(document, "文本分块失败", on_progress, file_index)
            self._notify(on_progress, file_index, 80, "正在更新数据库...")
            self.database.create_chunks(doc_id, chunks)
            self.database.update_document_chunks(doc_id, len(chunks))
            self.database.update_document_status(doc_id, "completed")
            self._notify(on_progress, file_index, 100, "重解析完成")
            return {
                "doc_id": doc_id,
                "file_path": file_path,
                "status": "completed",
                "message": f"成功重解析 {len(chunks)} 个分块",
                "total_chunks": len(chunks),
            }
        except Exception as exc:
            message = str(exc)
            self.logger.error(f"{path.name}: 重解析失败 - {message}")
            return self._reingest_failed(document, message, on_progress, file_index)

    def _reingest_failed(self, document, message, on_progress, file_index):
        doc_id = document.get("id", 0)
        try:
            self.database.update_document_status(doc_id, "failed", message)
            self.database.update_document_chunks(doc_id, 0)
        except Exception as exc:
            self.logger.error(f"更新重解析失败状态失败: {exc}")
        self._notify(on_progress, file_index, 100, message)
        return {
            "doc_id": doc_id,
            "file_path": document.get("file_path", ""),
            "status": "failed",
            "message": message,
            "total_chunks": 0,
        }

    def ingest_files(
        self,
        file_paths: list[str],
        kb_id: Optional[int] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        on_progress: Optional[Callable[[dict], None]] = None,
    ) -> list[dict]:
        """Import a batch, continuing after per-file failures."""
        results = []
        seen_paths = {}
        for index, file_path in enumerate(file_paths):
            if should_cancel and should_cancel():
                results.append({
                    "file_path": file_path,
                    "doc_id": 0,
                    "status": "cancelled",
                    "message": "上传任务已取消",
                    "total_chunks": 0,
                })
                continue
            normalized_path = os.path.normcase(os.path.abspath(file_path))
            if normalized_path in seen_paths:
                first_result = seen_paths[normalized_path]
                result = {
                    "file_path": file_path,
                    "doc_id": first_result.get("doc_id", 0),
                    "status": "skipped",
                    "message": "已跳过：本批次中已处理相同文件",
                    "total_chunks": first_result.get("total_chunks", 0),
                }
                self._notify(on_progress, index, 100, result["message"])
                results.append(result)
                continue
            results.append(
                self.ingest_file(
                    file_path,
                    kb_id=kb_id,
                    on_progress=on_progress,
                    file_index=index,
                )
            )
            seen_paths[normalized_path] = results[-1]
        return results

    def _failed_result(self, file_path, doc_id, message, on_progress, file_index):
        if doc_id:
            try:
                self.database.update_document_status(doc_id, "failed", message)
            except Exception as exc:
                self.logger.error(f"更新文档失败状态失败: {exc}")
        self.logger.warning(f"{os.path.basename(file_path)}: {message}")
        self._notify(on_progress, file_index, 100, message)
        return {
            "file_path": file_path,
            "doc_id": doc_id,
            "status": "failed",
            "message": message,
            "total_chunks": 0,
        }

    @staticmethod
    def _notify(callback, file_index, percent, message):
        if callback:
            callback({
                "file_index": file_index,
                "percent": percent,
                "message": message,
            })
