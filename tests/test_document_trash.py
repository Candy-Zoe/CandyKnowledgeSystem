import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager


class DocumentTrashDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "trash.db"))
        self.doc_id = self.db.create_document(
            "guide.md", "guide.md", "md", 100, "/docs/guide.md"
        )
        self.db.create_chunks(self.doc_id, [{
            "chunk_index": 0,
            "content": "回收站测试关键词",
            "token_count": 4,
        }])

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_soft_delete_hides_document_from_normal_list_and_search(self):
        self.assertTrue(self.db.soft_delete_document(self.doc_id))

        self.assertEqual(self.db.list_documents(), [])
        self.assertEqual(self.db.search_documents("回收站测试关键词"), [])
        self.assertEqual([doc["id"] for doc in self.db.list_deleted_documents()], [self.doc_id])
        self.assertIsNotNone(self.db.get_document(self.doc_id)["deleted_at"])
        self.assertEqual(self.db.get_document_content(self.doc_id), "回收站测试关键词")

    def test_restore_returns_document_to_normal_list_and_search(self):
        self.db.soft_delete_document(self.doc_id)

        self.assertTrue(self.db.restore_document(self.doc_id))

        self.assertEqual([doc["id"] for doc in self.db.list_documents()], [self.doc_id])
        self.assertEqual(
            [doc["document_id"] for doc in self.db.search_documents("回收站测试关键词")],
            [self.doc_id],
        )
        self.assertIsNone(self.db.get_document(self.doc_id)["deleted_at"])
        self.assertEqual(self.db.list_deleted_documents(), [])

    def test_repeated_soft_delete_restore_and_missing_document_return_false(self):
        self.assertFalse(self.db.soft_delete_document(99999))
        self.assertTrue(self.db.soft_delete_document(self.doc_id))
        self.assertFalse(self.db.soft_delete_document(self.doc_id))
        self.assertTrue(self.db.restore_document(self.doc_id))
        self.assertFalse(self.db.restore_document(self.doc_id))
        self.assertFalse(self.db.restore_document(99999))

    def test_permanent_delete_still_removes_trash_document_and_disconnects_card_source(self):
        chunk_id = self.db.get_chunks_by_document(self.doc_id)[0]["id"]
        card_id = self.db.create_knowledge_card(
            "回收站引用",
            source={
                "document_id": self.doc_id,
                "chunk_id": chunk_id,
                "original_name": "guide.md",
                "file_path": "/docs/guide.md",
                "snippet": "回收站测试关键词",
            },
        )
        self.db.soft_delete_document(self.doc_id)

        self.assertTrue(self.db.delete_document(self.doc_id))
        self.assertIsNone(self.db.get_document(self.doc_id))
        self.assertEqual(self.db.get_knowledge_card(card_id)["sources"][0]["document_id"], None)
        self.assertEqual(self.db.list_deleted_documents(), [])


if __name__ == "__main__":
    unittest.main()
