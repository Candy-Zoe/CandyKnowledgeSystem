import csv
import tempfile
import unittest
from pathlib import Path

from core.export_service import ResultExportService


class ResultExportTests(unittest.TestCase):
    def setUp(self):
        self.results = [{
            "original_name": "设计说明.pdf",
            "file_type": "pdf",
            "page_number": 3,
            "relevance_score": 42.5,
            "matched_terms": ["缓存", "检索"],
            "snippet": "缓存可以提升检索速度",
            "file_path": "D:/docs/设计说明.pdf",
        }]

    def test_all_formats_include_core_search_fields(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            for file_format in ("md", "txt", "csv"):
                path = Path(temp_dir) / f"results.{file_format}"
                self.assertEqual(ResultExportService.export(self.results, path, file_format), 1)
                content = path.read_text(encoding="utf-8-sig")
                for expected in ("设计说明.pdf", "3", "42.5", "缓存", "设计说明.pdf"):
                    self.assertIn(expected, content)

    def test_csv_can_be_read_by_dict_reader(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "results.csv"
            ResultExportService.export(self.results, path, "csv")
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["文件名"], "设计说明.pdf")
            self.assertEqual(rows[0]["页码"], "3")

    def test_document_level_fields_are_exported(self):
        result = {
            "original_name": "聚合结果.pdf",
            "file_type": "pdf",
            "matched_pages": [2, 8],
            "matched_chunk_count": 4,
            "relevance_score": 18.0,
            "matched_terms": ["缓存"],
            "snippet": "缓存命中摘要",
            "file_path": "D:/docs/聚合结果.pdf",
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            for file_format in ("md", "txt", "csv"):
                path = Path(temp_dir) / f"aggregated.{file_format}"
                ResultExportService.export([result], path, file_format)
                content = path.read_text(encoding="utf-8-sig")
                self.assertIn("命中分块", content)
                self.assertIn("4", content)
                self.assertIn("2, 8", content)

    def test_unknown_format_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(ValueError):
                ResultExportService.export([], Path(temp_dir) / "results.json", "json")


if __name__ == "__main__":
    unittest.main()
