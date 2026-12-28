# Knowledge Base Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将当前知识库系统按解析层、内容处理层、知识库服务层和持久化层分开，在不改变现有功能和 SQLite schema 的前提下抽出导入与管理业务边界。

**Architecture:** 新增无 Qt 依赖的 `IngestionService` 负责解析、分块、保存和状态流转；新增 `KnowledgeBaseService` 负责知识库、文档和搜索用例；GUI worker/page 只调用服务并负责 Qt 展示。`DocumentParser`、`TextProcessor` 和 `DatabaseManager` 在第一阶段继续复用。

**Tech Stack:** Python 3, PySide6, SQLite/FTS5, tiktoken, `unittest`/现有运行环境。

**Spec:** `docs/superpowers/specs/2026-12-28-knowledge-base-architecture-design.md`

## Global Constraints

- 不改变现有 SQLite 表结构、FTS5 虚表、触发器和 `data/knowledge.db` 兼容性。
- 不让 Qt 类型或 signal 进入 `core` 服务层。
- 保留现有文档状态值：`pending`、`processing`、`completed`、`failed`。
- 保留现有 `TextProcessor` 配置：`chunk_strategy`、`chunk_size`、`chunk_overlap`。
- 保留批量导入中“单文件失败、批次继续”的行为。

## Review Focus

- 解析失败后文档不能停留在 `processing`：在 ingestion service 测试中验证 `failed` 和错误信息。
- 分块为空时不能写入成功状态：在 ingestion service 测试中验证失败结果且没有成功分块。
- 批量导入中一个文件失败不能阻塞后续文件：在 ingestion service 测试中验证逐文件结果。
- 用户取消只阻止尚未开始的文件：在 ingestion service/worker 边界测试中验证已开始文件完成、后续文件不处理。
- GUI 页面不能直接依赖数据库实现：在代码搜索验证中确认页面和 worker 只使用服务层。

---

### Task 1: Add service-layer contracts and ingestion tests

**Files:**
- Create: `core/ingestion_service.py`
- Create: `tests/test_ingestion_service.py`
- Modify: `core/__init__.py` only if an explicit public export is needed

**Interfaces:**
- Consumes: `DocumentParser.parse(file_path, file_type) -> str`, `TextProcessor.chunk_text(text) -> list`, and the existing `DatabaseManager` document/chunk/status methods.
- Produces: `IngestionService.ingest_file(file_path: str, kb_id: int | None = None) -> dict` and `IngestionService.ingest_files(file_paths: list[str], kb_id: int | None = None, should_cancel: Callable[[], bool] | None = None, on_progress: Callable[[dict], None] | None = None) -> list[dict]`.
- Result shape: each file result contains `file_path`, `doc_id`, `status`, `message`, and `total_chunks`; cancelled files use `status="cancelled"` and do not create a new document.

- [ ] **Step 1: Write failing unit tests using fakes for parser, processor, and database**

  Cover successful import, parser failure updates the document to `failed`, empty chunks fail, one failed file does not stop a batch, and cancellation skips pending files. The tests must not start Qt or open the real project database.

- [ ] **Step 2: Run the focused tests to verify they fail**

  Run: `python -m unittest tests.test_ingestion_service -v`
  Expected: FAIL because `core.ingestion_service.IngestionService` is not implemented.

- [ ] **Step 3: Implement `IngestionService` in `core/ingestion_service.py`**

  Inject parser, text processor, database, and optional logger through the constructor so the service is testable. Preserve the current order: create document, set `processing`, parse, chunk, create chunks, update count, set `completed`; catch per-file exceptions, set `failed`, and continue the batch.

- [ ] **Step 4: Run the focused tests to verify they pass**

  Run: `python -m unittest tests.test_ingestion_service -v`
  Expected: PASS for all ingestion cases.

### Task 2: Move upload orchestration from Qt worker to the ingestion service

**Files:**
- Modify: `gui/workers/upload_worker.py`
- Modify: `config.py` only if a small helper is needed to build ingestion settings
- Test: `tests/test_ingestion_service.py`

**Interfaces:**
- Consumes: `IngestionService.ingest_files(...)` from Task 1.
- Produces: the same Qt signals currently consumed by `gui/pages/upload_page.py`: `progress`, `page_progress`, `file_done`, `all_done`, and `error`.

- [ ] **Step 1: Add a worker-level test or a narrow static seam for result-to-signal mapping**

  Pin that completed, failed, and cancelled service results map to the existing user-facing statuses without moving Qt into `core`.

- [ ] **Step 2: Replace direct parser/text processor/database orchestration in `UploadWorker.run()`**

  Construct the configured parser, text processor, and database in the worker, inject them into `IngestionService`, and translate service progress/result callbacks into existing Qt signals. Keep thread lifecycle and cancellation state in the worker.

- [ ] **Step 3: Run the focused tests and a syntax/import check**

  Run: `python -m unittest tests.test_ingestion_service -v`
  Run: `python -m py_compile core/ingestion_service.py gui/workers/upload_worker.py`
  Expected: tests pass and both files compile successfully.

### Task 3: Add the knowledge-base application service

**Files:**
- Create: `core/knowledge_base_service.py`
- Create: `tests/test_knowledge_base_service.py`

**Interfaces:**
- Consumes: `DatabaseManager` methods for knowledge bases, documents, chunks and search.
- Produces: service methods `create_knowledge_base`, `list_knowledge_bases`, `delete_knowledge_base`, `list_documents`, `list_documents_by_knowledge_base`, `get_document`, `get_document_content`, `search_content`, `get_chunk_context`, `add_document_to_knowledge_base`, `move_document_to_knowledge_base`, and `delete_document`, preserving existing return shapes.

- [ ] **Step 1: Write failing service tests with a fake database**

  Verify that the service delegates the existing use cases, passes the selected knowledge-base ID and search mode, and does not expose a SQLite connection to callers.

- [ ] **Step 2: Run the focused tests to verify they fail**

  Run: `python -m unittest tests.test_knowledge_base_service -v`
  Expected: FAIL because `core.knowledge_base_service.KnowledgeBaseService` is not implemented.

- [ ] **Step 3: Implement the thin application service**

  Keep business-level method names stable and delegate persistence details to the injected database adapter. Add only light validation that is already implied by current GUI behavior; do not redesign schema or query semantics.

- [ ] **Step 4: Run the focused tests to verify they pass**

  Run: `python -m unittest tests.test_knowledge_base_service -v`
  Expected: PASS.

### Task 4: Route GUI pages through `KnowledgeBaseService`

**Files:**
- Modify: `gui/pages/search_page.py`
- Modify: `gui/pages/knowledge_bases_page.py`
- Modify: `gui/pages/documents_page.py`
- Add or modify: focused GUI-facing service tests only if a regression is found

**Interfaces:**
- Consumes: `KnowledgeBaseService` from Task 3.
- Produces: no GUI behavior change; pages continue to receive dict/list data with the current field names.

- [ ] **Step 1: Replace each page’s direct `DatabaseManager` construction with a service instance**

  Keep UI-specific filtering, dialogs, selection handling and message boxes in the pages. Move only data access calls behind the service.

- [ ] **Step 2: Search the GUI package for direct database imports**

  Run: `rg -n "from core\.database|DatabaseManager" gui`
  Expected: no direct database imports remain in pages or workers after the worker migration; only service construction/configuration may remain in one composition boundary if needed.

- [ ] **Step 3: Run syntax checks for all changed GUI files**

  Run: `python -m py_compile gui/workers/upload_worker.py gui/pages/search_page.py gui/pages/knowledge_bases_page.py gui/pages/documents_page.py core/knowledge_base_service.py`
  Expected: all files compile successfully.

### Task 5: Verify end-to-end compatibility and document the implemented boundaries

**Files:**
- Modify: `README.md` if the project structure needs to mention the new services
- Modify: `docs/superpowers/specs/2026-12-28-knowledge-base-architecture-design.md` only for implementation notes discovered during verification

- [ ] **Step 1: Run all available unit tests**

  Run: `python -m unittest discover -s tests -v`
  Expected: PASS.

- [ ] **Step 2: Run a real SQLite smoke test against a temporary database**

  Create a small temporary text file and use `IngestionService` with the real `DatabaseManager` and `TextProcessor`; assert that the document is `completed`, chunks exist, and `search_content` finds the inserted term. Do not modify `data/knowledge.db`.

- [ ] **Step 3: Run repository checks**

  Run: `rg -n "DatabaseManager" gui core`
  Run: `git diff --check`
  Expected: GUI access is routed through services, and there are no whitespace errors.

- [ ] **Step 4: Update the README structure section**

  Document `core/ingestion_service.py` and `core/knowledge_base_service.py` as the application-service boundary, and state that `DatabaseManager` is the SQLite persistence adapter.

