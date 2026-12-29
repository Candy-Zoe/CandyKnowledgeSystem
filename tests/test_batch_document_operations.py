import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager


class BatchDocumentOperationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "batch.db"))
        self.kb_a = self.db.create_knowledge_base("研发资料")
        self.kb_b = self.db.create_knowledge_base("产品资料")

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create_document(self, name, kb_id=None):
        return self.db.create_document(
            name, name, "md", 20, str(Path(self.temp_dir.name) / name), kb_id
        )

    def test_batch_soft_delete_and_restore_are_atomic(self):
        first = self._create_document("first.md", self.kb_a)
        second = self._create_document("second.md", self.kb_a)

        result = self.db.batch_soft_delete_documents([first, second, first])

        self.assertEqual(result["requested"], 2)
        self.assertEqual(result["succeeded"], 2)
        self.assertEqual(result["skipped"], 0)
        self.assertEqual([doc["id"] for doc in self.db.list_deleted_documents()], [second, first])

        result = self.db.batch_restore_documents([first, second, 99999])

        self.assertEqual(result["requested"], 3)
        self.assertEqual(result["succeeded"], 2)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(self.db.list_deleted_documents(), [])

    def test_batch_association_operations_preserve_other_knowledge_bases(self):
        first = self._create_document("first.md", self.kb_a)
        second = self._create_document("second.md", self.kb_a)
        self.db.add_document_to_knowledge_base(first, self.kb_b)

        result = self.db.batch_add_documents_to_knowledge_base([first, second], self.kb_b)

        self.assertEqual(result["succeeded"], 1)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(self.db.list_document_knowledge_base_ids(first), [self.kb_a, self.kb_b])
        self.assertEqual(self.db.list_document_knowledge_base_ids(second), [self.kb_a, self.kb_b])

        result = self.db.batch_remove_documents_from_knowledge_base([first, second], self.kb_b)

        self.assertEqual(result["succeeded"], 2)
        self.assertEqual(self.db.list_document_knowledge_base_ids(first), [self.kb_a])
        self.assertEqual(self.db.list_document_knowledge_base_ids(second), [self.kb_a])

        result = self.db.batch_move_documents_to_knowledge_base([first, second], self.kb_b)

        self.assertEqual(result["succeeded"], 2)
        self.assertEqual(self.db.list_document_knowledge_base_ids(first), [self.kb_b])
        self.assertEqual(self.db.list_document_knowledge_base_ids(second), [self.kb_b])

    def test_batch_favorite_and_tags_update_all_selected_documents(self):
        first = self._create_document("first.md", self.kb_a)
        second = self._create_document("second.md", self.kb_a)

        favorite_result = self.db.batch_set_document_favorite([first, second], True)
        tag_result = self.db.batch_set_document_tags([first, second], [" 重点", "python", "python"])

        self.assertEqual(favorite_result["succeeded"], 2)
        self.assertEqual(tag_result["succeeded"], 2)
        self.assertEqual(self.db.get_document_annotations(first)["tags"], ["python", "重点"])
        self.assertTrue(self.db.get_document_annotations(second)["is_favorite"])

    def test_batch_purge_cleans_sources_and_chunks(self):
        first = self._create_document("first.md", self.kb_a)
        chunk_id = self.db.create_chunks(first, [{
            "chunk_index": 0,
            "content": "批量删除内容",
            "token_count": 2,
        }])[0]
        card_id = self.db.create_knowledge_card(
            "批量删除引用",
            source={"document_id": first, "chunk_id": chunk_id, "original_name": "first.md"},
        )
        self.db.soft_delete_document(first)

        result = self.db.batch_purge_documents([first])

        self.assertEqual(result["succeeded"], 1)
        self.assertIsNone(self.db.get_document(first))
        self.assertEqual(self.db.get_chunks_by_document(first), [])
        self.assertIsNone(self.db.get_knowledge_card(card_id)["sources"][0]["document_id"])

    def test_empty_duplicate_and_missing_ids_are_reported_as_skipped(self):
        first = self._create_document("first.md", self.kb_a)
        self.db.soft_delete_document(first)

        result = self.db.batch_soft_delete_documents([])
        self.assertEqual(result, {"requested": 0, "succeeded": 0, "skipped": 0, "failed": 0, "errors": []})

        result = self.db.batch_soft_delete_documents([first, first, 99999])
        self.assertEqual(result["requested"], 2)
        self.assertEqual(result["succeeded"], 0)
        self.assertEqual(result["skipped"], 2)
        self.assertEqual(result["failed"], 0)

    def test_large_batch_is_processed_without_sql_parameter_limit_error(self):
        document_ids = [self._create_document(f"doc-{index}.md", self.kb_a) for index in range(520)]

        result = self.db.batch_set_document_favorite(document_ids, True)

        self.assertEqual(result["requested"], 520)
        self.assertEqual(result["succeeded"], 520)
        self.assertEqual(result["failed"], 0)

    def test_batch_failure_rolls_back_all_changes(self):
        first = self._create_document("first.md", self.kb_a)
        second = self._create_document("second.md", self.kb_a)

        result = self.db.batch_move_documents_to_knowledge_base([first, second], 99999)

        self.assertEqual(result["requested"], 2)
        self.assertEqual(result["succeeded"], 0)
        self.assertEqual(result["failed"], 2)
        self.assertEqual(self.db.list_document_knowledge_base_ids(first), [self.kb_a])
        self.assertEqual(self.db.list_document_knowledge_base_ids(second), [self.kb_a])


if __name__ == "__main__":
    unittest.main()
