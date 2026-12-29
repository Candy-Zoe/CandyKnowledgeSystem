import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager
from core.knowledge_base_service import KnowledgeBaseService
from core.knowledge_card_service import KnowledgeCardService


class KnowledgeCardServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(str(Path(self.temp_dir.name) / "cards.db"))
        self.service = KnowledgeCardService(self.db)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_search_result_becomes_card_with_source_mapping(self):
        result = {
            "original_name": "guide.pdf",
            "file_path": "/docs/guide.pdf",
            "document_id": 10,
            "id": 20,
            "page_number": 4,
            "chunk_index": 3,
            "snippet": "事务保证一致性。",
        }

        card_id = self.service.create_card_from_search_result(
            result, title="事务一致性", conclusion="保持一组操作的一致性"
        )
        card = self.service.get_card(card_id)

        self.assertEqual(card["title"], "事务一致性")
        self.assertEqual(card["conclusion"], "保持一组操作的一致性")
        self.assertEqual(card["sources"][0]["source_name"], "guide.pdf")
        self.assertEqual(card["sources"][0]["chunk_id"], 20)
        self.assertEqual(card["sources"][0]["page_number"], 4)

    def test_aggregated_search_result_keeps_first_matched_page_and_chunk(self):
        result = {
            "original_name": "guide.pdf",
            "file_path": "/docs/guide.pdf",
            "document_id": 10,
            "matched_pages": [7],
            "snippet": "聚合命中片段",
            "chunks": [{
                "id": 20,
                "chunk_index": 5,
                "page_number": 7,
                "snippet": "聚合命中片段",
            }],
        }

        card_id = self.service.create_card_from_search_result(result, title="聚合卡片")
        source = self.service.get_card(card_id)["sources"][0]

        self.assertEqual(source["chunk_id"], 20)
        self.assertEqual(source["chunk_index"], 5)
        self.assertEqual(source["page_number"], 7)

    def test_card_markdown_contains_content_sources_and_related_titles(self):
        folder_id = self.service.create_folder("数据库")
        first = self.service.create_card(
            "事务一致性", highlight="重点片段", conclusion="结论内容", notes="个人备注", folder_id=folder_id,
            source={"source_name": "guide.pdf", "source_path": "/docs/guide.pdf", "page_number": 4, "excerpt": "重点片段"},
        )
        second = self.service.create_card("隔离级别", conclusion="补充概念")
        self.service.add_relation(first, second)

        markdown = self.service.export_card_markdown(first)

        self.assertIn("# 事务一致性", markdown)
        self.assertIn("## 结论", markdown)
        self.assertIn("结论内容", markdown)
        self.assertIn("## 重点片段", markdown)
        self.assertIn("个人备注", markdown)
        self.assertIn("guide.pdf", markdown)
        self.assertIn("第 4 页", markdown)
        self.assertIn("隔离级别", markdown)

    def test_folder_markdown_only_contains_cards_in_folder(self):
        folder_id = self.service.create_folder("专题")
        self.service.create_card("专题卡片", folder_id=folder_id)
        self.service.create_card("其他卡片")

        markdown = self.service.export_folder_markdown(folder_id)

        self.assertIn("# 专题", markdown)
        self.assertIn("专题卡片", markdown)
        self.assertNotIn("其他卡片", markdown)

    def test_knowledge_base_service_exposes_card_creation_proxy(self):
        service = KnowledgeBaseService(self.db)

        card_id = service.create_knowledge_card("通过代理创建")

        self.assertEqual(service.get_knowledge_card(card_id)["title"], "通过代理创建")


if __name__ == "__main__":
    unittest.main()
