import unittest

from core.document_parser import DocumentParser
from core.text_processor import TextProcessor


class QualityCheckPerformanceTests(unittest.TestCase):
    def test_code_quality_check_skips_unused_meaningful_ratio_scan(self):
        class TrackingParser(DocumentParser):
            def _calc_meaningful_ratio(self, text):
                raise AssertionError("code quality checks should not scan the full text")

        parser = TrackingParser()

        result = parser._check_quality("def build_index():\n    return True\n", "py")

        self.assertEqual(result["level"], "medium")


class SemanticChunkingPerformanceTests(unittest.TestCase):
    def test_long_semantic_section_is_tokenized_once(self):
        processor = TextProcessor(chunk_size=64, chunk_overlap=8, strategy="semantic")

        class CountingTokenizer:
            def __init__(self, tokenizer):
                self.tokenizer = tokenizer
                self.encode_calls = 0

            def encode(self, text):
                self.encode_calls += 1
                return self.tokenizer.encode(text)

            def decode(self, tokens):
                return self.tokenizer.decode(tokens)

        tokenizer = CountingTokenizer(processor.tokenizer)
        processor.tokenizer = tokenizer

        chunks = processor.chunk_text("performance " * 300)

        self.assertGreater(len(chunks), 1)
        self.assertEqual(tokenizer.encode_calls, 1)


if __name__ == "__main__":
    unittest.main()
