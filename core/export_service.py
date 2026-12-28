"""Export search results to portable, dependency-free formats."""

import csv
from pathlib import Path


class ResultExportService:
    HEADERS = ["文件名", "类型", "页码", "命中分块", "相关度", "命中词", "摘要", "原文路径"]

    @classmethod
    def export(cls, results, output_path, file_format) -> int:
        fmt = str(file_format or "").lower().lstrip(".")
        if fmt not in {"md", "txt", "csv"}:
            raise ValueError("仅支持 md、txt、csv 格式")
        rows = [cls._normalize(result) for result in (results or [])]
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "csv":
            cls._write_csv(path, rows)
        elif fmt == "md":
            cls._write_markdown(path, rows)
        else:
            cls._write_text(path, rows)
        return len(rows)

    @staticmethod
    def _normalize(result):
        pages = result.get("matched_pages")
        if pages:
            page = ", ".join(str(value) for value in pages)
        else:
            page = result.get("page_number") or "-"
        matched_chunk_count = result.get("matched_chunk_count")
        if matched_chunk_count is None:
            matched_chunk_count = 1 if result.get("id") is not None else 0
        score = result.get("relevance_score")
        if score is None:
            score = "-"
        else:
            score = f"{float(score):.1f}"
        return {
            "文件名": result.get("original_name", ""),
            "类型": result.get("file_type", ""),
            "页码": str(page),
            "命中分块": str(matched_chunk_count),
            "相关度": str(score),
            "命中词": ", ".join(result.get("matched_terms") or []),
            "摘要": result.get("snippet") or result.get("content", ""),
            "原文路径": result.get("file_path", ""),
        }

    @classmethod
    def _write_csv(cls, path, rows):
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=cls.HEADERS)
            writer.writeheader()
            writer.writerows(rows)

    @classmethod
    def _write_markdown(cls, path, rows):
        lines = ["# 检索结果", "", "| " + " | ".join(cls.HEADERS) + " |", "| " + " | ".join("---" for _ in cls.HEADERS) + " |"]
        for row in rows:
            values = [str(row[header]).replace("|", "\\|").replace("\n", "<br>") for header in cls.HEADERS]
            lines.append("| " + " | ".join(values) + " |")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    @classmethod
    def _write_text(cls, path, rows):
        blocks = ["检索结果", "========"]
        for index, row in enumerate(rows, 1):
            blocks.extend([
                f"[{index}] {row['文件名']}（{row['类型']}，第 {row['页码']} 页，相关度 {row['相关度']}）",
                f"命中分块：{row['命中分块']}",
                f"命中词：{row['命中词']}",
                f"摘要：{row['摘要']}",
                f"原文路径：{row['原文路径']}",
                "",
            ])
        path.write_text("\n".join(blocks), encoding="utf-8")
