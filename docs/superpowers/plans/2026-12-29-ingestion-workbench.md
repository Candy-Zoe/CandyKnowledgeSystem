# 文件处理中心 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将现有上传页升级为可持久化、可暂停恢复、可查看明细和可重试的文件处理中心。

**Architecture:** 在 SQLite 中增加任务和任务明细表，由无 Qt 依赖的 `IngestionJobService` 负责任务生命周期与调度，继续复用现有 `IngestionService` 执行单文件解析。Qt worker 只负责线程边界和信号，UploadPage 负责任务创建、控制和展示。

**Tech Stack:** Python 3、SQLite、PySide6 `QThread`/signals、unittest。

**Spec:** `docs/superpowers/specs/2026-12-29-ingestion-workbench-design.md`

## Global Constraints

- 不复制现有解析逻辑，单文件解析继续调用 `IngestionService.ingest_file()`。
- 数据库迁移使用 `CREATE TABLE IF NOT EXISTS`，兼容已有数据库。
- 取消只取消未开始的明细，不强杀当前解析线程。
- 应用重新打开后，`running`/`processing` 任务恢复为 `interrupted`，不自动重跑。
- 第一阶段使用单 worker；并发解析不在本轮实现。
- 保持现有 UploadWorker 的 `progress`、`file_done`、`results_ready`、`all_done`、`error` 信号兼容。

## Review Focus

- 空任务、重复路径和不存在文件：创建任务时应保留可解释的明细状态，不启动空任务。
- 暂停/取消发生在文件之间：未开始项应准确标记，已完成项不能被覆盖。
- 解析异常或数据库异常：任务和明细都应进入失败状态，并保留错误信息。
- 应用重启恢复：运行中的任务只变为 `interrupted`，不能静默重新解析。
- 失败重试：只重新排队失败项，成功和跳过项保持原状态。

### Task 1: 持久化处理任务模型

**Files:**
- Modify: `core/database.py`
- Modify: `core/knowledge_base_service.py`
- Test: `tests/test_ingestion_jobs.py`

**Interfaces:**
- Produces `DatabaseManager.create_ingestion_job(file_paths, kb_id) -> int`。
- Produces `DatabaseManager.get_ingestion_job(job_id) -> dict | None`。
- Produces `DatabaseManager.list_ingestion_jobs(limit=50, status=None) -> list[dict]`。
- Produces `DatabaseManager.list_ingestion_job_items(job_id) -> list[dict]`。
- Produces job item update methods for status/progress and `recover_interrupted_jobs() -> int`。
- `KnowledgeBaseService` exposes the same task query/control delegation methods without direct GUI SQLite access。

- [x] **Step 1: Write failing database tests**

  Add tests for schema creation, job/item round trip, counters, status updates, duplicate paths, and interrupted recovery. Assert that a running job with a processing item becomes `interrupted`/`queued` only through explicit recovery.

- [x] **Step 2: Run the focused tests and verify they fail**

  Run: `python -m unittest tests.test_ingestion_jobs -q`
  Expected: FAIL because task persistence methods do not exist.

- [x] **Step 3: Implement task tables and database methods**

  Add `ingestion_jobs` and `ingestion_job_items` to `SCHEMA`, implement creation, listing, item updates, aggregate counter updates and interrupted recovery. Normalize paths with `os.path.abspath`/`normcase`; preserve the original display path.

- [x] **Step 4: Add service-layer delegations and rerun focused tests**

  Add the task methods to `KnowledgeBaseService`; run `python -m unittest tests.test_ingestion_jobs -q` and expect PASS.

- [x] **Step 5: Commit**

  `git add core/database.py core/knowledge_base_service.py tests/test_ingestion_jobs.py && git commit -m "add ingestion job persistence"`

### Task 2: 实现任务调度服务

**Files:**
- Create: `core/ingestion_job_service.py`
- Modify: `core/service_factory.py`
- Modify: `core/ingestion_service.py`
- Test: `tests/test_ingestion_job_service.py`

**Interfaces:**
- Produces `IngestionJobService.create_job(file_paths, kb_id=None) -> dict`。
- Produces `IngestionJobService.run_job(job_id, should_pause=None, should_cancel=None, on_progress=None) -> dict`。
- Produces `pause_job(job_id)`, `resume_job(job_id)`, `cancel_job(job_id)` and `retry_failed_items(job_id) -> int`。
- `on_progress` receives `{job_id, item_id, file_index, percent, message, status}`。
- `create_ingestion_job_service(database=None, settings=None) -> IngestionJobService` is added to `core/service_factory.py`。

- [x] **Step 1: Write failing service tests**

  Add tests for successful batch execution, per-file failure continuation, pause/cancel between files, retrying only failed items, incremental skip for unchanged completed files, and no-op handling for an empty job.

- [x] **Step 2: Run focused tests and verify failure**

  Run: `python -m unittest tests.test_ingestion_job_service -q`
  Expected: FAIL because the job service does not exist.

- [x] **Step 3: Implement `IngestionJobService`**

  Use the database methods from Task 1 and delegate each started file to `IngestionService.ingest_file()`. Keep pause/cancel checks at item boundaries, write per-item progress, aggregate job counters, and convert incomplete running states to `interrupted` on explicit recovery.

- [x] **Step 4: Add source mtime to incremental checks and run focused tests**

  Extend the completed-document lookup in `IngestionService` with optional `file_mtime_ns` compatibility. Existing callers without the value remain valid; job execution passes the file metadata and marks unchanged files `skipped` with message `文件未变化`.

  Run: `python -m unittest tests.test_ingestion_job_service tests.test_ingestion_service tests.test_ingestion_optimization -q`
  Expected: PASS.

- [x] **Step 5: Commit**

  `git add core/ingestion_job_service.py core/service_factory.py core/ingestion_service.py tests/test_ingestion_job_service.py && git commit -m "add ingestion job orchestration"`

### Task 3: 接入 Qt worker 和文件处理中心界面

**Files:**
- Modify: `gui/workers/upload_worker.py`
- Modify: `gui/pages/upload_page.py`
- Modify: `gui/main_window.py`
- Test: `tests/test_ingestion_workbench_gui.py`

**Interfaces:**
- `UploadWorker` accepts a `job_id` or creates one through `IngestionJobService`, exposes `job_progress`, `item_status`, `job_loaded` compatibility signals while retaining existing signals。
- `UploadPage` exposes task history, item table, `pause_btn`, `resume_btn`, `cancel_btn`, `retry_btn` and uses service methods rather than direct SQLite calls。
- Sidebar label becomes `文件处理`; page id remains `upload` for navigation compatibility。

- [x] **Step 1: Write failing GUI/worker tests**

  Test job history controls, per-file status rendering, pause/resume/cancel button state transitions, retry-failed action, and worker signal payload conversion without starting a real thread.

- [x] **Step 2: Run focused tests and verify failure**

  Run: `python -m unittest tests.test_ingestion_workbench_gui -q`
  Expected: FAIL because the task controls and signals do not exist.

- [x] **Step 3: Upgrade `UploadWorker`**

  Keep the existing signal names, add task-aware signals and control methods, and execute `IngestionJobService.run_job()` from the worker thread. Translate progress dictionaries to Qt-safe primitive signal payloads.

- [x] **Step 4: Upgrade `UploadPage` and navigation**

  Add task creation, task history selection, per-file table, aggregate progress, pause/resume/cancel/retry actions and status messaging. Do not refresh the whole document list for every percentage event; refresh the task table only on item status changes and a throttled progress update.

- [x] **Step 5: Run GUI-focused tests**

  Run: `python -m unittest tests.test_ingestion_workbench_gui tests.test_import_controls tests.test_upload_worker -q`
  Expected: PASS.

- [x] **Step 6: Commit**

  `git add gui/workers/upload_worker.py gui/pages/upload_page.py gui/main_window.py tests/test_ingestion_workbench_gui.py && git commit -m "add ingestion workbench UI"`

### Task 4: 文档与完整验证

**Files:**
- Modify: `docs/项目中文说明.md`
- Modify: `README.md`
- Test: existing test suite

- [ ] **Step 1: Update Chinese and English project docs**

  Document the processing-center workflow, task statuses, pause/resume/cancel semantics, retry behavior, incremental skip rule and where task data is stored.

- [ ] **Step 2: Run full verification**

  Run:

  - `python -m unittest discover -s tests -q`
  - `python -m py_compile core/database.py core/ingestion_job_service.py core/ingestion_service.py core/service_factory.py gui/workers/upload_worker.py gui/pages/upload_page.py gui/main_window.py`
  - `git diff --check`

  Expected: all tests pass, compilation exits 0, and `git diff --check` reports no errors.

- [ ] **Step 3: Commit documentation**

  `git add docs/项目中文说明.md README.md && git commit -m "document ingestion workbench"`
