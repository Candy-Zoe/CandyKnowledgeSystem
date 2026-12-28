# 检索与文档筛选性能优化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 提升大数据量下的文档检索完整性与响应速度，并将文档管理筛选下沉到数据库。

**Architecture:** 在 `DatabaseManager` 中增加带元数据的文档检索接口，按固定批大小扫描候选文档并在达到安全扫描上限时显式返回 `truncated`；保留旧 `search_documents()` 作为兼容包装。文档列表接口扩展 SQL 筛选参数，由 `KnowledgeBaseService` 透传，搜索页和文档管理页只负责展示与交互。

**Tech Stack:** Python 3、SQLite/FTS5、PySide6、`unittest`、`py_compile`。

**Spec:** `docs/superpowers/specs/2026-12-28-search-and-document-filter-optimization-design.md`

## Global Constraints

- 不引入外部搜索引擎或新的运行时依赖。
- 保留现有关键词、匹配模式、知识库、文件类型、标签、收藏和排序筛选能力。
- 保留 `search_documents()`、`list_documents()`、`list_documents_by_knowledge_base()` 的兼容调用方式。
- 保留 `matched_pages`、`matched_chunk_count`、`chunks`、`representative_chunk_id` 等现有搜索结果字段。
- 继续使用 FTS5 与 `LIKE` 的组合，兼顾英文分词和中文/子串命中。
- 单次检索最多扫描 50,000 个候选文档；触发上限时必须返回 `truncated=True` 并在界面提示。

## Review Focus

- 超过旧 10,000 候选文档范围的命中：应能继续扫描，或明确标记为截断；测试归属 Task 1。
- `all` / `any` 匹配、中文子串、文件名命中和现有相关度排序：应与旧行为一致；测试归属 Task 1。
- 检索分页边界：`offset`、`limit`、`has_more` 不应导致重复或跳过；测试归属 Task 1 和 Task 4。
- 文档列表的 `empty` 状态、空标签、中文标签、收藏筛选和知识库筛选：应在 SQL 层得到正确结果；测试归属 Task 2 和 Task 5。
- 搜索或文档筛选异常：UI 应显示可理解的状态，不应留下不可用的分页/按钮；测试归属 Task 4 和 Task 5。

---

### Task 1: 为自适应文档检索建立回归测试

**Files:**
- Modify: `tests/test_search_experience.py`
- Modify: `tests/test_knowledge_base_service.py`

**Interfaces:**
- Consumes: 现有 `DatabaseManager.search_documents()` 与测试数据库 fixture。
- Produces: 对 `search_documents_with_meta(keywords, ..., max_scan_documents=50000) -> dict` 的行为约束。

- [ ] **Step 1: Write the failing database tests**

增加以下测试：

- `test_document_search_returns_metadata_and_has_more`：构造至少两个命中文档，断言返回值包含 `results`、`total`、`has_more`、`scanned_documents`、`duration_ms`、`truncated`，并断言分页返回与总数一致。
- `test_document_search_marks_truncated_when_scan_limit_is_reached`：传入 `max_scan_documents=1`，断言 `truncated is True`，同时结果仍保持合法文档结构。
- `test_document_search_scans_past_the_legacy_candidate_limit`：构造超过 10,000 个命中文档，查询末页或使用文件名排序定位旧候选窗口之外的文档，断言该文档可以被返回。
- `test_document_search_keeps_all_any_and_filename_matching`：继续覆盖 `all`、`any`、文件名命中、中文子串和已有相关度字段。

在服务测试中增加 `test_search_documents_with_meta_passes_all_arguments`，断言服务层完整透传关键词、分页、筛选和 `max_scan_documents`。

- [ ] **Step 2: Run the focused tests and verify they fail**

Run: `python -m unittest tests.test_search_experience tests.test_knowledge_base_service -v`

Expected: FAIL because `search_documents_with_meta` and its service wrapper do not exist yet.

- [ ] **Step 3: Commit the failing tests**

```bash
git add tests/test_search_experience.py tests/test_knowledge_base_service.py
git commit -m "test adaptive document search and metadata"
```

### Task 2: 实现数据库级自适应检索和文档筛选

**Files:**
- Modify: `core/database.py`
- Modify: `tests/test_search_experience.py`
- Modify: `tests/test_document_metadata.py`

**Interfaces:**
- Consumes: Task 1 的检索测试和现有 SQLite schema。
- Produces:
  - `search_documents_with_meta(keywords, kb_id=None, match_mode="all", limit=500, file_types=None, offset=0, sort_by="relevance", tag=None, favorite_only=False, max_scan_documents=50000) -> dict`
  - `search_documents(...) -> list` 继续存在，内部返回新接口的 `results`。
  - `list_documents(status=None, kb_id=None, keyword=None, tag=None, file_type=None, favorite_only=False, limit=None, offset=0) -> list`
  - `list_documents_by_knowledge_base(kb_id, **filters) -> list` 继续兼容原有单参数调用。

- [ ] **Step 1: Add failing document-list filter tests**

在 `tests/test_document_metadata.py` 增加：

- `test_list_documents_filters_keyword_tag_status_type_and_favorite_in_sql_contract`：创建不同文件名、类型、标签、状态和收藏状态的文档，分别调用筛选参数，断言只返回匹配文档。
- `test_list_documents_supports_empty_status_and_pagination`：断言 `status="empty"` 只匹配已完成且 `total_chunks=0` 的文档，并验证 `limit`/`offset`。
- `test_list_documents_by_knowledge_base_accepts_filters`：断言知识库筛选与标签/收藏筛选可以组合。

- [ ] **Step 2: Implement `search_documents_with_meta()`**

在 `core/database.py` 中提取当前文档聚合逻辑，改为每批最多 500 个候选文档 ID：

- 保留当前 SQL 条件构造和 FTS5/`LIKE` 匹配逻辑。
- 使用文档 ID 游标或稳定批次读取候选 ID，直到候选耗尽或扫描达到 `max_scan_documents`。
- 每批加载命中分块并复用现有字段聚合、摘要生成、页码提取和相关度计算。
- 扫描结束后统一排序，计算 `total`、`has_more`、`scanned_documents`、`duration_ms` 和 `truncated`，返回字典。
- `max_scan_documents` 最小取 1，最大取 50,000；非法值回退到 50,000。
- `search_documents()` 只返回新方法的 `results`，保持旧调用方兼容。

- [ ] **Step 3: Implement SQL-level document list filtering**

扩展 `list_documents()` 的可选参数，在 SQL 中处理：

- `keyword`：文件名 `LIKE` 匹配。
- `tag`：通过 `EXISTS` 匹配 `document_tags.tag`。
- `file_type`：标准化扩展名后匹配 `file_type`。
- `favorite_only`：通过 `EXISTS` 匹配 `document_annotations.is_favorite=1`。
- `status="empty"`：组合 `status='completed' AND total_chunks=0`；其他状态保持等值匹配。
- `kb_id`：通过 `document_knowledge_bases` 关联筛选。
- `limit` / `offset`：仅在传入时追加分页。

保持原有知识库名称聚合和元数据附加逻辑不变；`list_documents_by_knowledge_base()` 调用同一实现并合并 `kb_id`。

- [ ] **Step 4: Run focused tests and verify they pass**

Run: `python -m unittest tests.test_search_experience tests.test_document_metadata tests.test_knowledge_base_service -v`

Expected: PASS。

- [ ] **Step 5: Commit database and service-layer changes**

```bash
git add core/database.py tests/test_search_experience.py tests/test_document_metadata.py
git commit -m "optimize adaptive search and document filters"
```

### Task 3: 暴露服务层接口

**Files:**
- Modify: `core/knowledge_base_service.py`
- Modify: `tests/test_knowledge_base_service.py`

**Interfaces:**
- Consumes: Task 2 的数据库方法。
- Produces: `KnowledgeBaseService.search_documents_with_meta(...) -> dict`，以及带筛选参数的 `list_documents(...)` / `list_documents_by_knowledge_base(...)`。

- [ ] **Step 1: Extend service tests**

断言服务层不修改参数含义，完整透传 `max_scan_documents`、`keyword`、`tag`、`file_type`、`favorite_only`、`limit` 和 `offset`。

- [ ] **Step 2: Implement the thin service wrappers**

只做参数透传，不在服务层重新过滤或排序，保持数据库层作为唯一筛选实现。

- [ ] **Step 3: Run service tests**

Run: `python -m unittest tests.test_knowledge_base_service -v`

Expected: PASS。

- [ ] **Step 4: Commit service interface changes**

```bash
git add core/knowledge_base_service.py tests/test_knowledge_base_service.py
git commit -m "expose search diagnostics and document filters"
```

### Task 4: 优化搜索页的状态与分页展示

**Files:**
- Modify: `gui/pages/search_page.py`
- Modify: `tests/test_search_page_controls.py`

**Interfaces:**
- Consumes: Task 3 的 `search_documents_with_meta(...) -> dict`。
- Produces: 搜索页显示结果数量、耗时、是否还有更多结果和截断提示；表格结果结构保持不变。

- [ ] **Step 1: Add failing UI control tests**

增加测试：

- `test_search_page_uses_search_metadata_and_updates_status`：mock 服务返回 `results` 与元数据，断言状态标签包含结果数和耗时。
- `test_search_page_disables_next_page_when_has_more_is_false`：断言没有更多结果时下一页按钮不可用。
- `test_search_page_shows_truncation_warning`：断言 `truncated=True` 时显示“结果可能被截断”提示。

- [ ] **Step 2: Implement search metadata rendering**

在搜索页增加状态标签并保存最近一次搜索元数据；`search()` 改用 `search_documents_with_meta()`，继续保留当前表格、导出和详情对话框行为。分页请求使用当前 `offset`/`limit`，下一页状态优先使用 `has_more`。

- [ ] **Step 3: Run GUI tests**

Run: `python -m unittest tests.test_search_page_controls -v`

Expected: PASS。

- [ ] **Step 4: Commit search-page changes**

```bash
git add gui/pages/search_page.py tests/test_search_page_controls.py
git commit -m "show search diagnostics and pagination state"
```

### Task 5: 将文档管理筛选改为数据库查询

**Files:**
- Modify: `gui/pages/documents_page.py`
- Modify: `tests/test_document_metadata.py`

**Interfaces:**
- Consumes: Task 3 的筛选参数接口。
- Produces: 文档管理页的文件名、知识库、标签、状态、收藏筛选直接传给服务层；表格展示和多选操作保持不变。

- [ ] **Step 1: Add failing page-boundary tests**

扩展页面测试 mock，断言 `load_documents()` 与 `filter_documents()` 传入当前关键词、标签、状态、文件类型和收藏状态，而不是依赖 Python 列表二次过滤；断言 `empty` 状态仍然保留。

- [ ] **Step 2: Implement database-backed document loading**

在文档管理页统一通过一个加载方法读取筛选条件并调用服务层：

- 传递当前知识库 ID、文件名关键词、标签、状态、收藏条件。
- 将文件类型筛选作为可选控件接入，不改变现有布局密度。
- `populate_table()` 继续只负责渲染数据库返回的文档列表。
- 保持查看、复制、移动、删除和重解析的选中行逻辑不变。

- [ ] **Step 3: Run document-page tests and GUI smoke**

Run: `python -m unittest tests.test_document_metadata -v`

Then run the existing PySide6 offscreen smoke command used by the project and verify the page initializes without exceptions.

Expected: PASS and no traceback。

- [ ] **Step 4: Commit document-page changes**

```bash
git add gui/pages/documents_page.py tests/test_document_metadata.py
git commit -m "move document management filters into database"
```

### Task 6: 更新中文说明并完成整体验证

**Files:**
- Modify: `docs/项目中文说明.md`
- Modify: `docs/superpowers/sdd/2026-12-28-document-search-aggregation/progress.md`（如需记录本轮进度）

**Interfaces:**
- Consumes: Task 2、Task 4、Task 5 的已验证功能。
- Produces: 中文文档说明新的搜索诊断字段、扫描上限/截断提示和文档管理筛选行为。

- [ ] **Step 1: Update Chinese documentation**

补充检索元数据示例、分页与截断提示说明，以及文档管理筛选已在数据库层执行的说明。

- [ ] **Step 2: Run full verification**

Run:

```bash
python -m unittest discover -s tests -q
python -m py_compile core/database.py core/knowledge_base_service.py gui/pages/search_page.py gui/pages/documents_page.py
git diff --check
```

Expected: all tests pass, compilation exits 0, and `git diff --check` has no output。

- [ ] **Step 3: Commit documentation and final verification**

```bash
git add docs/项目中文说明.md docs/superpowers/sdd/2026-12-28-document-search-aggregation/progress.md
git commit -m "document search and document filter optimizations"
```
