import tempfile
import unittest
from pathlib import Path

from core.database import DatabaseManager


class SearchExperienceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = DatabaseManager(str(Path(self.temp_dir.name) / "search.db"))

        self.title_only_id = self.database.create_document(
            "architecture.md",
            "架构设计.md",
            "md",
            100,
            "C:/docs/architecture.md",
        )
        self.high_relevance_id = self.database.create_document(
            "python-high.md",
            "z-python-high.md",
            "md",
            100,
            "C:/docs/python-high.md",
        )
        self.low_relevance_id = self.database.create_document(
            "python-low.md",
            "a-python-low.md",
            "md",
            100,
            "C:/docs/python-low.md",
        )
        self.pdf_id = self.database.create_document(
            "python.pdf",
            "python-reference.pdf",
            "pdf",
            100,
            "C:/docs/python-reference.pdf",
        )

        self.database.create_chunks(
            self.title_only_id,
            [{"chunk_index": 0, "content": "系统分层与服务边界说明", "token_count": 8}],
        )
        self.database.create_chunks(
            self.high_relevance_id,
            [{"chunk_index": 0, "content": "Python Python Python 数据处理", "token_count": 8}],
        )
        self.database.create_chunks(
            self.low_relevance_id,
            [{"chunk_index": 0, "content": "Python 基础语法", "token_count": 4}],
        )
        self.database.create_chunks(
            self.pdf_id,
            [{"chunk_index": 0, "content": "Python PDF 参考资料", "token_count": 5}],
        )
        self.database.set_document_tags(self.high_relevance_id, ["python", "重点"])
        self.database.set_document_favorite(self.high_relevance_id, True)
        self.database.set_document_tags(self.pdf_id, ["参考"])
        self.database.set_document_favorite(self.pdf_id, True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_search_matches_filename_and_returns_match_metadata(self):
        results = self.database.search_content("架构")

        self.assertEqual([result["document_id"] for result in results], [self.title_only_id])
        self.assertIn("filename", results[0]["match_sources"])
        self.assertEqual(results[0]["matched_terms"], ["架构"])
        self.assertIn("文件名命中", results[0]["snippet"])

    def test_search_ranks_more_relevant_results_first(self):
        results = self.database.search_content("Python")

        result_ids = [result["document_id"] for result in results]
        self.assertLess(result_ids.index(self.high_relevance_id), result_ids.index(self.low_relevance_id))
        self.assertGreaterEqual(results[0]["relevance_score"], results[1]["relevance_score"])

    def test_search_supports_file_type_filter_and_any_mode(self):
        results = self.database.search_content(
            "Python 不存在的词",
            match_mode="any",
            file_types=["pdf"],
        )

        self.assertEqual([result["document_id"] for result in results], [self.pdf_id])

    def test_search_all_mode_requires_each_term_across_title_or_content(self):
        results = self.database.search_content("架构 分层", match_mode="all")

        self.assertEqual([result["document_id"] for result in results], [self.title_only_id])

    def test_search_pagination_returns_non_overlapping_results(self):
        first_page = self.database.search_content("Python", limit=1, offset=0)
        second_page = self.database.search_content("Python", limit=1, offset=1)

        self.assertEqual(len(first_page), 1)
        self.assertEqual(len(second_page), 1)
        self.assertNotEqual(first_page[0]["id"], second_page[0]["id"])

    def test_search_can_sort_by_filename(self):
        results = self.database.search_content("Python", sort_by="filename")

        self.assertEqual(results[0]["original_name"], "a-python-low.md")

    def test_search_can_filter_by_tag_and_returns_asset_metadata(self):
        results = self.database.search_content("Python", tag="python")

        self.assertEqual([result["document_id"] for result in results], [self.high_relevance_id])
        self.assertEqual(results[0]["tags"], "python, 重点")
        self.assertTrue(results[0]["is_favorite"])

    def test_search_can_filter_to_favorites(self):
        results = self.database.search_content("Python", favorite_only=True)

        self.assertEqual(
            {result["document_id"] for result in results},
            {self.high_relevance_id, self.pdf_id},
        )


if __name__ == "__main__":
    unittest.main()
