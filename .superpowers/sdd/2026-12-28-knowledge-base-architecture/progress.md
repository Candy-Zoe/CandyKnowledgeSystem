# SDD ledger — plan: docs/superpowers/plans/2026-12-28-knowledge-base-architecture.md

Setup: branch `codex/knowledge-base-architecture`; Bash helper scripts are unavailable in the Windows sandbox, so task briefs and completion records are maintained manually in this ledger.

Pre-flight: Task 1 produces `IngestionService.ingest_file(s)` consumed by Task 2; Task 3 produces `KnowledgeBaseService` consumed by Task 4. No interface conflicts found.

Task 1: complete — tests: `python -m unittest tests.test_ingestion_service -v` → exit 0, 5 tests passed.
Task 2: complete — tests: `python -m unittest tests.test_upload_worker tests.test_ingestion_service -v` → exit 0, 8 tests passed; `py_compile` passed.
Task 3: complete — tests: `python -m unittest tests.test_knowledge_base_service tests.test_upload_worker tests.test_ingestion_service -v` → exit 0, 11 tests passed; `py_compile` passed.
Task 4: complete — tests: `python -m unittest tests.test_gui_service_boundaries -v` → exit 0, 1 test passed; all changed GUI files compiled.

Ruling: moved service construction into `core/service_factory.py` instead of keeping database construction in the worker — the architecture acceptance criterion requires GUI pages and workers not to import `DatabaseManager`; the cost if wrong is one additional composition module.
Ruling: included `gui/pages/upload_page.py` in the service-boundary migration — it also directly accessed `DatabaseManager`, and leaving it unchanged would violate the same boundary; the cost if wrong is touching one extra GUI file in the first round.

Final review: self-review (no subagent tool) — no Critical or Important findings. Fixed lazy page-service initialization after review; regression test RED→GREEN, full suite 13/13, compile and GUI-boundary checks passed.
Task 5: complete — tests: `python -m unittest discover -s tests -v` → exit 0, 13 tests passed; `py_compile`, `rg` GUI database-boundary check, and `git diff --check` passed.

Round 3 performance diagnosis: benchmark and cProfile evidence identified repeated tokenization in long semantic sections and an unnecessary full-text meaningful-ratio scan for code files. Database initialization, search fallback, and per-result garbage collection were measured but were not current dominant bottlenecks, so they were left unchanged to avoid speculative behavior changes.
Round 3: complete — added regression tests in `tests/test_performance_optimizations.py`; optimized `DocumentParser._check_quality` and `TextProcessor._chunk_semantic`; full suite `python -m unittest discover -s tests -v` → exit 0, 15 tests passed; `py_compile`, `git diff --check`, and GUI database-boundary check passed.
Final review: self-review of the two optimized paths — existing audio/video and document quality rules remain unchanged; semantic chunk indices are still reassigned after expansion; no Critical or Important findings.

Round 4 search design: selected联合关键词检索 instead of vector retrieval because it expands recall without new model/index dependencies and preserves existing SQLite data. Added design/spec and implementation plan under `docs/superpowers/`.
Round 4: complete — added search regression tests for filename/substring recall, all/any matching, relevance ordering and file-type filtering; expanded `DatabaseManager`/`KnowledgeBaseService`; enhanced `SearchPage` result statistics, filters, relevance, match source and preview metadata; full suite `python -m unittest discover -s tests -v` → exit 0, 20 tests passed; PySide6 offscreen smoke, `py_compile`, `git diff --check`, and GUI database-boundary check passed.
Final review: self-review (no subagent tool) — legacy search parameters remain compatible, existing result fields are retained, and the new fields are additive. No Critical or Important findings.

Round 5 diagnosis: cProfile on a 120-page PDF showed per-page PyMuPDF `find_tables()` consuming about 0.53s of a 0.60s parse; the existing 100ms page sleep also added linear delay. Search UX review found that external local-PDF URL fragments are not reliable for Windows default readers.
Round 5: complete — added PDF fast-mode settings, optional table extraction, page-number metadata, inline selected-result preview, and an internal PDF page renderer with system-open fallback; full suite `python -m unittest discover -s tests -v` → exit 0, 23 tests passed; 120-page benchmark changed from about 603ms to 37ms; PySide6 offscreen smoke, `py_compile`, and `git diff --check` passed.
Final review: self-review (no subagent tool) — table extraction remains available through an explicit setting, legacy parser arguments remain compatible, preview loading is limited to selected context, and PDF page indexing is one-based. No Critical or Important findings.

Round 6: added regression coverage in `tests/test_kb_upgrade_and_theme.py` for knowledge-base aggregates and the light-theme contract. `DatabaseManager.create_chunks` now uses `executemany` and returns persisted chunk IDs in chunk order, reducing SQLite round trips during large imports. `list_knowledge_bases` now includes document count, chunk count, total size, completed count and failed count; `get_knowledge_base_stats` is exposed through `KnowledgeBaseService`. The knowledge-base UI displays those metrics and prevents deleting the default knowledge base. Replaced the dark palette in the application, navigation, upload, documents, search and knowledge-base pages with a consistent white-background/black-text theme; `DARK_THEME` remains an alias for compatibility. Removed per-file `gc.collect()` from the upload worker because forced collection added avoidable batch overhead.

Round 7: added same-batch and completed-document import deduplication, upload cancellation/result summaries/failed-item retry, and paginated search with relevance or filename sorting. Added design and implementation plan under `docs/superpowers/`; focused tests covered the new behavior before implementation.
