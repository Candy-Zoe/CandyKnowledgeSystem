import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager
from core.knowledge_base_service import KnowledgeBaseService


class KnowledgeBaseUpgradeTests(unittest.TestCase):
    def test_update_knowledge_base_trims_name_and_persists_description(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = DatabaseManager(str(Path(temp_dir) / "knowledge.db"))
            kb_id = database.create_knowledge_base("旧名称", "旧说明")

            updated = database.update_knowledge_base(kb_id, " 新名称 ", "新说明")

            self.assertEqual(updated["name"], "新名称")
            self.assertEqual(updated["description"], "新说明")
            stored = next(item for item in database.list_knowledge_bases() if item["id"] == kb_id)
            self.assertEqual(stored["name"], "新名称")
            self.assertEqual(stored["description"], "新说明")

    def test_update_knowledge_base_rejects_blank_name(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = DatabaseManager(str(Path(temp_dir) / "knowledge.db"))
            kb_id = database.create_knowledge_base("有效名称")

            with self.assertRaises(ValueError):
                database.update_knowledge_base(kb_id, "   ", "说明")

    def test_editing_default_knowledge_base_keeps_document_association(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = DatabaseManager(str(Path(temp_dir) / "knowledge.db"))
            doc_id = database.create_document("a.md", "a.md", "md", 10, "/tmp/a.md")

            database.update_knowledge_base(1, "我的默认库", "默认说明")

            stats = database.get_knowledge_base_stats(1)
            self.assertEqual(stats["document_count"], 1)
            self.assertEqual(database.get_document(doc_id)["kb_id"], 1)

    def test_knowledge_base_stats_include_documents_chunks_size_and_status(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = DatabaseManager(str(Path(temp_dir) / "knowledge.db"))
            kb_id = database.create_knowledge_base("研发资料")
            completed_id = database.create_document(
                "a.md", "a.md", "md", 120, "/tmp/a.md", kb_id
            )
            failed_id = database.create_document(
                "b.pdf", "b.pdf", "pdf", 80, "/tmp/b.pdf", kb_id
            )
            database.create_chunks(
                completed_id,
                [
                    {"chunk_index": 0, "content": "one", "token_count": 1},
                    {"chunk_index": 1, "content": "two", "token_count": 1},
                ],
            )
            database.update_document_chunks(completed_id, 2)
            database.update_document_status(completed_id, "completed")
            database.update_document_status(failed_id, "failed", "parse error")

            stats = database.get_knowledge_base_stats(kb_id)

            self.assertEqual(stats["document_count"], 2)
            self.assertEqual(stats["chunk_count"], 2)
            self.assertEqual(stats["total_size"], 200)
            self.assertEqual(stats["completed_count"], 1)
            self.assertEqual(stats["failed_count"], 1)

    def test_list_knowledge_bases_exposes_aggregated_stats(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database = DatabaseManager(str(Path(temp_dir) / "knowledge.db"))
            kb_id = database.create_knowledge_base("研发资料")
            doc_id = database.create_document(
                "a.md", "a.md", "md", 10, "/tmp/a.md", kb_id
            )
            database.create_chunks(
                doc_id, [{"chunk_index": 0, "content": "one", "token_count": 1}]
            )
            database.update_document_chunks(doc_id, 1)
            database.update_document_status(doc_id, "completed")

            row = next(item for item in database.list_knowledge_bases() if item["id"] == kb_id)

            self.assertEqual(row["document_count"], 1)
            self.assertEqual(row["chunk_count"], 1)
            self.assertEqual(row["completed_count"], 1)

    def test_service_exposes_knowledge_base_stats(self):
        class DatabaseStub:
            def get_knowledge_base_stats(self, kb_id):
                return {"kb_id": kb_id, "document_count": 3}

        service = KnowledgeBaseService(DatabaseStub())

        self.assertEqual(
            service.get_knowledge_base_stats(7),
            {"kb_id": 7, "document_count": 3},
        )


class WhiteThemeTests(unittest.TestCase):
    def test_application_theme_is_white_background_black_text(self):
        from gui.styles import WHITE_THEME

        self.assertIn("background-color: #ffffff", WHITE_THEME.lower())
        self.assertIn("color: #111827", WHITE_THEME.lower())

    def test_legacy_dark_palette_is_not_left_in_gui_sources(self):
        gui_dir = Path(__file__).resolve().parents[1] / "gui"
        source = "\n".join(
            path.read_text(encoding="utf-8")
            for path in gui_dir.rglob("*.py")
        ).lower()

        for color in ("#1e1e2e", "#181825", "#313244", "#cdd6f4"):
            self.assertNotIn(color, source)


if __name__ == "__main__":
    unittest.main()
