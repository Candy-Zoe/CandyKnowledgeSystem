import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager


class KnowledgeCardDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "cards.db"))
        self.doc_id = self.db.create_document(
            "guide.pdf", "guide.pdf", "pdf", 100, "/docs/guide.pdf"
        )
        self.chunk_id = self.db.create_chunks(self.doc_id, [{
            "chunk_index": 2,
            "content": "事务保证一致性。",
            "token_count": 8,
        }])[0]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_create_card_persists_content_and_source_snapshot(self):
        folder_id = self.db.create_card_folder("数据库基础")
        card_id = self.db.create_knowledge_card(
            "事务一致性",
            highlight="事务保证一致性。",
            conclusion="事务让一组操作保持一致。",
            notes="用于新人培训",
            folder_id=folder_id,
            is_favorite=True,
            source={
                "document_id": self.doc_id,
                "chunk_id": self.chunk_id,
                "original_name": "guide.pdf",
                "file_path": "/docs/guide.pdf",
                "page_number": 3,
                "chunk_index": 2,
                "snippet": "事务保证一致性。",
            },
        )

        card = self.db.get_knowledge_card(card_id)

        self.assertEqual(card["title"], "事务一致性")
        self.assertTrue(card["is_favorite"])
        self.assertEqual(card["folder_name"], "数据库基础")
        self.assertEqual(card["sources"][0]["source_name"], "guide.pdf")
        self.assertEqual(card["sources"][0]["page_number"], 3)
        self.assertEqual(card["sources"][0]["excerpt"], "事务保证一致性。")

    def test_blank_title_and_folder_name_are_rejected(self):
        with self.assertRaises(ValueError):
            self.db.create_knowledge_card(" ")
        with self.assertRaises(ValueError):
            self.db.create_card_folder(" ")

    def test_folder_name_is_idempotent_and_delete_moves_cards_to_uncategorized(self):
        folder_id = self.db.create_card_folder("专题")
        self.assertEqual(folder_id, self.db.create_card_folder(" 专题 "))
        card_id = self.db.create_knowledge_card("卡片", folder_id=folder_id)

        self.assertTrue(self.db.delete_card_folder(folder_id))

        card = self.db.get_knowledge_card(card_id)
        self.assertIsNone(card["folder_id"])
        self.assertIsNone(card["folder_name"])
        self.assertEqual(self.db.list_card_folders(), [])

    def test_list_cards_supports_keyword_folder_and_favorite_filters(self):
        folder_id = self.db.create_card_folder("重点")
        self.db.create_knowledge_card("Python 事务", conclusion="数据库", folder_id=folder_id, is_favorite=True)
        self.db.create_knowledge_card("普通记录", conclusion="其他")

        self.assertEqual(len(self.db.list_knowledge_cards(keyword="事务")), 1)
        self.assertEqual(len(self.db.list_knowledge_cards(folder_id=folder_id)), 1)
        self.assertEqual(len(self.db.list_knowledge_cards(favorite_only=True)), 1)

    def test_update_and_delete_card(self):
        card_id = self.db.create_knowledge_card("旧标题")

        updated = self.db.update_knowledge_card(
            card_id, title="新标题", highlight="重点", conclusion="结论", notes="备注", is_favorite=True
        )

        self.assertEqual(updated["title"], "新标题")
        self.assertEqual(updated["highlight"], "重点")
        self.assertTrue(updated["is_favorite"])
        self.assertTrue(self.db.delete_knowledge_card(card_id))
        self.assertIsNone(self.db.get_knowledge_card(card_id))

    def test_source_snapshot_survives_document_deletion(self):
        card_id = self.db.create_knowledge_card(
            "保留引用",
            source={
                "document_id": self.doc_id,
                "chunk_id": self.chunk_id,
                "original_name": "guide.pdf",
                "file_path": "/docs/guide.pdf",
                "chunk_index": 2,
                "snippet": "事务保证一致性。",
            },
        )

        self.db.delete_document(self.doc_id)

        source = self.db.get_knowledge_card(card_id)["sources"][0]
        self.assertIsNone(source["document_id"])
        self.assertIsNone(source["chunk_id"])
        self.assertEqual(source["source_name"], "guide.pdf")
        self.assertEqual(source["excerpt"], "事务保证一致性。")

    def test_card_relations_are_undirected_idempotent_and_not_self_links(self):
        first = self.db.create_knowledge_card("第一张")
        second = self.db.create_knowledge_card("第二张")

        with self.assertRaises(ValueError):
            self.db.add_card_relation(first, first)
        self.assertTrue(self.db.add_card_relation(first, second))
        self.assertTrue(self.db.add_card_relation(second, first))
        self.assertEqual(self.db.get_knowledge_card(first)["related_cards"][0]["id"], second)
        self.assertTrue(self.db.remove_card_relation(second, first))
        self.assertEqual(self.db.get_knowledge_card(first)["related_cards"], [])


if __name__ == "__main__":
    unittest.main()
