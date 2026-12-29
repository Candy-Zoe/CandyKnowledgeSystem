import re
import json
import sqlite3
import time
import os
from datetime import datetime


class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        conn = self.get_connection()
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        cursor = conn.cursor()
        cursor.executescript(SCHEMA)
        try:
            cursor.execute("ALTER TABLE documents ADD COLUMN file_mtime_ns INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:
            pass
        try:
            cursor.execute("ALTER TABLE documents ADD COLUMN deleted_at TEXT")
        except sqlite3.OperationalError:
            pass
        has_default_kb = cursor.execute("SELECT COUNT(*) FROM knowledge_bases WHERE id=1").fetchone()[0]
        if not has_default_kb:
            cursor.execute("INSERT OR IGNORE INTO knowledge_bases (id, name, description) VALUES (1, '默认知识库', '默认知识库')")
        cursor.execute(
            """INSERT OR IGNORE INTO document_knowledge_bases (document_id, kb_id)
               SELECT d.id, d.kb_id
               FROM documents d
               JOIN knowledge_bases k ON d.kb_id=k.id"""
        )
        cursor.execute(
            """INSERT OR IGNORE INTO document_knowledge_bases (document_id, kb_id)
               SELECT d.id, 1
               FROM documents d
               WHERE NOT EXISTS (
                   SELECT 1 FROM document_knowledge_bases dkb WHERE dkb.document_id=d.id
               )"""
        )
        conn.commit()
        conn.close()

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _job_file_metadata(file_path):
        path = os.path.abspath(str(file_path))
        try:
            stat = os.stat(path)
            file_size = stat.st_size
            file_mtime_ns = stat.st_mtime_ns
        except OSError:
            file_size = 0
            file_mtime_ns = 0
        suffix = os.path.splitext(path)[1].lower().lstrip(".")
        return {
            "file_path": path,
            "file_name": os.path.basename(path),
            "file_type": suffix,
            "file_size": file_size,
            "file_mtime_ns": file_mtime_ns,
        }

    def create_ingestion_job(self, file_paths, kb_id=None) -> int:
        unique_files = []
        seen_paths = set()
        for file_path in file_paths or []:
            metadata = self._job_file_metadata(file_path)
            key = os.path.normcase(metadata["file_path"])
            if key in seen_paths:
                continue
            seen_paths.add(key)
            unique_files.append(metadata)

        now = datetime.now().isoformat()
        conn = self.get_connection()
        cursor = conn.execute(
            """INSERT INTO ingestion_jobs
               (kb_id, status, total_items, created_at, updated_at)
               VALUES (?, 'queued', ?, ?, ?)""",
            (kb_id, len(unique_files), now, now),
        )
        job_id = cursor.lastrowid
        conn.executemany(
            """INSERT INTO ingestion_job_items
               (job_id, file_path, file_name, file_type, file_size, file_mtime_ns,
                status, progress, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 'queued', 0, ?, ?)""",
            [
                (
                    job_id,
                    item["file_path"],
                    item["file_name"],
                    item["file_type"],
                    item["file_size"],
                    item["file_mtime_ns"],
                    now,
                    now,
                )
                for item in unique_files
            ],
        )
        conn.commit()
        conn.close()
        return job_id

    def get_ingestion_job(self, job_id) -> dict | None:
        conn = self.get_connection()
        row = conn.execute(
            "SELECT * FROM ingestion_jobs WHERE id=?", (job_id,)
        ).fetchone()
        conn.close()
        return dict(row) if row else None

    def list_ingestion_jobs(self, limit=50, status=None) -> list:
        conn = self.get_connection()
        if status:
            rows = conn.execute(
                """SELECT * FROM ingestion_jobs
                   WHERE status=? ORDER BY created_at DESC, id DESC LIMIT ?""",
                (status, max(1, int(limit))),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT * FROM ingestion_jobs
                   ORDER BY created_at DESC, id DESC LIMIT ?""",
                (max(1, int(limit)),),
            ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def list_ingestion_job_items(self, job_id) -> list:
        conn = self.get_connection()
        rows = conn.execute(
            """SELECT * FROM ingestion_job_items
               WHERE job_id=? ORDER BY id""",
            (job_id,),
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def set_ingestion_job_status(self, job_id, status, error_message=None):
        now = datetime.now().isoformat()
        terminal = status in {"completed", "failed", "cancelled"}
        conn = self.get_connection()
        conn.execute(
            """UPDATE ingestion_jobs
               SET status=?, error_message=?, updated_at=?,
                   started_at=CASE WHEN ?='running' AND started_at IS NULL THEN ? ELSE started_at END,
                   finished_at=CASE WHEN ? THEN ? ELSE finished_at END
               WHERE id=?""",
            (status, error_message, now, status, now, terminal, now if terminal else None, job_id),
        )
        conn.commit()
        conn.close()

    def update_ingestion_job_item(
        self,
        item_id,
        status=None,
        progress=None,
        doc_id=None,
        message=None,
        error_message=None,
        attempt_count=None,
    ):
        now = datetime.now()
        now_iso = now.isoformat()
        updates = []
        values = []
        if status is not None:
            updates.append("status=?")
            values.append(status)
            if status == "processing":
                updates.extend(["started_at=?", "finished_at=NULL", "duration_ms=NULL"])
                values.append(now_iso)
            if status in {"completed", "failed", "skipped", "cancelled"}:
                updates.append("finished_at=?")
                values.append(now_iso)
                conn = self.get_connection()
                started_row = conn.execute(
                    "SELECT started_at FROM ingestion_job_items WHERE id=?", (item_id,)
                ).fetchone()
                if started_row and started_row["started_at"]:
                    try:
                        started_at = datetime.fromisoformat(started_row["started_at"])
                        updates.append("duration_ms=?")
                        values.append(max(0, int((now - started_at).total_seconds() * 1000)))
                    except (TypeError, ValueError):
                        pass
                conn.close()
        if progress is not None:
            updates.append("progress=?")
            values.append(max(0, min(100, int(progress))))
        if doc_id is not None:
            updates.append("doc_id=?")
            values.append(doc_id)
        if message is not None:
            updates.append("message=?")
            values.append(str(message))
        if error_message is not None:
            updates.append("error_message=?")
            values.append(str(error_message))
        if attempt_count is not None:
            updates.append("attempt_count=?")
            values.append(max(0, int(attempt_count)))
        if not updates:
            return
        updates.append("updated_at=?")
        values.append(now_iso)
        values.append(item_id)
        conn = self.get_connection()
        conn.execute(
            f"UPDATE ingestion_job_items SET {', '.join(updates)} WHERE id=?",
            values,
        )
        job_row = conn.execute(
            "SELECT job_id FROM ingestion_job_items WHERE id=?", (item_id,)
        ).fetchone()
        if job_row:
            self._recalculate_ingestion_job(conn, job_row["job_id"])
        conn.commit()
        conn.close()

    @staticmethod
    def _recalculate_ingestion_job(conn, job_id):
        row = conn.execute(
            """SELECT
                   COUNT(*) AS total_items,
                   SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) AS completed_items,
                   SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END) AS failed_items,
                   SUM(CASE WHEN status='skipped' THEN 1 ELSE 0 END) AS skipped_items,
                   SUM(CASE WHEN status='cancelled' THEN 1 ELSE 0 END) AS cancelled_items,
                   MAX(CASE WHEN status='processing' THEN id ELSE NULL END) AS current_item_id
               FROM ingestion_job_items WHERE job_id=?""",
            (job_id,),
        ).fetchone()
        conn.execute(
            """UPDATE ingestion_jobs SET total_items=?, completed_items=?, failed_items=?,
               skipped_items=?, cancelled_items=?, current_item_id=?, updated_at=? WHERE id=?""",
            (
                row["total_items"] or 0,
                row["completed_items"] or 0,
                row["failed_items"] or 0,
                row["skipped_items"] or 0,
                row["cancelled_items"] or 0,
                row["current_item_id"],
                datetime.now().isoformat(),
                job_id,
            ),
        )

    def recover_interrupted_jobs(self) -> int:
        now = datetime.now().isoformat()
        conn = self.get_connection()
        job_rows = conn.execute(
            "SELECT id FROM ingestion_jobs WHERE status='running'"
        ).fetchall()
        for row in job_rows:
            conn.execute(
                """UPDATE ingestion_jobs SET status='interrupted', error_message=?,
                   current_item_id=NULL, updated_at=?, finished_at=? WHERE id=?""",
                ("应用关闭时任务中断", now, now, row["id"]),
            )
            conn.execute(
                """UPDATE ingestion_job_items
                   SET status='queued', progress=0, message=?, updated_at=?
                   WHERE job_id=? AND status='processing'""",
                ("应用上次运行中断，等待继续处理", now, row["id"]),
            )
        conn.commit()
        conn.close()
        return len(job_rows)

    def delete_ingestion_job(self, job_id) -> bool:
        conn = self.get_connection()
        row = conn.execute(
            "SELECT status FROM ingestion_jobs WHERE id=?", (job_id,)
        ).fetchone()
        if not row or row["status"] not in {"completed", "failed", "cancelled"}:
            conn.close()
            return False
        cursor = conn.execute("DELETE FROM ingestion_jobs WHERE id=?", (job_id,))
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    def create_document(
        self,
        filename,
        original_name,
        file_type,
        file_size,
        file_path,
        kb_id=None,
        file_mtime_ns=None,
    ) -> int:
        conn = self.get_connection()
        cursor = conn.cursor()
        if kb_id:
            cursor.execute(
                "INSERT INTO documents (filename, original_name, file_type, file_size, file_path, kb_id, file_mtime_ns) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (filename, original_name, file_type, file_size, file_path, kb_id, file_mtime_ns or 0)
            )
        else:
            cursor.execute(
                "INSERT INTO documents (filename, original_name, file_type, file_size, file_path, file_mtime_ns) VALUES (?, ?, ?, ?, ?, ?)",
                (filename, original_name, file_type, file_size, file_path, file_mtime_ns or 0)
            )
        doc_id = cursor.lastrowid
        target_kb_id = kb_id or 1
        cursor.execute(
            "INSERT OR IGNORE INTO document_knowledge_bases (document_id, kb_id) VALUES (?, ?)",
            (doc_id, target_kb_id),
        )
        conn.commit()
        conn.close()
        return doc_id

    def update_document_status(self, doc_id, status, error_message=None):
        conn = self.get_connection()
        conn.execute(
            "UPDATE documents SET status=?, error_message=?, updated_at=? WHERE id=?",
            (status, error_message, datetime.now().isoformat(), doc_id)
        )
        conn.commit()
        conn.close()

    def update_document_chunks(self, doc_id, total_chunks):
        conn = self.get_connection()
        conn.execute(
            "UPDATE documents SET total_chunks=?, updated_at=? WHERE id=?",
            (total_chunks, datetime.now().isoformat(), doc_id)
        )
        conn.commit()
        conn.close()

    def get_document(self, doc_id) -> dict:
        conn = self.get_connection()
        row = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        document = dict(row) if row else None
        if document:
            self._attach_document_metadata(conn, [document])
        conn.close()
        return document

    @staticmethod
    def _get_document_metadata_map(conn, document_ids):
        if not document_ids:
            return {}
        document_ids = list(document_ids)
        metadata = {
            document_id: {"tags": [], "is_favorite": False, "note": ""}
            for document_id in document_ids
        }
        batch_size = 500
        for start in range(0, len(document_ids), batch_size):
            batch = document_ids[start:start + batch_size]
            placeholders = ",".join("?" for _ in batch)
            for row in conn.execute(
                f"SELECT document_id, tag FROM document_tags WHERE document_id IN ({placeholders}) ORDER BY tag",
                batch,
            ).fetchall():
                metadata[row["document_id"]]["tags"].append(row["tag"])
            for row in conn.execute(
                f"SELECT document_id, note, is_favorite FROM document_annotations WHERE document_id IN ({placeholders})",
                batch,
            ).fetchall():
                metadata[row["document_id"]]["is_favorite"] = bool(row["is_favorite"])
                metadata[row["document_id"]]["note"] = row["note"] or ""
        for values in metadata.values():
            values["tags"] = ", ".join(values["tags"])
        return metadata

    @classmethod
    def _attach_document_metadata(cls, conn, documents):
        """Attach optional tags, favorite state and note without changing documents schema."""
        if not documents:
            return documents
        metadata = cls._get_document_metadata_map(conn, [document["id"] for document in documents])
        for document in documents:
            document.update(metadata.get(document["id"], {"tags": "", "is_favorite": False, "note": ""}))
        return documents

    def set_document_tags(self, doc_id, tags) -> list:
        normalized = sorted({str(tag).strip() for tag in (tags or []) if str(tag).strip()})
        conn = self.get_connection()
        conn.execute("DELETE FROM document_tags WHERE document_id=?", (doc_id,))
        conn.executemany(
            "INSERT INTO document_tags (document_id, tag) VALUES (?, ?)",
            [(doc_id, tag) for tag in normalized],
        )
        conn.commit()
        conn.close()
        return normalized

    def get_document_annotations(self, doc_id) -> dict:
        conn = self.get_connection()
        tags = [
            row["tag"] for row in conn.execute(
                "SELECT tag FROM document_tags WHERE document_id=? ORDER BY tag", (doc_id,)
            ).fetchall()
        ]
        row = conn.execute(
            "SELECT note, is_favorite FROM document_annotations WHERE document_id=?", (doc_id,)
        ).fetchone()
        conn.close()
        return {
            "tags": tags,
            "is_favorite": bool(row["is_favorite"]) if row else False,
            "note": row["note"] if row and row["note"] else "",
        }

    def set_document_favorite(self, doc_id, favorite) -> bool:
        conn = self.get_connection()
        conn.execute(
            """INSERT INTO document_annotations (document_id, is_favorite, note, updated_at)
               VALUES (?, ?, '', ?)
               ON CONFLICT(document_id) DO UPDATE SET is_favorite=excluded.is_favorite, updated_at=excluded.updated_at""",
            (doc_id, 1 if favorite else 0, datetime.now().isoformat()),
        )
        conn.commit()
        conn.close()
        return bool(favorite)

    def set_document_note(self, doc_id, note) -> str:
        normalized = str(note or "").strip()
        conn = self.get_connection()
        conn.execute(
            """INSERT INTO document_annotations (document_id, is_favorite, note, updated_at)
               VALUES (?, 0, ?, ?)
               ON CONFLICT(document_id) DO UPDATE SET note=excluded.note, updated_at=excluded.updated_at""",
            (doc_id, normalized, datetime.now().isoformat()),
        )
        conn.commit()
        conn.close()
        return normalized

    def create_card_folder(self, name, parent_id=None) -> int:
        normalized = str(name or "").strip()
        if not normalized:
            raise ValueError("专题目录名称不能为空")
        conn = self.get_connection()
        row = conn.execute(
            "SELECT id FROM card_folders WHERE name=? AND COALESCE(parent_id, 0)=COALESCE(?, 0)",
            (normalized, parent_id),
        ).fetchone()
        if row:
            conn.close()
            return row["id"]
        cursor = conn.execute(
            "INSERT INTO card_folders (name, parent_id, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (normalized, parent_id, datetime.now().isoformat(), datetime.now().isoformat()),
        )
        folder_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return folder_id

    def list_card_folders(self) -> list:
        conn = self.get_connection()
        rows = conn.execute(
            """SELECT f.*, COUNT(c.id) AS card_count
               FROM card_folders f
               LEFT JOIN knowledge_cards c ON c.folder_id=f.id
               GROUP BY f.id
               ORDER BY f.name COLLATE NOCASE, f.id"""
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def delete_card_folder(self, folder_id) -> bool:
        conn = self.get_connection()
        conn.execute("UPDATE knowledge_cards SET folder_id=NULL, updated_at=? WHERE folder_id=?", (datetime.now().isoformat(), folder_id))
        cursor = conn.execute("DELETE FROM card_folders WHERE id=?", (folder_id,))
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    @staticmethod
    def _normalize_card_title(title):
        normalized = str(title or "").strip()
        if not normalized:
            raise ValueError("知识卡片标题不能为空")
        return normalized

    def create_knowledge_card(
        self,
        title,
        highlight="",
        conclusion="",
        notes="",
        folder_id=None,
        is_favorite=False,
        source=None,
    ) -> int:
        normalized_title = self._normalize_card_title(title)
        now = datetime.now().isoformat()
        conn = self.get_connection()
        cursor = conn.execute(
            """INSERT INTO knowledge_cards
               (folder_id, title, highlight, conclusion, notes, is_favorite, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                folder_id,
                normalized_title,
                str(highlight or "").strip(),
                str(conclusion or "").strip(),
                str(notes or "").strip(),
                1 if is_favorite else 0,
                now,
                now,
            ),
        )
        card_id = cursor.lastrowid
        if source:
            conn.execute(
                """INSERT INTO knowledge_card_sources
                   (card_id, document_id, chunk_id, source_name, source_path, page_number, chunk_index, excerpt, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    card_id,
                    source.get("document_id"),
                    source.get("chunk_id", source.get("id")),
                    source.get("source_name", source.get("original_name", "")),
                    source.get("source_path", source.get("file_path", "")),
                    source.get("page_number"),
                    source.get("chunk_index"),
                    source.get("excerpt", source.get("snippet", source.get("content", ""))),
                    now,
                ),
            )
        conn.commit()
        conn.close()
        return card_id

    def get_knowledge_card(self, card_id) -> dict | None:
        conn = self.get_connection()
        row = conn.execute(
            """SELECT c.*, f.name AS folder_name
               FROM knowledge_cards c
               LEFT JOIN card_folders f ON f.id=c.folder_id
               WHERE c.id=?""",
            (card_id,),
        ).fetchone()
        if not row:
            conn.close()
            return None
        card = dict(row)
        card["is_favorite"] = bool(card.get("is_favorite"))
        card["sources"] = [dict(source) for source in conn.execute(
            "SELECT * FROM knowledge_card_sources WHERE card_id=? ORDER BY id", (card_id,)
        ).fetchall()]
        card["related_cards"] = [dict(related) for related in conn.execute(
            """SELECT c.id, c.title, r.relation_type
               FROM knowledge_card_relations r
               JOIN knowledge_cards c ON c.id=CASE WHEN r.card_id=? THEN r.related_card_id ELSE r.card_id END
               WHERE r.card_id=? OR r.related_card_id=?
               ORDER BY c.title COLLATE NOCASE, c.id""",
            (card_id, card_id, card_id),
        ).fetchall()]
        conn.close()
        return card

    def list_knowledge_cards(self, keyword=None, folder_id=None, favorite_only=False) -> list:
        conn = self.get_connection()
        where = []
        params = []
        normalized_keyword = str(keyword or "").strip()
        if normalized_keyword:
            like = f"%{normalized_keyword}%"
            where.append("(c.title LIKE ? COLLATE NOCASE OR c.highlight LIKE ? COLLATE NOCASE OR c.conclusion LIKE ? COLLATE NOCASE OR c.notes LIKE ? COLLATE NOCASE)")
            params.extend([like, like, like, like])
        if folder_id is not None:
            where.append("c.folder_id=?")
            params.append(folder_id)
        if favorite_only:
            where.append("c.is_favorite=1")
        condition = f"WHERE {' AND '.join(where)}" if where else ""
        rows = conn.execute(
            f"""SELECT c.*, f.name AS folder_name,
                       (SELECT COUNT(*) FROM knowledge_card_sources s WHERE s.card_id=c.id) AS source_count,
                       (SELECT COUNT(*) FROM knowledge_card_relations r WHERE r.card_id=c.id OR r.related_card_id=c.id) AS relation_count
                FROM knowledge_cards c
                LEFT JOIN card_folders f ON f.id=c.folder_id
                {condition}
                ORDER BY c.updated_at DESC, c.id DESC""",
            params,
        ).fetchall()
        conn.close()
        result = [dict(row) for row in rows]
        for item in result:
            item["is_favorite"] = bool(item.get("is_favorite"))
        return result

    def update_knowledge_card(self, card_id, **fields) -> dict | None:
        allowed = {"title", "highlight", "conclusion", "notes", "folder_id", "is_favorite"}
        updates = []
        values = []
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key == "title":
                value = self._normalize_card_title(value)
            if key in {"highlight", "conclusion", "notes"}:
                value = str(value or "").strip()
            if key == "is_favorite":
                value = 1 if value else 0
            updates.append(f"{key}=?")
            values.append(value)
        if not updates:
            return self.get_knowledge_card(card_id)
        updates.append("updated_at=?")
        values.extend([datetime.now().isoformat(), card_id])
        conn = self.get_connection()
        conn.execute(f"UPDATE knowledge_cards SET {', '.join(updates)} WHERE id=?", values)
        conn.commit()
        conn.close()
        return self.get_knowledge_card(card_id)

    def delete_knowledge_card(self, card_id) -> bool:
        conn = self.get_connection()
        cursor = conn.execute("DELETE FROM knowledge_cards WHERE id=?", (card_id,))
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    def add_card_relation(self, card_id, related_card_id, relation_type="related") -> bool:
        if card_id == related_card_id:
            raise ValueError("知识卡片不能与自身建立关联")
        first, second = sorted((int(card_id), int(related_card_id)))
        conn = self.get_connection()
        if not conn.execute("SELECT 1 FROM knowledge_cards WHERE id IN (?, ?)", (first, second)).fetchall() or conn.execute(
            "SELECT COUNT(*) AS count FROM knowledge_cards WHERE id IN (?, ?)", (first, second)
        ).fetchone()["count"] != 2:
            conn.close()
            raise ValueError("关联卡片不存在")
        conn.execute(
            "INSERT OR IGNORE INTO knowledge_card_relations (card_id, related_card_id, relation_type, created_at) VALUES (?, ?, ?, ?)",
            (first, second, str(relation_type or "related").strip() or "related", datetime.now().isoformat()),
        )
        conn.commit()
        conn.close()
        return True

    def remove_card_relation(self, card_id, related_card_id) -> bool:
        first, second = sorted((int(card_id), int(related_card_id)))
        conn = self.get_connection()
        cursor = conn.execute(
            "DELETE FROM knowledge_card_relations WHERE card_id=? AND related_card_id=?", (first, second)
        )
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    @staticmethod
    def _serialize_search_criteria(criteria) -> str:
        return json.dumps(criteria if isinstance(criteria, dict) else {}, ensure_ascii=False, sort_keys=True)

    @staticmethod
    def _deserialize_search_criteria(criteria_json) -> dict:
        try:
            criteria = json.loads(criteria_json or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            return {}
        return criteria if isinstance(criteria, dict) else {}

    def record_search_history(self, criteria: dict, max_items: int = 20) -> dict:
        criteria_json = self._serialize_search_criteria(criteria)
        now = datetime.now().isoformat()
        keep_count = max(1, int(max_items or 20))
        conn = self.get_connection()
        conn.execute(
            """INSERT INTO search_history (criteria_json, last_used_at)
               VALUES (?, ?)
               ON CONFLICT(criteria_json) DO UPDATE SET last_used_at=excluded.last_used_at""",
            (criteria_json, now),
        )
        conn.execute(
            """DELETE FROM search_history
               WHERE id NOT IN (
                   SELECT id FROM search_history
                   ORDER BY last_used_at DESC, id DESC
                   LIMIT ?
               )""",
            (keep_count,),
        )
        row = conn.execute(
            "SELECT id, criteria_json, last_used_at FROM search_history WHERE criteria_json=?",
            (criteria_json,),
        ).fetchone()
        conn.commit()
        conn.close()
        return {
            "id": row["id"],
            "criteria": self._deserialize_search_criteria(row["criteria_json"]),
            "last_used_at": row["last_used_at"],
        }

    def list_search_history(self, limit: int = 20) -> list:
        keep_count = max(1, int(limit or 20))
        conn = self.get_connection()
        rows = conn.execute(
            """SELECT id, criteria_json, last_used_at
               FROM search_history
               ORDER BY last_used_at DESC, id DESC
               LIMIT ?""",
            (keep_count,),
        ).fetchall()
        conn.close()
        return [
            {
                "id": row["id"],
                "criteria": self._deserialize_search_criteria(row["criteria_json"]),
                "last_used_at": row["last_used_at"],
            }
            for row in rows
        ]

    def clear_search_history(self) -> None:
        conn = self.get_connection()
        conn.execute("DELETE FROM search_history")
        conn.commit()
        conn.close()

    def create_saved_search(self, name: str, criteria: dict) -> int:
        normalized_name = str(name or "").strip()
        if not normalized_name:
            raise ValueError("保存搜索名称不能为空")
        criteria_json = self._serialize_search_criteria(criteria)
        now = datetime.now().isoformat()
        conn = self.get_connection()
        cursor = conn.execute(
            """INSERT INTO saved_searches (name, criteria_json, created_at, updated_at)
               VALUES (?, ?, ?, ?)""",
            (normalized_name, criteria_json, now, now),
        )
        saved_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return saved_id

    def list_saved_searches(self) -> list:
        conn = self.get_connection()
        rows = conn.execute(
            """SELECT id, name, criteria_json, created_at, updated_at
               FROM saved_searches
               ORDER BY updated_at DESC, id DESC"""
        ).fetchall()
        conn.close()
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "criteria": self._deserialize_search_criteria(row["criteria_json"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in rows
        ]

    def update_saved_search(self, saved_id: int, name: str, criteria: dict) -> bool:
        normalized_name = str(name or "").strip()
        if not normalized_name:
            raise ValueError("保存搜索名称不能为空")
        now = datetime.now().isoformat()
        conn = self.get_connection()
        cursor = conn.execute(
            """UPDATE saved_searches
               SET name=?, criteria_json=?, updated_at=?
               WHERE id=?""",
            (normalized_name, self._serialize_search_criteria(criteria), now, saved_id),
        )
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    def delete_saved_search(self, saved_id: int) -> bool:
        conn = self.get_connection()
        cursor = conn.execute("DELETE FROM saved_searches WHERE id=?", (saved_id,))
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    def find_completed_document(self, file_path, file_size, file_mtime_ns=None) -> dict | None:
        """Find an already completed import with matching source metadata."""
        conn = self.get_connection()
        row = conn.execute(
            """SELECT * FROM documents
               WHERE file_path=? AND file_size=? AND status='completed'
               ORDER BY id DESC LIMIT 1""",
            (str(file_path), file_size),
        ).fetchone()
        conn.close()
        if row and file_mtime_ns not in (None, 0):
            stored_mtime = row["file_mtime_ns"] or 0
            if not stored_mtime or stored_mtime != file_mtime_ns:
                return None
        return dict(row) if row else None

    def update_document_file_info(self, doc_id, file_size, file_type=None, file_mtime_ns=None):
        conn = self.get_connection()
        if file_type:
            conn.execute(
                "UPDATE documents SET file_size=?, file_type=?, file_mtime_ns=?, updated_at=? WHERE id=?",
                (file_size, file_type, file_mtime_ns or 0, datetime.now().isoformat(), doc_id),
            )
        else:
            conn.execute(
                "UPDATE documents SET file_size=?, file_mtime_ns=?, updated_at=? WHERE id=?",
                (file_size, file_mtime_ns or 0, datetime.now().isoformat(), doc_id),
            )
        conn.commit()
        conn.close()
        return True

    def find_duplicate_documents(self, doc_id) -> list:
        """Return other documents with the same source path and file size."""
        conn = self.get_connection()
        source = conn.execute(
            "SELECT file_path, file_size FROM documents WHERE id=?", (doc_id,)
        ).fetchone()
        if not source:
            conn.close()
            return []
        rows = conn.execute(
            """SELECT * FROM documents
               WHERE file_path=? AND file_size=? AND id<>? AND deleted_at IS NULL
               ORDER BY created_at DESC, id DESC""",
            (source["file_path"], source["file_size"], doc_id),
        ).fetchall()
        documents = [dict(row) for row in rows]
        self._attach_document_metadata(conn, documents)
        conn.close()
        return documents

    def list_documents(
        self,
        status=None,
        kb_id=None,
        keyword=None,
        tag=None,
        file_type=None,
        favorite_only=False,
        limit=None,
        offset=0,
        include_deleted=False,
    ) -> list:
        return self._list_documents(
            status=status,
            kb_id=kb_id,
            keyword=keyword,
            tag=tag,
            file_type=file_type,
            favorite_only=favorite_only,
            limit=limit,
            offset=offset,
            include_deleted=include_deleted,
        )

    def _list_documents(
        self,
        status=None,
        kb_id=None,
        keyword=None,
        tag=None,
        file_type=None,
        favorite_only=False,
        limit=None,
        offset=0,
        include_deleted=False,
    ) -> list:
        conn = self.get_connection()
        where_parts = []
        params = []
        where_parts.append("d.deleted_at IS NOT NULL" if include_deleted else "d.deleted_at IS NULL")
        if status == "empty":
            where_parts.append("d.status='completed' AND COALESCE(d.total_chunks, 0)=0")
        elif status:
            where_parts.append("d.status=?")
            params.append(status)
        if kb_id:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_knowledge_bases selected "
                "WHERE selected.document_id=d.id AND selected.kb_id=?)"
            )
            params.append(kb_id)
        normalized_keyword = str(keyword or "").strip()
        if normalized_keyword:
            where_parts.append("d.original_name LIKE ? COLLATE NOCASE")
            params.append(f"%{normalized_keyword}%")
        normalized_tag = str(tag or "").strip()
        if normalized_tag:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_tags filtered_tags "
                "WHERE filtered_tags.document_id=d.id AND filtered_tags.tag=?)"
            )
            params.append(normalized_tag)
        if isinstance(file_type, str):
            file_types = [file_type]
        else:
            file_types = file_type or []
        normalized_types = [
            str(value).strip().lower().lstrip(".")
            for value in file_types
            if str(value).strip()
        ]
        if normalized_types:
            placeholders = ", ".join("?" for _ in normalized_types)
            where_parts.append(
                f"LOWER(LTRIM(d.file_type, '.')) IN ({placeholders})"
            )
            params.extend(normalized_types)
        if favorite_only:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_annotations filtered_annotations "
                "WHERE filtered_annotations.document_id=d.id "
                "AND filtered_annotations.is_favorite=1)"
            )
        where = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
        rows = conn.execute(
            f"""SELECT d.*,
                       GROUP_CONCAT(k.id) AS kb_ids,
                       GROUP_CONCAT(k.name, ', ') AS kb_names
                FROM documents d
                LEFT JOIN document_knowledge_bases dkb ON d.id=dkb.document_id
                LEFT JOIN knowledge_bases k ON dkb.kb_id=k.id
                {where}
                GROUP BY d.id
                ORDER BY d.created_at DESC, d.id DESC"""
                + self._pagination_sql(limit, offset),
            params + self._pagination_params(limit, offset),
        ).fetchall()
        documents = [dict(r) for r in rows]
        self._attach_document_metadata(conn, documents)
        conn.close()
        return documents

    def list_documents_by_knowledge_base(self, kb_id: int, **filters) -> list:
        return self._list_documents(kb_id=kb_id, **filters)

    def list_deleted_documents(self, **filters) -> list:
        filters["include_deleted"] = True
        return self._list_documents(**filters)

    @staticmethod
    def _pagination_sql(limit, offset) -> str:
        if limit is None and not offset:
            return ""
        return " LIMIT ? OFFSET ?"

    @staticmethod
    def _pagination_params(limit, offset) -> list:
        try:
            normalized_offset = max(0, int(offset or 0))
        except (TypeError, ValueError):
            normalized_offset = 0
        if limit is None and not normalized_offset:
            return []
        if limit is None:
            return [-1, normalized_offset]
        try:
            normalized_limit = max(0, int(limit))
        except (TypeError, ValueError):
            normalized_limit = 500
        return [normalized_limit, normalized_offset]

    def list_file_types(self, kb_id=None) -> list:
        """返回当前知识库中已出现的文件类型。"""
        conn = self.get_connection()
        params = []
        where = ""
        if kb_id:
            where = (
                "WHERE d.deleted_at IS NULL AND EXISTS (SELECT 1 FROM document_knowledge_bases dkb "
                "WHERE dkb.document_id=d.id AND dkb.kb_id=?)"
            )
            params.append(kb_id)
        else:
            where = "WHERE d.deleted_at IS NULL"
        rows = conn.execute(
            f"""SELECT DISTINCT LOWER(LTRIM(d.file_type, '.')) AS file_type
                FROM documents d
                {where}
                ORDER BY file_type""",
            params,
        ).fetchall()
        conn.close()
        return [row["file_type"] for row in rows if row["file_type"]]

    def delete_document_chunks(self, doc_id) -> bool:
        """删除文档的所有分块（保留文档记录本身）"""
        conn = self.get_connection()
        conn.execute("UPDATE knowledge_card_sources SET chunk_id=NULL WHERE document_id=?", (doc_id,))
        conn.execute("DELETE FROM chunks WHERE document_id=?", (doc_id,))
        conn.commit()
        conn.close()
        return True

    def delete_document(self, doc_id) -> bool:
        conn = self.get_connection()
        exists = conn.execute("SELECT 1 FROM documents WHERE id=?", (doc_id,)).fetchone()
        if not exists:
            conn.close()
            return False
        conn.execute(
            "UPDATE knowledge_card_sources SET document_id=NULL, chunk_id=NULL WHERE document_id=?",
            (doc_id,),
        )
        conn.execute("DELETE FROM document_knowledge_bases WHERE document_id=?", (doc_id,))
        conn.execute("DELETE FROM chunks WHERE document_id=?", (doc_id,))
        cursor = conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    def soft_delete_document(self, doc_id) -> bool:
        conn = self.get_connection()
        cursor = conn.execute(
            "UPDATE documents SET deleted_at=? WHERE id=? AND deleted_at IS NULL",
            (datetime.now().isoformat(), doc_id),
        )
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    def restore_document(self, doc_id) -> bool:
        conn = self.get_connection()
        cursor = conn.execute(
            "UPDATE documents SET deleted_at=NULL WHERE id=? AND deleted_at IS NOT NULL",
            (doc_id,),
        )
        conn.commit()
        conn.close()
        return cursor.rowcount > 0

    @staticmethod
    def _normalize_batch_document_ids(document_ids):
        normalized = []
        seen = set()
        for document_id in document_ids or []:
            try:
                value = int(document_id)
            except (TypeError, ValueError):
                continue
            if value not in seen:
                normalized.append(value)
                seen.add(value)
        return normalized

    @classmethod
    def _batch_result(cls, document_ids):
        return {
            "requested": len(document_ids),
            "succeeded": 0,
            "skipped": 0,
            "failed": 0,
            "errors": [],
        }

    def _run_document_batch(self, document_ids, handler):
        normalized_ids = self._normalize_batch_document_ids(document_ids)
        result = self._batch_result(normalized_ids)
        if not normalized_ids:
            return result
        conn = self.get_connection()
        try:
            conn.execute("BEGIN")
            for doc_id in normalized_ids:
                row = conn.execute(
                    "SELECT id, deleted_at FROM documents WHERE id=?", (doc_id,)
                ).fetchone()
                if not row:
                    result["skipped"] += 1
                    continue
                outcome = handler(conn, row)
                if outcome == "skipped":
                    result["skipped"] += 1
                else:
                    result["succeeded"] += 1
            conn.commit()
        except Exception as exc:
            conn.rollback()
            result["succeeded"] = 0
            result["skipped"] = 0
            result["failed"] = result["requested"]
            result["errors"] = [str(exc)]
        finally:
            conn.close()
        return result

    @staticmethod
    def _sync_primary_knowledge_base(conn, doc_id):
        remaining = conn.execute(
            "SELECT kb_id FROM document_knowledge_bases WHERE document_id=? ORDER BY kb_id LIMIT 1",
            (doc_id,),
        ).fetchone()
        conn.execute(
            "UPDATE documents SET kb_id=? WHERE id=?",
            (remaining["kb_id"] if remaining else None, doc_id),
        )

    @staticmethod
    def _ensure_knowledge_base_exists(conn, kb_id):
        if not conn.execute("SELECT 1 FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone():
            raise ValueError("目标知识库不存在")

    def batch_soft_delete_documents(self, document_ids) -> dict:
        def soft_delete(conn, row):
            if row["deleted_at"] is not None:
                return "skipped"
            conn.execute(
                "UPDATE documents SET deleted_at=?, updated_at=? WHERE id=?",
                (datetime.now().isoformat(), datetime.now().isoformat(), row["id"]),
            )
            return "succeeded"

        return self._run_document_batch(document_ids, soft_delete)

    def batch_restore_documents(self, document_ids) -> dict:
        def restore(conn, row):
            if row["deleted_at"] is None:
                return "skipped"
            conn.execute(
                "UPDATE documents SET deleted_at=NULL, updated_at=? WHERE id=?",
                (datetime.now().isoformat(), row["id"]),
            )
            return "succeeded"

        return self._run_document_batch(document_ids, restore)

    def batch_purge_documents(self, document_ids) -> dict:
        def purge(conn, row):
            doc_id = row["id"]
            conn.execute(
                "UPDATE knowledge_card_sources SET document_id=NULL, chunk_id=NULL WHERE document_id=?",
                (doc_id,),
            )
            conn.execute("DELETE FROM document_knowledge_bases WHERE document_id=?", (doc_id,))
            conn.execute("DELETE FROM chunks WHERE document_id=?", (doc_id,))
            conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
            return "succeeded"

        return self._run_document_batch(document_ids, purge)

    def batch_add_documents_to_knowledge_base(self, document_ids, kb_id) -> dict:
        def add(conn, row):
            self._ensure_knowledge_base_exists(conn, kb_id)
            existing = conn.execute(
                "SELECT 1 FROM document_knowledge_bases WHERE document_id=? AND kb_id=?",
                (row["id"], kb_id),
            ).fetchone()
            if existing:
                return "skipped"
            conn.execute(
                "INSERT INTO document_knowledge_bases (document_id, kb_id) VALUES (?, ?)",
                (row["id"], kb_id),
            )
            return "succeeded"

        return self._run_document_batch(document_ids, add)

    def batch_remove_documents_from_knowledge_base(self, document_ids, kb_id) -> dict:
        def remove(conn, row):
            self._ensure_knowledge_base_exists(conn, kb_id)
            cursor = conn.execute(
                "DELETE FROM document_knowledge_bases WHERE document_id=? AND kb_id=?",
                (row["id"], kb_id),
            )
            if cursor.rowcount == 0:
                return "skipped"
            self._sync_primary_knowledge_base(conn, row["id"])
            return "succeeded"

        return self._run_document_batch(document_ids, remove)

    def batch_move_documents_to_knowledge_base(self, document_ids, kb_id) -> dict:
        def move(conn, row):
            self._ensure_knowledge_base_exists(conn, kb_id)
            current = conn.execute(
                "SELECT kb_id FROM document_knowledge_bases WHERE document_id=? ORDER BY kb_id",
                (row["id"],),
            ).fetchall()
            if len(current) == 1 and current[0]["kb_id"] == kb_id:
                return "skipped"
            conn.execute("DELETE FROM document_knowledge_bases WHERE document_id=?", (row["id"],))
            conn.execute(
                "INSERT INTO document_knowledge_bases (document_id, kb_id) VALUES (?, ?)",
                (row["id"], kb_id),
            )
            conn.execute("UPDATE documents SET kb_id=?, updated_at=? WHERE id=?", (kb_id, datetime.now().isoformat(), row["id"]))
            return "succeeded"

        return self._run_document_batch(document_ids, move)

    def batch_set_document_favorite(self, document_ids, favorite) -> dict:
        def set_favorite(conn, row):
            now = datetime.now().isoformat()
            conn.execute(
                """INSERT INTO document_annotations (document_id, is_favorite, note, updated_at)
                   VALUES (?, ?, '', ?)
                   ON CONFLICT(document_id) DO UPDATE SET is_favorite=excluded.is_favorite, updated_at=excluded.updated_at""",
                (row["id"], 1 if favorite else 0, now),
            )
            return "succeeded"

        return self._run_document_batch(document_ids, set_favorite)

    def batch_set_document_tags(self, document_ids, tags) -> dict:
        normalized = sorted({str(tag).strip() for tag in (tags or []) if str(tag).strip()})

        def set_tags(conn, row):
            doc_id = row["id"]
            conn.execute("DELETE FROM document_tags WHERE document_id=?", (doc_id,))
            conn.executemany(
                "INSERT INTO document_tags (document_id, tag) VALUES (?, ?)",
                [(doc_id, tag) for tag in normalized],
            )
            return "succeeded"

        return self._run_document_batch(document_ids, set_tags)

    def create_chunks(self, document_id, chunks: list) -> list:
        if not chunks:
            return []
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.executemany(
            "INSERT INTO chunks (document_id, chunk_index, content, token_count) VALUES (?, ?, ?, ?)",
            [
                (document_id, chunk["chunk_index"], chunk["content"], chunk.get("token_count", 0))
                for chunk in chunks
            ],
        )
        conn.commit()
        rows = conn.execute(
            "SELECT id FROM chunks WHERE document_id=? ORDER BY chunk_index",
            (document_id,),
        ).fetchall()
        conn.close()
        return [row["id"] for row in rows]

    def get_chunks_by_document(self, doc_id) -> list:
        conn = self.get_connection()
        rows = conn.execute("SELECT * FROM chunks WHERE document_id=? ORDER BY chunk_index", (doc_id,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def search_content(
        self,
        keywords: str,
        kb_id=None,
        match_mode="all",
        limit=500,
        file_types=None,
        offset=0,
        sort_by="relevance",
        tag=None,
        favorite_only=False,
    ) -> list:
        """按一个或多个关键词检索知识库分块。

        Args:
            keywords: 用户输入的关键词，支持空格、逗号、分号分隔。
            kb_id: 限定知识库ID，None 表示全部知识库。
            match_mode: all=所有关键词都出现，any=任一关键词出现。
            limit: 最大返回条数。
            file_types: 限定文件类型，例如 ["pdf", "md"]；None 表示全部类型。
            offset: 跳过已返回的结果数量，用于分页。
            sort_by: relevance=相关度优先，filename=文件名优先。
            tag: 精确匹配的文档标签，None 表示不筛选。
            favorite_only: 只返回已收藏文档。
        """
        terms = self._normalize_search_terms(keywords)
        if not terms:
            return []

        try:
            limit = max(1, min(int(limit), 5000))
        except (TypeError, ValueError):
            limit = 500
        try:
            offset = max(0, int(offset))
        except (TypeError, ValueError):
            offset = 0
        sort_by = "filename" if str(sort_by).lower() == "filename" else "relevance"
        normalized_tag = str(tag or "").strip()

        if isinstance(file_types, str):
            file_types = [file_types]
        normalized_types = [
            str(file_type).strip().lower().lstrip(".")
            for file_type in (file_types or [])
            if str(file_type).strip()
        ]
        match_operator = " AND " if match_mode == "all" else " OR "

        conn = self.get_connection()
        rows = []
        params = []
        term_clauses = []
        for term in terms:
            term_clauses.append(
                "("
                "c.content LIKE ? COLLATE NOCASE "
                "OR d.original_name LIKE ? COLLATE NOCASE "
                "OR c.id IN (SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ?)"
                ")"
            )
            like_term = f"%{term}%"
            params.extend([like_term, like_term, self._escape_fts_term(term)])

        where_parts = ["d.deleted_at IS NULL", f"({match_operator.join(term_clauses)})"]
        if kb_id:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_knowledge_bases dkb "
                "WHERE dkb.document_id=d.id AND dkb.kb_id=?)"
            )
            params.append(kb_id)
        if normalized_types:
            placeholders = ", ".join("?" for _ in normalized_types)
            where_parts.append(f"LOWER(LTRIM(d.file_type, '.')) IN ({placeholders})")
            params.extend(normalized_types)
        if normalized_tag:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_tags dt "
                "WHERE dt.document_id=d.id AND dt.tag=?)"
            )
            params.append(normalized_tag)
        if favorite_only:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_annotations da "
                "WHERE da.document_id=d.id AND da.is_favorite=1)"
            )

        # 先取一个有限候选集，再在 Python 中计算可解释的相关度。
        # 这样可以兼顾 FTS5 的速度和 LIKE 对中文/子串的覆盖能力。
        candidate_limit = min(max((offset + limit) * 5, limit), 5000)
        params.append(candidate_limit)
        try:
            rows = conn.execute(
                f"""SELECT c.*, d.original_name, d.file_type, d.file_path, d.kb_id, d.total_chunks,
                           d.status, d.created_at
                    FROM chunks c
                    JOIN documents d ON c.document_id=d.id
                    WHERE {' AND '.join(where_parts)}
                    ORDER BY c.id DESC
                    LIMIT ?""",
                params,
            ).fetchall()
        except Exception:
            rows = []
        metadata = self._get_document_metadata_map(
            conn, sorted({row["document_id"] for row in rows})
        )
        conn.close()

        result = []
        for r in rows:
            item = dict(r)
            item.update(metadata.get(item["document_id"], {"tags": "", "is_favorite": False, "note": ""}))
            item["matched_terms"] = [
                term for term in terms
                if term.lower() in (item.get("content") or "").lower()
                or term.lower() in (item.get("original_name") or "").lower()
            ]
            item["match_sources"] = self._match_sources(item, terms)
            item["page_number"] = self._infer_page_number(item.get("content", ""))
            item["snippet"] = self._make_snippet(item["content"], terms)
            if "filename" in item["match_sources"] and "content" not in item["match_sources"]:
                item["snippet"] = (
                    f"文件名命中：{item.get('original_name', '')}；"
                    f"{item['snippet']}"
                )
            item["relevance_score"] = self._calculate_relevance(item, terms)
            result.append(item)

        if sort_by == "filename":
            result.sort(
                key=lambda item: (
                    (item.get("original_name") or "").lower(),
                    -item["relevance_score"],
                    item.get("chunk_index", 0),
                )
            )
        else:
            result.sort(
                key=lambda item: (
                    -item["relevance_score"],
                    (item.get("original_name") or "").lower(),
                    item.get("chunk_index", 0),
                )
            )
        return result[offset:offset + limit]

    def search_documents_with_meta(
        self,
        keywords: str,
        kb_id=None,
        match_mode="all",
        limit=500,
        file_types=None,
        offset=0,
        sort_by="relevance",
        tag=None,
        favorite_only=False,
        max_scan_documents=50000,
    ) -> dict:
        """按文档聚合检索结果，并返回扫描和分页诊断信息。"""
        started_at = time.perf_counter()
        terms = self._normalize_search_terms(keywords)
        if not terms:
            return {
                "results": [],
                "total": 0,
                "has_more": False,
                "scanned_documents": 0,
                "duration_ms": 0.0,
                "truncated": False,
            }

        try:
            limit = max(1, min(int(limit), 5000))
        except (TypeError, ValueError):
            limit = 500
        try:
            offset = max(0, int(offset))
        except (TypeError, ValueError):
            offset = 0
        try:
            max_scan_documents = max(1, min(int(max_scan_documents), 50000))
        except (TypeError, ValueError):
            max_scan_documents = 50000
        sort_by = "filename" if str(sort_by).lower() == "filename" else "relevance"
        normalized_tag = str(tag or "").strip()

        if isinstance(file_types, str):
            file_types = [file_types]
        normalized_types = [
            str(file_type).strip().lower().lstrip(".")
            for file_type in (file_types or [])
            if str(file_type).strip()
        ]
        match_operator = " AND " if match_mode == "all" else " OR "

        conn = self.get_connection()
        params = []
        term_clauses = []
        for term in terms:
            term_clauses.append(
                "("
                "COALESCE(c.content, '') LIKE ? COLLATE NOCASE "
                "OR d.original_name LIKE ? COLLATE NOCASE "
                "OR c.id IN (SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ?)"
                ")"
            )
            like_term = f"%{term}%"
            params.extend([like_term, like_term, self._escape_fts_term(term)])

        where_parts = ["d.deleted_at IS NULL", f"({match_operator.join(term_clauses)})"]
        if kb_id:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_knowledge_bases dkb "
                "WHERE dkb.document_id=d.id AND dkb.kb_id=?)"
            )
            params.append(kb_id)
        if normalized_types:
            placeholders = ", ".join("?" for _ in normalized_types)
            where_parts.append(f"LOWER(LTRIM(d.file_type, '.')) IN ({placeholders})")
            params.extend(normalized_types)
        if normalized_tag:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_tags dt "
                "WHERE dt.document_id=d.id AND dt.tag=?)"
            )
            params.append(normalized_tag)
        if favorite_only:
            where_parts.append(
                "EXISTS (SELECT 1 FROM document_annotations da "
                "WHERE da.document_id=d.id AND da.is_favorite=1)"
            )

        base_params = list(params)
        rows = []
        scanned_documents = 0
        truncated = False
        try:
            last_document_id = None
            while scanned_documents < max_scan_documents:
                batch_limit = min(500, max_scan_documents - scanned_documents)
                cursor_clause = ""
                cursor_params = []
                if last_document_id is not None:
                    cursor_clause = " AND d.id < ?"
                    cursor_params.append(last_document_id)
                document_rows = conn.execute(
                    f"""SELECT DISTINCT d.id
                        FROM documents d
                        LEFT JOIN chunks c ON c.document_id=d.id
                        WHERE {' AND '.join(where_parts)}{cursor_clause}
                        ORDER BY d.id DESC
                        LIMIT ?""",
                    base_params + cursor_params + [batch_limit],
                ).fetchall()
                candidate_document_ids = [row["id"] for row in document_rows]
                if not candidate_document_ids:
                    break
                scanned_documents += len(candidate_document_ids)
                last_document_id = candidate_document_ids[-1]
                placeholders = ",".join("?" for _ in candidate_document_ids)
                rows.extend(conn.execute(
                    f"""SELECT c.*, d.id AS joined_document_id,
                               d.original_name, d.file_type, d.file_path, d.kb_id, d.total_chunks,
                               d.status, d.created_at
                        FROM documents d
                        LEFT JOIN chunks c ON c.document_id=d.id
                        WHERE {' AND '.join(where_parts)}
                          AND d.id IN ({placeholders})
                        ORDER BY d.id DESC, c.chunk_index ASC""",
                    base_params + candidate_document_ids,
                ).fetchall())
                if len(candidate_document_ids) < batch_limit:
                    break
                if scanned_documents >= max_scan_documents:
                    more_row = conn.execute(
                        f"""SELECT 1
                            FROM documents d
                            LEFT JOIN chunks c ON c.document_id=d.id
                            WHERE {' AND '.join(where_parts)} AND d.id < ?
                            LIMIT 1""",
                        base_params + [last_document_id],
                    ).fetchone()
                    truncated = more_row is not None
                    break
        except Exception:
            rows = []

        metadata = self._get_document_metadata_map(
            conn,
            sorted({
                row["document_id"] if row["document_id"] is not None
                else row["joined_document_id"]
                for row in rows
            }),
        )
        conn.close()

        grouped = {}
        for row in rows:
            item = dict(row)
            document_id = item.get("document_id")
            if document_id is None:
                document_id = item.get("joined_document_id")
            item["document_id"] = document_id
            item.update(metadata.get(document_id, {"tags": "", "is_favorite": False, "note": ""}))
            item["matched_terms"] = [
                term for term in terms
                if term.lower() in (item.get("content") or "").lower()
                or term.lower() in (item.get("original_name") or "").lower()
            ]
            item["match_sources"] = self._match_sources(item, terms)
            item["page_number"] = self._infer_page_number(item.get("content", ""))
            item["snippet"] = self._make_snippet(item.get("content", ""), terms)
            if "filename" in item["match_sources"] and "content" not in item["match_sources"]:
                item["snippet"] = (
                    f"文件名命中：{item.get('original_name', '')}；"
                    f"{item['snippet']}"
                )
            item["relevance_score"] = self._calculate_relevance(item, terms)

            document = grouped.setdefault(
                document_id,
                {
                    key: item.get(key)
                    for key in (
                        "document_id", "original_name", "file_type", "file_path", "kb_id",
                        "total_chunks", "status", "created_at", "tags", "is_favorite", "note",
                    )
                },
            )
            document.setdefault("matched_terms", [])
            document.setdefault("match_sources", [])
            document.setdefault("matched_pages", [])
            document.setdefault("chunks", [])

            for value in item["matched_terms"]:
                if value not in document["matched_terms"]:
                    document["matched_terms"].append(value)
            for value in item["match_sources"]:
                if value not in document["match_sources"]:
                    document["match_sources"].append(value)

            if item["match_sources"] and "content" in item["match_sources"] and item.get("id") is not None:
                chunk = {
                    key: item.get(key)
                    for key in (
                        "id", "document_id", "chunk_index", "page_number", "relevance_score",
                        "matched_terms", "match_sources", "snippet", "content",
                    )
                }
                document["chunks"].append(chunk)
                if item["page_number"] is not None and item["page_number"] not in document["matched_pages"]:
                    document["matched_pages"].append(item["page_number"])

            current_score = document.get("relevance_score", -1)
            if item["relevance_score"] > current_score:
                document["relevance_score"] = item["relevance_score"]
                document["snippet"] = item["snippet"]
                document["representative_chunk_id"] = item.get("id")

        result = []
        for document in grouped.values():
            document["matched_pages"].sort()
            document["chunks"].sort(
                key=lambda chunk: (
                    -chunk.get("relevance_score", 0),
                    chunk.get("chunk_index", 0),
                )
            )
            document["matched_chunk_count"] = len(document["chunks"])
            document.setdefault("snippet", "")
            document.setdefault("relevance_score", 0.0)
            result.append(document)

        if sort_by == "filename":
            result.sort(
                key=lambda item: (
                    (item.get("original_name") or "").lower(),
                    -item.get("relevance_score", 0),
                )
            )
        else:
            result.sort(
                key=lambda item: (
                    -item.get("relevance_score", 0),
                    -item.get("matched_chunk_count", 0),
                    (item.get("original_name") or "").lower(),
                )
            )
        page = result[offset:offset + limit]
        return {
            "results": page,
            "total": len(result),
            "has_more": truncated or offset + limit < len(result),
            "scanned_documents": scanned_documents,
            "duration_ms": round((time.perf_counter() - started_at) * 1000, 2),
            "truncated": truncated,
        }

    def search_documents(
        self,
        keywords: str,
        kb_id=None,
        match_mode="all",
        limit=500,
        file_types=None,
        offset=0,
        sort_by="relevance",
        tag=None,
        favorite_only=False,
    ) -> list:
        """按文档聚合检索结果，同一文档只返回一行。"""
        return self.search_documents_with_meta(
            keywords,
            kb_id=kb_id,
            match_mode=match_mode,
            limit=limit,
            file_types=file_types,
            offset=offset,
            sort_by=sort_by,
            tag=tag,
            favorite_only=favorite_only,
        )["results"]

    def get_chunk_context(self, chunk_id: int, radius=1) -> dict:
        """返回命中分块及前后相邻分块，供原文预览使用。"""
        conn = self.get_connection()
        row = conn.execute(
            """SELECT c.*, d.original_name, d.file_type, d.file_path, d.total_chunks
               FROM chunks c JOIN documents d ON c.document_id=d.id
               WHERE c.id=?""",
            (chunk_id,),
        ).fetchone()
        if not row:
            conn.close()
            return {}

        chunk = dict(row)
        chunk["page_number"] = self._infer_page_number(chunk.get("content", ""))
        start = max(0, chunk["chunk_index"] - radius)
        end = chunk["chunk_index"] + radius
        rows = conn.execute(
            """SELECT * FROM chunks
               WHERE document_id=? AND chunk_index BETWEEN ? AND ?
               ORDER BY chunk_index""",
            (chunk["document_id"], start, end),
        ).fetchall()
        conn.close()
        chunk["context"] = [dict(r) for r in rows]
        return chunk

    @staticmethod
    def _escape_fts_term(term: str) -> str:
        escaped = str(term).replace('"', '""')
        return f'"{escaped}"'

    @staticmethod
    def _normalize_search_terms(keywords: str) -> list:
        return [
            term.strip()
            for term in str(keywords).replace("，", " ").replace(",", " ")
            .replace("；", " ").replace(";", " ").split()
            if term.strip()
        ]

    @staticmethod
    def _match_sources(item: dict, terms: list) -> list:
        content = (item.get("content") or "").lower()
        filename = (item.get("original_name") or "").lower()
        sources = []
        if any(term.lower() in content for term in terms):
            sources.append("content")
        if any(term.lower() in filename for term in terms):
            sources.append("filename")
        return sources

    @staticmethod
    def _infer_page_number(text: str):
        match = re.search(r"\[第\s*(\d+)\s*页\]", text or "")
        return int(match.group(1)) if match else None

    @staticmethod
    def _calculate_relevance(item: dict, terms: list) -> float:
        content = (item.get("content") or "").lower()
        filename = (item.get("original_name") or "").lower()
        score = 0.0
        matched_count = 0

        for term in terms:
            normalized = term.lower()
            if normalized in content or normalized in filename:
                matched_count += 1
            content_hits = content.count(normalized) if normalized else 0
            if content_hits:
                score += min(content_hits, 5) * 10
                position = content.find(normalized)
                score += max(0, 8 - position / 1000)
            if normalized and normalized in filename:
                score += 25
                if filename == normalized:
                    score += 15

        if terms:
            score += matched_count / len(terms) * 30
        return round(score, 2)

    @staticmethod
    def _make_snippet(content: str, terms: list, window=90) -> str:
        text = content or ""
        lower = text.lower()
        positions = [lower.find(t.lower()) for t in terms if t and lower.find(t.lower()) >= 0]
        if not positions:
            return text[: window * 2] + ("..." if len(text) > window * 2 else "")
        pos = min(positions)
        start = max(0, pos - window)
        end = min(len(text), pos + window)
        prefix = "..." if start > 0 else ""
        suffix = "..." if end < len(text) else ""
        return prefix + text[start:end].strip() + suffix

    def get_document_content(self, doc_id) -> str:
        chunks = self.get_chunks_by_document(doc_id)
        return "\n\n".join([c["content"] for c in chunks])

    def create_knowledge_base(self, name, description="") -> int:
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO knowledge_bases (name, description) VALUES (?, ?)", (name, description))
        kb_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return kb_id

    def update_knowledge_base(self, kb_id, name, description="") -> dict | None:
        normalized_name = str(name or "").strip()
        if not normalized_name:
            raise ValueError("知识库名称不能为空")
        normalized_description = str(description or "").strip()
        conn = self.get_connection()
        cursor = conn.execute(
            "UPDATE knowledge_bases SET name=?, description=? WHERE id=?",
            (normalized_name, normalized_description, kb_id),
        )
        conn.commit()
        if cursor.rowcount == 0:
            conn.close()
            return None
        row = conn.execute("SELECT * FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone()
        conn.close()
        return dict(row) if row else None

    def list_knowledge_bases(self) -> list:
        conn = self.get_connection()
        rows = conn.execute(
            """SELECT k.*,
                      COUNT(DISTINCT d.id) AS document_count,
                      COALESCE(SUM(CASE WHEN d.status='completed' THEN 1 ELSE 0 END), 0) AS completed_count,
                      COALESCE(SUM(CASE WHEN d.status='failed' THEN 1 ELSE 0 END), 0) AS failed_count,
                      COALESCE(SUM(d.file_size), 0) AS total_size,
                      COALESCE(SUM(d.total_chunks), 0) AS chunk_count
               FROM knowledge_bases k
               LEFT JOIN document_knowledge_bases dkb ON k.id=dkb.kb_id
               LEFT JOIN documents d ON d.id=dkb.document_id AND d.deleted_at IS NULL
               GROUP BY k.id
               ORDER BY k.created_at DESC"""
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    def get_knowledge_base_stats(self, kb_id: int) -> dict:
        """Return aggregate metrics used by the knowledge-base dashboard."""
        conn = self.get_connection()
        row = conn.execute(
            """SELECT k.id AS kb_id,
                      COUNT(DISTINCT d.id) AS document_count,
                      COALESCE(SUM(CASE WHEN d.status='completed' THEN 1 ELSE 0 END), 0) AS completed_count,
                      COALESCE(SUM(CASE WHEN d.status='failed' THEN 1 ELSE 0 END), 0) AS failed_count,
                      COALESCE(SUM(d.file_size), 0) AS total_size,
                      COALESCE(SUM(d.total_chunks), 0) AS chunk_count
               FROM knowledge_bases k
               LEFT JOIN document_knowledge_bases dkb ON k.id=dkb.kb_id
               LEFT JOIN documents d ON d.id=dkb.document_id AND d.deleted_at IS NULL
               WHERE k.id=?
               GROUP BY k.id""",
            (kb_id,),
        ).fetchone()
        conn.close()
        if row:
            return dict(row)
        return {
            "kb_id": kb_id,
            "document_count": 0,
            "completed_count": 0,
            "failed_count": 0,
            "total_size": 0,
            "chunk_count": 0,
        }

    def get_maintenance_report(self, kb_id=None) -> dict:
        """Return read-only metrics and actionable data-quality issues."""
        conn = self.get_connection()

        def load_documents(deleted):
            where = "d.deleted_at IS NOT NULL" if deleted else "d.deleted_at IS NULL"
            params = []
            if kb_id is not None:
                where += (
                    " AND EXISTS (SELECT 1 FROM document_knowledge_bases scoped_dkb "
                    "WHERE scoped_dkb.document_id=d.id AND scoped_dkb.kb_id=?)"
                )
                params.append(kb_id)
            rows = conn.execute(
                f"""SELECT d.*, GROUP_CONCAT(k.name, ', ') AS kb_names
                    FROM documents d
                    LEFT JOIN document_knowledge_bases dkb ON d.id=dkb.document_id
                    LEFT JOIN knowledge_bases k ON dkb.kb_id=k.id
                    WHERE {where}
                    GROUP BY d.id
                    ORDER BY d.id""",
                params,
            ).fetchall()
            return [dict(row) for row in rows]

        def issue_item(document):
            return {
                "id": document["id"],
                "original_name": document.get("original_name", ""),
                "status": document.get("status", ""),
                "file_path": document.get("file_path", ""),
                "kb_names": document.get("kb_names") or "",
                "error_message": document.get("error_message") or "",
            }

        active_documents = load_documents(deleted=False)
        trash_documents = load_documents(deleted=True)
        failed_documents = [
            issue_item(document) for document in active_documents
            if document.get("status") == "failed"
        ]
        empty_documents = [
            issue_item(document) for document in active_documents
            if document.get("status") == "completed" and int(document.get("total_chunks") or 0) == 0
        ]
        unassociated_documents = []
        for document in active_documents:
            has_association = conn.execute(
                "SELECT 1 FROM document_knowledge_bases WHERE document_id=? LIMIT 1",
                (document["id"],),
            ).fetchone()
            if not has_association:
                unassociated_documents.append(issue_item(document))

        missing_source_documents = []
        for document in active_documents:
            source_path = str(document.get("file_path") or "").strip()
            is_remote = "://" in source_path or source_path.startswith("\\\\")
            if source_path and not is_remote and not os.path.isfile(source_path):
                missing_source_documents.append(issue_item(document))

        duplicate_groups = {}
        for document in active_documents:
            key = (document.get("file_path"), int(document.get("file_size") or 0))
            duplicate_groups.setdefault(key, []).append(document)
        duplicate_group_items = []
        for (file_path, file_size), documents in duplicate_groups.items():
            if len(documents) > 1:
                duplicate_group_items.append({
                    "file_path": file_path,
                    "file_size": file_size,
                    "document_ids": [document["id"] for document in documents],
                    "documents": [issue_item(document) for document in documents],
                })

        conn.close()
        return {
            "knowledge_base_id": kb_id,
            "document_count": len(active_documents),
            "completed_count": sum(document.get("status") == "completed" for document in active_documents),
            "failed_count": len(failed_documents),
            "empty_count": len(empty_documents),
            "chunk_count": sum(int(document.get("total_chunks") or 0) for document in active_documents),
            "duplicate_group_count": len(duplicate_group_items),
            "failed_documents": failed_documents,
            "empty_documents": empty_documents,
            "unassociated_count": len(unassociated_documents),
            "unassociated_documents": unassociated_documents,
            "duplicate_groups": duplicate_group_items,
            "missing_source_documents": missing_source_documents,
            "trash_count": len(trash_documents),
            "trash_documents": [issue_item(document) for document in trash_documents],
        }

    def delete_knowledge_base(self, kb_id) -> bool:
        conn = self.get_connection()
        conn.execute("DELETE FROM document_knowledge_bases WHERE kb_id=?", (kb_id,))
        conn.execute("DELETE FROM knowledge_bases WHERE id=?", (kb_id,))
        conn.commit()
        conn.close()
        return True

    def add_document_to_knowledge_base(self, doc_id: int, kb_id: int) -> bool:
        conn = self.get_connection()
        conn.execute(
            "INSERT OR IGNORE INTO document_knowledge_bases (document_id, kb_id) VALUES (?, ?)",
            (doc_id, kb_id),
        )
        conn.commit()
        conn.close()
        return True

    def list_document_knowledge_base_ids(self, doc_id: int) -> list[int]:
        conn = self.get_connection()
        rows = conn.execute(
            """SELECT kb_id FROM document_knowledge_bases
               WHERE document_id=? ORDER BY kb_id""",
            (doc_id,),
        ).fetchall()
        conn.close()
        return [int(row["kb_id"]) for row in rows]

    def remove_document_from_knowledge_base(self, doc_id: int, kb_id: int) -> bool:
        """Remove one document-to-knowledge-base association without deleting the document."""
        conn = self.get_connection()
        if not conn.execute("SELECT 1 FROM documents WHERE id=?", (doc_id,)).fetchone():
            conn.close()
            return False

        cursor = conn.execute(
            "DELETE FROM document_knowledge_bases WHERE document_id=? AND kb_id=?",
            (doc_id, kb_id),
        )
        if cursor.rowcount == 0:
            conn.close()
            return False

        remaining = conn.execute(
            """SELECT kb_id FROM document_knowledge_bases
               WHERE document_id=? ORDER BY kb_id LIMIT 1""",
            (doc_id,),
        ).fetchone()
        conn.execute(
            "UPDATE documents SET kb_id=? WHERE id=?",
            (remaining["kb_id"] if remaining else None, doc_id),
        )
        conn.commit()
        conn.close()
        return True

    def move_document_to_knowledge_base(self, doc_id: int, kb_id: int) -> bool:
        conn = self.get_connection()
        conn.execute("DELETE FROM document_knowledge_bases WHERE document_id=?", (doc_id,))
        conn.execute(
            "INSERT OR IGNORE INTO document_knowledge_bases (document_id, kb_id) VALUES (?, ?)",
            (doc_id, kb_id),
        )
        conn.execute("UPDATE documents SET kb_id=? WHERE id=?", (kb_id, doc_id))
        conn.commit()
        conn.close()
        return True

SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge_bases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kb_id INTEGER DEFAULT 1,
    filename TEXT NOT NULL,
    original_name TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_size INTEGER NOT NULL,
    file_path TEXT NOT NULL,
    file_mtime_ns INTEGER NOT NULL DEFAULT 0,
    total_chunks INTEGER DEFAULT 0,
    status TEXT DEFAULT 'pending',
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS document_knowledge_bases (
    document_id INTEGER NOT NULL,
    kb_id INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (document_id, kb_id),
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
    FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS document_tags (
    document_id INTEGER NOT NULL,
    tag TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (document_id, tag),
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS document_annotations (
    document_id INTEGER PRIMARY KEY,
    note TEXT DEFAULT '',
    is_favorite INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS card_folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    parent_id INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(name, parent_id),
    FOREIGN KEY (parent_id) REFERENCES card_folders(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS knowledge_cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id INTEGER,
    title TEXT NOT NULL,
    highlight TEXT DEFAULT '',
    conclusion TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    is_favorite INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (folder_id) REFERENCES card_folders(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS knowledge_card_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id INTEGER NOT NULL,
    document_id INTEGER,
    chunk_id INTEGER,
    source_name TEXT DEFAULT '',
    source_path TEXT DEFAULT '',
    page_number INTEGER,
    chunk_index INTEGER,
    excerpt TEXT DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (card_id) REFERENCES knowledge_cards(id) ON DELETE CASCADE,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE SET NULL,
    FOREIGN KEY (chunk_id) REFERENCES chunks(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS knowledge_card_relations (
    card_id INTEGER NOT NULL,
    related_card_id INTEGER NOT NULL,
    relation_type TEXT NOT NULL DEFAULT 'related',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (card_id, related_card_id),
    CHECK (card_id < related_card_id),
    FOREIGN KEY (card_id) REFERENCES knowledge_cards(id) ON DELETE CASCADE,
    FOREIGN KEY (related_card_id) REFERENCES knowledge_cards(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_card_folders_parent_id ON card_folders(parent_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_cards_folder_id ON knowledge_cards(folder_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_cards_updated_at ON knowledge_cards(updated_at);
CREATE INDEX IF NOT EXISTS idx_card_sources_card_id ON knowledge_card_sources(card_id);
CREATE INDEX IF NOT EXISTS idx_card_sources_document_id ON knowledge_card_sources(document_id);
CREATE INDEX IF NOT EXISTS idx_card_relations_related_card_id ON knowledge_card_relations(related_card_id);

CREATE TABLE IF NOT EXISTS search_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criteria_json TEXT NOT NULL UNIQUE,
    last_used_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_searches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    criteria_json TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kb_id INTEGER,
    status TEXT NOT NULL DEFAULT 'queued',
    total_items INTEGER NOT NULL DEFAULT 0,
    completed_items INTEGER NOT NULL DEFAULT 0,
    failed_items INTEGER NOT NULL DEFAULT 0,
    skipped_items INTEGER NOT NULL DEFAULT 0,
    cancelled_items INTEGER NOT NULL DEFAULT 0,
    current_item_id INTEGER,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS ingestion_job_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    file_path TEXT NOT NULL,
    file_name TEXT NOT NULL,
    file_type TEXT DEFAULT '',
    file_size INTEGER NOT NULL DEFAULT 0,
    file_mtime_ns INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'queued',
    progress INTEGER NOT NULL DEFAULT 0,
    doc_id INTEGER,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER,
    message TEXT DEFAULT '',
    error_message TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (job_id) REFERENCES ingestion_jobs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_status ON ingestion_jobs(status);
CREATE INDEX IF NOT EXISTS idx_ingestion_job_items_job_id ON ingestion_job_items(job_id);
CREATE INDEX IF NOT EXISTS idx_ingestion_job_items_status ON ingestion_job_items(status);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_document_kbs_document_id ON document_knowledge_bases(document_id);
CREATE INDEX IF NOT EXISTS idx_document_kbs_kb_id ON document_knowledge_bases(kb_id);
CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
CREATE INDEX IF NOT EXISTS idx_documents_kb_id ON documents(kb_id);
CREATE INDEX IF NOT EXISTS idx_document_tags_document_id ON document_tags(document_id);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(content, document_id, content=chunks, content_rowid=id);
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, content, document_id) VALUES (new.id, new.content, new.document_id);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, content, document_id) VALUES('delete', old.id, old.content, old.document_id);
END;
CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, content, document_id) VALUES('delete', old.id, old.content, old.document_id);
    INSERT INTO chunks_fts(rowid, content, document_id) VALUES (new.id, new.content, new.document_id);
END;
"""
