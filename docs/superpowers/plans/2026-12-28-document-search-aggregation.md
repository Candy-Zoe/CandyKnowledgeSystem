# 文档级检索聚合 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将检索结果从分块级重复列表升级为按文档聚合的一行一文件，并让大知识库元数据查询按批次执行。

**Architecture:** 保留 `DatabaseManager.search_content` 的分块级兼容行为，新增 `search_documents` 作为文档级检索接口。数据库层先复用现有关键词筛选和相关度计算，再在核心层将命中分块聚合成文档结果；GUI 使用文档结果列表，详情窗口继续通过分块 ID 获取上下文和 PDF 页面预览。

**Tech Stack:** Python、SQLite/FTS5、PySide6、unittest。

**Spec:** `docs/superpowers/specs/2026-12-28-document-search-aggregation-design.md`

## Global Constraints

- 不引入向量数据库、Embedding 或外部搜索服务。
- 不改变分块算法、解析器和原始文件内容。
- 旧的 `search_content` 调用方继续可用，旧数据库无需迁移。
- 元数据查询批次大小固定为 500。
- 继续保持白底黑字主题和现有 PDF 页面预览能力。

## Review Focus

- 同一文档命中多个分块时，分页和“加载更多”不能重复文档或提前耗尽：由 `tests/test_search_experience.py` 的聚合分页测试覆盖。
- 只有文件名命中、没有内容分块命中时，结果仍要出现且命中分块数为 0：由同文件测试覆盖。
- 一个文档在多个分块和多个页命中时，页码、关键词和来源必须去重合并：由聚合字段测试覆盖。
- 超过 500 个文档 ID 时标签和收藏查询不能触发 SQLite 参数限制：由元数据批次测试覆盖。
- 旧分块级结果和旧导出调用不能因新增字段失败：由服务兼容测试和导出回归测试覆盖。

### Task 1: 增加文档级搜索核心接口

**Files:**
- Modify: `core/database.py`
- Modify: `tests/test_search_experience.py`

**Interfaces:**
- Consumes: existing `DatabaseManager.search_content` filtering, scoring, metadata, and page inference helpers.
- Produces: `DatabaseManager.search_documents(keywords, kb_id=None, match_mode="all", limit=500, file_types=None, offset=0, sort_by="relevance", tag=None, favorite_only=False) -> list[dict]`.

- [ ] **Step 1: Write failing tests**

  Add tests for `search_documents` where one document has three matching chunks and another has one. Assert one row per document, `matched_chunk_count`, maximum `relevance_score`, sorted unique `matched_pages`, unioned `matched_terms` and `match_sources`, and representative `snippet` from the highest-scoring chunk.

  Add a filename-only document test. Assert it is returned with `matched_chunk_count == 0`, `match_sources == ["filename"]`, and a filename-hit snippet.

  Add document-level pagination tests with `limit=1` and `offset=0/1`. Assert each page contains a different `document_id` and no duplicate document appears across pages.

- [ ] **Step 2: Run the focused tests and verify they fail**

  Run: `python -m unittest tests.test_search_experience -v`

  Expected: FAIL because `DatabaseManager.search_documents` does not exist.

- [ ] **Step 3: Implement `DatabaseManager.search_documents(...) -> list[dict]`**

  Reuse the existing search candidate and scoring path, then group rows by `document_id`. For each group, retain the highest-scoring chunk as the representative, copy document metadata, count matching chunks, merge non-empty page numbers in ascending order, and merge matched terms and sources while preserving stable order. Put the matching chunk summaries in a `chunks` list with `id`, `chunk_index`, `page_number`, `relevance_score`, `matched_terms`, `match_sources`, `snippet`, and `content`.

  Apply document sorting after aggregation: relevance uses `-relevance_score`, `-matched_chunk_count`, then lowercase filename; filename uses lowercase filename, then `-relevance_score`. Apply `offset` and `limit` only after aggregation. Keep filename-only matches as document rows with an empty `chunks` list.

- [ ] **Step 4: Run the focused tests and verify they pass**

  Run: `python -m unittest tests.test_search_experience -v`

  Expected: PASS, including document-level pagination and filename-only coverage.

- [ ] **Step 5: Commit the focused core change**

  ```bash
  git add -- core/database.py tests/test_search_experience.py
  git commit -m "add document-level search aggregation"
  ```

### Task 2: Make metadata enrichment safe for large result sets

**Files:**
- Modify: `core/database.py`
- Modify: `tests/test_search_experience.py`

**Interfaces:**
- Consumes: existing `_get_document_metadata_map(conn, document_ids)` callers.
- Produces: same metadata mapping and field values, but with batched SQL queries.

- [ ] **Step 1: Write a failing batch test**

  Create more than 500 document IDs with tags and annotations, call the metadata helper, and assert every document has the expected tag, note, and favorite state.

- [ ] **Step 2: Run the focused test and verify the current implementation is unsafe**

  Run: `python -m unittest tests.test_search_experience.SearchExperienceTests.test_document_metadata_is_loaded_in_batches -v`

  Expected: the test should exercise more than one batch; if the local SQLite build accepts the larger parameter list, keep the test as a regression guard and confirm the query spy sees multiple batches after implementation.

- [ ] **Step 3: Implement batched `_get_document_metadata_map`**

  Split IDs into slices of exactly 500, execute the existing tag and annotation queries once per slice, merge into one mapping, and preserve the existing `tags` string ordering and default values.

- [ ] **Step 4: Run all search tests**

  Run: `python -m unittest tests.test_search_experience -v`

  Expected: PASS, including aggregation and multi-batch metadata coverage.

- [ ] **Step 5: Commit the batching change**

  ```bash
  git add -- core/database.py tests/test_search_experience.py
  git commit -m "batch document metadata queries"
  ```

### Task 3: Expose document-level search through the application service and export layer

**Files:**
- Modify: `core/knowledge_base_service.py`
- Modify: `core/export_service.py`
- Modify: `tests/test_knowledge_base_service.py`
- Modify: `tests/test_result_export.py`

**Interfaces:**
- Consumes: `DatabaseManager.search_documents(...)` from Task 1.
- Produces: `KnowledgeBaseService.search_documents(...) -> list[dict]`; export normalization that accepts both document-level and legacy chunk-level result dictionaries.

- [ ] **Step 1: Write failing service and export tests**

  Add a service-boundary test asserting all search filters and pagination arguments are forwarded to `database.search_documents`.

  Add an export test with `matched_chunk_count` and `matched_pages`, asserting CSV/Markdown/text output contains “命中分块” and the joined page list. Keep the existing legacy result export test unchanged.

- [ ] **Step 2: Run focused tests and verify they fail**

  Run: `python -m unittest tests.test_knowledge_base_service tests.test_result_export -v`

  Expected: FAIL because the service method and new export fields do not exist.

- [ ] **Step 3: Implement the service wrapper and backward-compatible export fields**

  Add `KnowledgeBaseService.search_documents` with the same arguments as the database method. Extend `ResultExportService` with document count and joined page fields, using legacy `page_number` and a default count of 1 when those fields are absent.

- [ ] **Step 4: Run focused tests and verify they pass**

  Run: `python -m unittest tests.test_knowledge_base_service tests.test_result_export -v`

  Expected: PASS for new and existing export behavior.

- [ ] **Step 5: Commit the service/export change**

  ```bash
  git add -- core/knowledge_base_service.py core/export_service.py tests/test_knowledge_base_service.py tests/test_result_export.py
  git commit -m "expose aggregated search results"
  ```

### Task 4: Update the search page for document rows and multi-hit detail preview

**Files:**
- Modify: `gui/pages/search_page.py`
- Modify: `tests/test_search_page_controls.py`

**Interfaces:**
- Consumes: `KnowledgeBaseService.search_documents(...)` and document result fields from Tasks 1 and 3.
- Produces: one table row per document, a preview that opens the representative hit, and a detail dialog that can select among all hit chunks.

- [ ] **Step 1: Write failing GUI tests**

  Add a fake service returning one document with two hit chunks. Assert the page calls `search_documents`, renders the “命中分块” and “页码” columns, displays the aggregated count/page text, and keeps one table row.

  Add a dialog test asserting a multi-hit document exposes a chunk selector and updates the displayed context when the selected chunk changes. Add a filename-only result test asserting the dialog remains usable without a hit chunk.

- [ ] **Step 2: Run the focused GUI tests and verify they fail**

  Run: `python -m unittest tests.test_search_page_controls -v`

  Expected: FAIL because the page still calls `search_content` and has chunk-level columns only.

- [ ] **Step 3: Implement document-row rendering and detail selection**

  Change `_fetch_results` to call `search_documents`, keep `search_offset` in document units, and update the status text to count documents. Render `matched_chunk_count` and the joined `matched_pages` values. Keep existing filters, load-more, export, preview, and original-file buttons.

  Add a `DocumentSearchResultDialog` in `gui/pages/search_page.py` with constructor `(result: dict, service, keywords=None, parent=None)`. It should list `result["chunks"]`, load selected chunk context through `service.get_chunk_context`, reuse `SearchResultDialog` formatting/highlighting and PDF opening behavior, and fall back to the document-level path/snippet for filename-only results.

- [ ] **Step 4: Run focused GUI tests and verify they pass**

  Run: `python -m unittest tests.test_search_page_controls -v`

  Expected: PASS with one row per document and working multi-hit selection.

- [ ] **Step 5: Commit the GUI change**

  ```bash
  git add -- gui/pages/search_page.py tests/test_search_page_controls.py
  git commit -m "display aggregated document search results"
  ```

### Task 5: Update Chinese documentation and run the complete verification suite

**Files:**
- Modify: `docs/项目中文说明.md`
- Modify: `tests/test_gui_service_boundaries.py` only if a new public GUI class needs boundary coverage.

- [ ] **Step 1: Document the new search behavior**

  Explain document-level rows, hit counts, page lists, multi-hit detail preview, filename-only matches, and the fact that pagination is document-based.

- [ ] **Step 2: Run the full verification suite**

  Run: `python -m unittest discover -s tests -q`

  Expected: all tests pass.

  Run: `python -m py_compile core/database.py core/knowledge_base_service.py core/export_service.py gui/pages/search_page.py`

  Expected: no output and exit code 0.

  Run a PySide6 offscreen smoke check that constructs `SearchPage`, verifies the new headers, and exercises a fake aggregated result.

  Expected: page construction and result rendering complete without exception.

  Run: `git diff --check`

  Expected: no whitespace errors.

- [ ] **Step 3: Commit documentation and final focused changes**

  ```bash
  git add -- docs/项目中文说明.md
  git commit -m "document aggregated search experience"
  ```

