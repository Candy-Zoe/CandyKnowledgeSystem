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

    def test_document_search_aggregates_hits_and_pages_per_document(self):
        document_id = self.database.create_document(
            "python-guide.md",
            "python-guide.md",
            "md",
            100,
            "C:/docs/python-guide.md",
        )
        self.database.create_chunks(
            document_id,
            [
                {"chunk_index": 0, "content": "Python 缓存 [第 2 页]", "token_count": 3},
                {"chunk_index": 1, "content": "Python Python 优化 [第 2 页]", "token_count": 3},
                {"chunk_index": 2, "content": "Python 检索 [第 5 页]", "token_count": 3},
            ],
        )

        results = self.database.search_documents("Python")

        aggregated = next(item for item in results if item["document_id"] == document_id)
        self.assertEqual(aggregated["matched_chunk_count"], 3)
        self.assertEqual(aggregated["matched_pages"], [2, 5])
        self.assertEqual(aggregated["match_sources"], ["content", "filename"])
        self.assertEqual(aggregated["matched_terms"], ["Python"])
        self.assertEqual(len(aggregated["chunks"]), 3)
        self.assertEqual(aggregated["chunks"][0]["document_id"], document_id)
        self.assertEqual(
            aggregated["relevance_score"],
            max(chunk["relevance_score"] for chunk in aggregated["chunks"]),
        )
        self.assertIn("Python Python", aggregated["snippet"])

    def test_document_search_keeps_filename_only_document_without_chunks(self):
        document_id = self.database.create_document(
            "python-empty.md",
            "python-empty.md",
            "md",
            0,
            "C:/docs/python-empty.md",
        )

        results = self.database.search_documents("Python")

        result = next(item for item in results if item["document_id"] == document_id)
        self.assertEqual(result["matched_chunk_count"], 0)
        self.assertEqual(result["chunks"], [])
        self.assertEqual(result["match_sources"], ["filename"])
        self.assertIn("文件名命中", result["snippet"])

    def test_document_search_paginates_unique_documents(self):
        first_page = self.database.search_documents("Python", limit=1, offset=0)
        second_page = self.database.search_documents("Python", limit=1, offset=1)

        self.assertEqual(len(first_page), 1)
        self.assertEqual(len(second_page), 1)
        self.assertNotEqual(first_page[0]["document_id"], second_page[0]["document_id"])

    def test_document_metadata_is_loaded_in_batches(self):
        class RecordingConnection:
            def __init__(self, connection):
                self.connection = connection
                self.parameter_sizes = []

            def execute(self, sql, parameters=()):
                if "document_tags" in sql or "document_annotations" in sql:
                    self.parameter_sizes.append(len(parameters))
                return self.connection.execute(sql, parameters)

        connection = self.database.get_connection()
        recording = RecordingConnection(connection)
        document_ids = list(range(1, 502))

        metadata = DatabaseManager._get_document_metadata_map(recording, document_ids)

        connection.close()
        self.assertEqual(len(metadata), len(document_ids))
        self.assertGreater(len(recording.parameter_sizes), 2)
        self.assertLessEqual(max(recording.parameter_sizes), 500)

    def test_document_search_does_not_let_one_large_document_starve_other_documents(self):
        older_document_id = self.database.create_document(
            "target.md",
            "target.md",
            "md",
            100,
            "C:/docs/target.md",
        )
        self.database.create_chunks(
            older_document_id,
            [{"chunk_index": 0, "content": "Python target", "token_count": 2}],
        )
        large_document_id = self.database.create_document(
            "large.md",
            "large.md",
            "md",
            100,
            "C:/docs/large.md",
        )
        self.database.create_chunks(
            large_document_id,
            [
                {"chunk_index": index, "content": "Python large", "token_count": 2}
                for index in range(5001)
            ],
        )

        results = self.database.search_documents("Python")

        self.assertIn(older_document_id, {item["document_id"] for item in results})

    def test_document_search_returns_metadata_and_has_more(self):
        payload = self.database.search_documents_with_meta("Python", limit=1, offset=0)

        self.assertIn("results", payload)
        self.assertEqual(payload["total"], len(self.database.search_documents("Python")))
        self.assertEqual(len(payload["results"]), 1)
        self.assertTrue(payload["has_more"])
        self.assertGreaterEqual(payload["scanned_documents"], payload["total"])
        self.assertGreaterEqual(payload["duration_ms"], 0)
        self.assertFalse(payload["truncated"])

    def test_document_search_marks_truncated_when_scan_limit_is_reached(self):
        payload = self.database.search_documents_with_meta(
            "Python",
            limit=10,
            max_scan_documents=1,
        )

        self.assertTrue(payload["truncated"])
        self.assertGreaterEqual(payload["scanned_documents"], 1)
        self.assertLessEqual(len(payload["results"]), 10)

    def test_document_search_scans_past_the_legacy_candidate_limit(self):
        oldest_id = self.database.create_document(
            "needle-00000.md",
            "needle-00000.md",
            "md",
            0,
            "C:/docs/needle-00000.md",
        )
        connection = self.database.get_connection()
        connection.executemany(
            """INSERT INTO documents
               (filename, original_name, file_type, file_size, file_path)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (
                    f"needle-{index:05d}.md",
                    f"needle-{index:05d}.md",
                    "md",
                    0,
                    f"C:/docs/needle-{index:05d}.md",
                )
                for index in range(1, 10001)
            ],
        )
        connection.execute(
            """INSERT INTO document_knowledge_bases (document_id, kb_id)
               SELECT id, 1 FROM documents
               WHERE id > ?""",
            (oldest_id,),
        )
        connection.commit()
        connection.close()

        payload = self.database.search_documents_with_meta(
            "needle",
            sort_by="filename",
            limit=1,
            offset=0,
            max_scan_documents=11000,
        )

        self.assertEqual([item["document_id"] for item in payload["results"]], [oldest_id])
        self.assertFalse(payload["truncated"])

    def test_document_search_keeps_all_any_and_filename_matching(self):
        payload = self.database.search_documents_with_meta("架构 分层", match_mode="all")
        self.assertEqual(
            [item["document_id"] for item in payload["results"]],
            [self.title_only_id],
        )

        payload = self.database.search_documents_with_meta(
            "Python 不存在的词",
            match_mode="any",
            file_types=["pdf"],
        )
        self.assertEqual([item["document_id"] for item in payload["results"]], [self.pdf_id])
        self.assertIn("filename", payload["results"][0]["match_sources"])


if __name__ == "__main__":
    unittest.main()
