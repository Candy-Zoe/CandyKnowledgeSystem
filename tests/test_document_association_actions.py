import sqlite3
import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager


class DocumentAssociationActionsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "associations.db"))
        self.first_kb = self.db.create_knowledge_base("研发资料")
        self.second_kb = self.db.create_knowledge_base("培训资料")
        self.doc_id = self.db.create_document(
            "guide.md",
            "guide.md",
            "md",
            100,
            "/docs/guide.md",
            kb_id=self.first_kb,
        )
        self.chunk_id = self.db.create_chunks(self.doc_id, [{
            "chunk_index": 0,
            "content": "文档正文",
            "token_count": 4,
        }])[0]
        self.db.add_document_to_knowledge_base(self.doc_id, self.second_kb)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _association_rows(self):
        conn = self.db.get_connection()
        rows = conn.execute(
            "SELECT kb_id FROM document_knowledge_bases WHERE document_id=? ORDER BY kb_id",
            (self.doc_id,),
        ).fetchall()
        conn.close()
        return [row["kb_id"] for row in rows]

    def test_removing_one_knowledge_base_keeps_other_association_and_content(self):
        self.assertTrue(self.db.remove_document_from_knowledge_base(self.doc_id, self.first_kb))

        self.assertEqual(self._association_rows(), [self.second_kb])
        self.assertEqual(self.db.get_document_content(self.doc_id), "文档正文")
        self.assertEqual(self.db.get_document(self.doc_id)["kb_id"], self.second_kb)

    def test_list_document_knowledge_base_ids_returns_sorted_associations(self):
        self.assertEqual(
            self.db.list_document_knowledge_base_ids(self.doc_id),
            [self.first_kb, self.second_kb],
        )

    def test_list_document_knowledge_base_ids_returns_empty_after_last_association_is_removed(self):
        self.db.remove_document_from_knowledge_base(self.doc_id, self.first_kb)
        self.db.remove_document_from_knowledge_base(self.doc_id, self.second_kb)

        self.assertEqual(self.db.list_document_knowledge_base_ids(self.doc_id), [])

    def test_removing_last_association_keeps_document_as_unclassified(self):
        self.assertTrue(self.db.remove_document_from_knowledge_base(self.doc_id, self.first_kb))
        self.assertTrue(self.db.remove_document_from_knowledge_base(self.doc_id, self.second_kb))

        self.assertEqual(self._association_rows(), [])
        document = self.db.get_document(self.doc_id)
        self.assertIsNotNone(document)
        self.assertIsNone(document["kb_id"])
        self.assertEqual(self.db.get_document_content(self.doc_id), "文档正文")

    def test_removing_missing_association_returns_false_without_side_effect(self):
        missing_kb = self.db.create_knowledge_base("不存在的关联")

        self.assertFalse(self.db.remove_document_from_knowledge_base(self.doc_id, missing_kb))
        self.assertEqual(self._association_rows(), [self.first_kb, self.second_kb])

    def test_global_delete_clears_document_content_associations_and_disconnects_card_source(self):
        card_id = self.db.create_knowledge_card(
            "保留引用",
            source={
                "document_id": self.doc_id,
                "chunk_id": self.chunk_id,
                "original_name": "guide.md",
                "file_path": "/docs/guide.md",
                "snippet": "文档正文",
            },
        )

        self.assertTrue(self.db.delete_document(self.doc_id))
        self.assertIsNone(self.db.get_document(self.doc_id))
        self.assertEqual(self.db.get_document_content(self.doc_id), "")
        self.assertEqual(self.db.get_knowledge_card(card_id)["sources"][0]["document_id"], None)
        self.assertEqual(self.db.get_knowledge_card(card_id)["sources"][0]["chunk_id"], None)

        conn = self.db.get_connection()
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) AS count FROM document_knowledge_bases WHERE document_id=?",
                (self.doc_id,),
            ).fetchone()["count"],
            0,
        )
        self.assertEqual(
            conn.execute(
                "SELECT COUNT(*) AS count FROM chunks WHERE document_id=?",
                (self.doc_id,),
            ).fetchone()["count"],
            0,
        )
        conn.close()

    def test_global_delete_returns_false_for_missing_document(self):
        self.assertFalse(self.db.delete_document(99999))


if __name__ == "__main__":
    unittest.main()
