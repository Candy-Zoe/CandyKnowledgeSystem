import tempfile
import unittest
from pathlib import Path

from core.ingestion_service import IngestionService


class FakeDatabase:
    def __init__(self):
        self.next_doc_id = 1
        self.documents = {}
        self.status_updates = []
        self.created_chunks = []
        self.deleted_chunks = []

    def create_document(self, **kwargs):
        doc_id = self.next_doc_id
        self.next_doc_id += 1
        self.documents[doc_id] = kwargs
        return doc_id

    def update_document_status(self, doc_id, status, error_message=None):
        self.status_updates.append((doc_id, status, error_message))
        if doc_id in self.documents:
            self.documents[doc_id]["status"] = status
            self.documents[doc_id]["error_message"] = error_message

    def update_document_chunks(self, doc_id, total_chunks):
        self.documents[doc_id]["total_chunks"] = total_chunks

    def update_document_file_info(self, doc_id, file_size, file_type=None):
        self.documents[doc_id]["file_size"] = file_size
        if file_type:
            self.documents[doc_id]["file_type"] = file_type

    def create_chunks(self, doc_id, chunks):
        self.created_chunks.append((doc_id, chunks))
        return list(range(1, len(chunks) + 1))

    def get_document(self, doc_id):
        document = self.documents.get(doc_id)
        return dict(document) if document else None

    def delete_document_chunks(self, doc_id):
        self.deleted_chunks.append(doc_id)
        return True


class FakeParser:
    def __init__(self, texts=None, failures=None):
        self.texts = texts or {}
        self.failures = failures or {}

    def parse(self, file_path, file_type):
        if file_path in self.failures:
            raise self.failures[file_path]
        return self.texts[file_path]


class FakeTextProcessor:
    def __init__(self, chunks=None):
        self.chunks = chunks or {}

    def chunk_text(self, text):
        return self.chunks.get(text, [])


class IngestionServiceTests(unittest.TestCase):
    def make_file(self, directory, name, content="source"):
        path = Path(directory) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_ingest_file_persists_chunks_and_completes_document(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = self.make_file(directory, "guide.txt")
            database = FakeDatabase()
            service = IngestionService(
                parser=FakeParser({file_path: "parsed text"}),
                text_processor=FakeTextProcessor({"parsed text": [
                    {"chunk_index": 0, "content": "parsed", "token_count": 1},
                    {"chunk_index": 1, "content": "text", "token_count": 1},
                ]}),
                database=database,
            )

            result = service.ingest_file(file_path, kb_id=7)

            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["doc_id"], 1)
            self.assertEqual(result["total_chunks"], 2)
            self.assertEqual(database.documents[1]["kb_id"], 7)
            self.assertEqual([status for _, status, _ in database.status_updates], ["processing", "completed"])
            self.assertEqual(len(database.created_chunks), 1)

    def test_parser_failure_marks_document_failed(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = self.make_file(directory, "broken.txt")
            database = FakeDatabase()
            service = IngestionService(
                parser=FakeParser(failures={file_path: RuntimeError("cannot parse")}),
                text_processor=FakeTextProcessor(),
                database=database,
            )

            result = service.ingest_file(file_path)

            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["doc_id"], 1)
            self.assertIn("cannot parse", result["message"])
            self.assertEqual(database.status_updates[-1][1], "failed")
            self.assertIn("cannot parse", database.status_updates[-1][2])

    def test_empty_chunks_mark_document_failed_without_persisting_chunks(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = self.make_file(directory, "empty.txt")
            database = FakeDatabase()
            service = IngestionService(
                parser=FakeParser({file_path: "parsed text"}),
                text_processor=FakeTextProcessor({"parsed text": []}),
                database=database,
            )

            result = service.ingest_file(file_path)

            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["total_chunks"], 0)
            self.assertEqual(database.created_chunks, [])
            self.assertEqual(database.status_updates[-1][1], "failed")

    def test_batch_continues_after_one_file_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            first = self.make_file(directory, "broken.txt")
            second = self.make_file(directory, "good.txt")
            database = FakeDatabase()
            service = IngestionService(
                parser=FakeParser(
                    texts={second: "good text"},
                    failures={first: RuntimeError("bad file")},
                ),
                text_processor=FakeTextProcessor({"good text": [
                    {"chunk_index": 0, "content": "good", "token_count": 1},
                ]}),
                database=database,
            )

            results = service.ingest_files([first, second])

            self.assertEqual([item["status"] for item in results], ["failed", "completed"])
            self.assertEqual(results[1]["doc_id"], 2)
            self.assertEqual(len(database.created_chunks), 1)

    def test_cancelled_batch_skips_files_not_started(self):
        with tempfile.TemporaryDirectory() as directory:
            first = self.make_file(directory, "first.txt")
            second = self.make_file(directory, "second.txt")
            database = FakeDatabase()
            checks = 0

            def should_cancel():
                nonlocal checks
                checks += 1
                return checks > 1

            service = IngestionService(
                parser=FakeParser({first: "first text", second: "second text"}),
                text_processor=FakeTextProcessor({
                    "first text": [{"chunk_index": 0, "content": "first", "token_count": 1}],
                    "second text": [{"chunk_index": 0, "content": "second", "token_count": 1}],
                }),
                database=database,
            )

            results = service.ingest_files([first, second], should_cancel=should_cancel)

            self.assertEqual([item["status"] for item in results], ["completed", "cancelled"])
            self.assertEqual(len(database.documents), 1)

    def test_reingest_replaces_chunks_and_preserves_document_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = self.make_file(directory, "recover.txt")
            database = FakeDatabase()
            database.documents[7] = {
                "id": 7,
                "file_path": file_path,
                "file_type": "txt",
                "status": "failed",
                "total_chunks": 0,
                "file_size": 1,
                "tags": "python, 重点",
                "is_favorite": True,
                "note": "保留说明",
            }
            database.status_updates = []
            service = IngestionService(
                parser=FakeParser({file_path: "recovered text"}),
                text_processor=FakeTextProcessor({"recovered text": [
                    {"chunk_index": 0, "content": "recovered", "token_count": 1},
                ]}),
                database=database,
            )

            result = service.reingest_document(7)

            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["doc_id"], 7)
            self.assertEqual(database.deleted_chunks, [7])
            self.assertEqual(database.documents[7]["status"], "completed")
            self.assertEqual(database.documents[7]["file_size"], Path(file_path).stat().st_size)
            self.assertEqual(database.documents[7]["tags"], "python, 重点")
            self.assertTrue(database.documents[7]["is_favorite"])
            self.assertEqual(database.documents[7]["note"], "保留说明")

    def test_reingest_rejects_completed_document_with_chunks(self):
        database = FakeDatabase()
        database.documents[3] = {
            "id": 3,
            "file_path": "C:/docs/ready.txt",
            "file_type": "txt",
            "status": "completed",
            "total_chunks": 2,
        }
        service = IngestionService(FakeParser(), FakeTextProcessor(), database)

        result = service.reingest_document(3)

        self.assertEqual(result["status"], "rejected")
        self.assertEqual(database.deleted_chunks, [])


if __name__ == "__main__":
    unittest.main()
