import tempfile
import unittest
from pathlib import Path

from core.ingestion_service import IngestionService


class DedupDatabase:
    def __init__(self, completed=None):
        self.next_doc_id = 1
        self.documents = {}
        self.completed = completed or {}
        self.created_chunks = []
        self.status_updates = []
        self.kb_links = []

    def find_completed_document(self, file_path, file_size):
        item = self.completed.get((file_path, file_size))
        return dict(item) if item else None

    def create_document(self, **kwargs):
        doc_id = self.next_doc_id
        self.next_doc_id += 1
        self.documents[doc_id] = kwargs
        return doc_id

    def update_document_status(self, doc_id, status, error_message=None):
        self.status_updates.append((doc_id, status, error_message))

    def update_document_chunks(self, doc_id, total_chunks):
        self.documents[doc_id]["total_chunks"] = total_chunks

    def create_chunks(self, doc_id, chunks):
        self.created_chunks.append((doc_id, chunks))
        return list(range(1, len(chunks) + 1))

    def add_document_to_knowledge_base(self, doc_id, kb_id):
        self.kb_links.append((doc_id, kb_id))
        return True


class CountingParser:
    def __init__(self, text="parsed", fail_first=False):
        self.text = text
        self.fail_first = fail_first
        self.calls = []

    def parse(self, file_path, file_type):
        self.calls.append((file_path, file_type))
        if self.fail_first and len(self.calls) == 1:
            raise RuntimeError("temporary parse error")
        return self.text


class SimpleProcessor:
    def chunk_text(self, text):
        return [{"chunk_index": 0, "content": text, "token_count": 1}]


class IngestionOptimizationTests(unittest.TestCase):
    def make_file(self, directory, name, content="source"):
        path = Path(directory) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_batch_duplicate_path_is_parsed_once_and_second_result_is_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = self.make_file(directory, "guide.txt")
            parser = CountingParser()
            service = IngestionService(parser, SimpleProcessor(), DedupDatabase())

            results = service.ingest_files([file_path, file_path])

            self.assertEqual(len(parser.calls), 1)
            self.assertEqual([item["status"] for item in results], ["completed", "skipped"])
            self.assertEqual(results[1]["doc_id"], results[0]["doc_id"])

    def test_matching_completed_document_is_skipped_without_creating_document(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = self.make_file(directory, "existing.txt")
            file_size = Path(file_path).stat().st_size
            database = DedupDatabase({
                (file_path, file_size): {
                    "id": 42,
                    "original_name": "existing.txt",
                }
            })
            parser = CountingParser()
            service = IngestionService(parser, SimpleProcessor(), database)

            result = service.ingest_file(file_path)

            self.assertEqual(result["status"], "skipped")
            self.assertEqual(result["doc_id"], 42)
            self.assertEqual(parser.calls, [])
            self.assertEqual(database.documents, {})

    def test_failed_document_is_not_skipped_and_can_be_retried(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = self.make_file(directory, "retry.txt")
            parser = CountingParser(fail_first=True)
            database = DedupDatabase()
            service = IngestionService(parser, SimpleProcessor(), database)

            first = service.ingest_file(file_path)
            second = service.ingest_file(file_path)

            self.assertEqual(first["status"], "failed")
            self.assertEqual(second["status"], "completed")
            self.assertEqual(len(parser.calls), 2)

    def test_completed_file_is_reused_and_linked_when_imported_to_another_kb(self):
        with tempfile.TemporaryDirectory() as directory:
            file_path = self.make_file(directory, "shared.txt")
            file_size = Path(file_path).stat().st_size
            database = DedupDatabase({
                (file_path, file_size): {
                    "id": 42,
                    "original_name": "shared.txt",
                    "total_chunks": 3,
                }
            })
            service = IngestionService(CountingParser(), SimpleProcessor(), database)

            result = service.ingest_file(file_path, kb_id=9)

            self.assertEqual(result["status"], "skipped")
            self.assertEqual(database.kb_links, [(42, 9)])


if __name__ == "__main__":
    unittest.main()
