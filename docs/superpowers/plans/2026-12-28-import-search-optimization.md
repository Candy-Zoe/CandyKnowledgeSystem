# 导入任务与检索体验优化实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 让批量导入可取消、可重试、可跳过重复文件，并让大量检索结果支持分页加载、排序和清晰统计。

**Architecture:** 保持 `IngestionService`、`KnowledgeBaseService` 和 GUI 页面分层。数据库只增加查询/去重辅助接口；服务层负责导入策略和分页参数；Qt 页面只负责任务控制和展示状态。

**Tech Stack:** Python、SQLite、PySide6、标准库 `unittest`。

**Spec:** `docs/superpowers/specs/2026-12-28-import-search-optimization-design.md`

## Global Constraints

- 不增加第三方依赖。
- 不改变既有 `search_content`、`ingest_files` 调用的默认行为。
- 取消只跳过尚未开始的文件，当前文件完成后才结束。
- 默认白底黑字主题保持不变。

## Review Focus

- 同一批次包含重复路径：测试只解析一次并返回 skipped。
- 已有完成文档再次导入：测试不新增文档记录。
- 失败文档再次导入：测试允许重新解析。
- 分页边界和重复加载：测试 offset/limit 不重复且空页稳定。
- 取消发生在文件之间：测试剩余项为 cancelled，当前完成项不被篡改。

---

### Task 1: 导入去重和批量结果统计

**Files:**
- Modify: `core/database.py`
- Modify: `core/ingestion_service.py`
- Test: `tests/test_ingestion_optimization.py`

**Interfaces:**
- `DatabaseManager.find_completed_document(file_path, file_size) -> dict | None`
- `IngestionService.ingest_files(...) -> list[dict]` returns `skipped` for duplicate paths or matching completed records.

- [ ] 写失败测试：批次重复路径只调用一次 parser；已完成同路径文件返回 skipped；failed 文档仍能重试。
- [ ] 运行测试确认因接口缺失或重复处理失败。
- [ ] 实现数据库查找接口和服务层路径去重，保持失败文档可重试。
- [ ] 运行专项测试确认通过。

### Task 2: 上传任务控制和状态摘要

**Files:**
- Modify: `gui/workers/upload_worker.py`
- Modify: `gui/pages/upload_page.py`
- Test: `tests/test_upload_worker.py`

**Interfaces:**
- Worker 暴露现有 `cancel()`，页面新增取消按钮和重试失败项动作。
- 页面显示 completed/failed/skipped/cancelled 数量，不改变现有 signal 参数。

- [ ] 写失败测试：worker 接收取消标记后向服务传递 should_cancel；页面状态摘要格式可生成。
- [ ] 运行测试确认失败。
- [ ] 最小实现按钮状态切换、结果统计和失败项重试所需的文件列表保存。
- [ ] 运行 worker 专项测试和离屏页面冒烟。

### Task 3: 分页检索与稳定排序

**Files:**
- Modify: `core/database.py`
- Modify: `core/knowledge_base_service.py`
- Test: `tests/test_search_experience.py`

**Interfaces:**
- `DatabaseManager.search_content(..., limit=500, offset=0, sort_by="relevance") -> list[dict]`
- `KnowledgeBaseService.search_content` 同样接受 `offset`、`sort_by` 并向下转发。

- [ ] 写失败测试：limit/offset 返回不重叠的结果；filename 排序稳定；默认相关度排序保持现状。
- [ ] 运行专项测试确认失败。
- [ ] 在现有查询结果排序后应用 offset/limit，增加文件名排序分支。
- [ ] 运行搜索专项测试确认通过。

### Task 4: 搜索页面分批加载和结果展示

**Files:**
- Modify: `gui/pages/search_page.py`
- Test: `tests/test_search_experience.py`

**Interfaces:**
- 页面维护 `search_offset`、`search_page_size` 和 `has_more_results`。
- 新增“加载更多”按钮；首批加载后显示“已加载 X 条，共 Y 条（或继续加载）”。

- [ ] 写失败测试：搜索页有加载更多控件、排序控件和结果统计字段。
- [ ] 运行 GUI 专项测试确认失败。
- [ ] 实现首批搜索、追加结果、排序切换时重置分页，并保留选中结果上下文预览。
- [ ] 运行离屏冒烟验证表格列、控件和追加结果。

### Task 5: 文档和全量验证

**Files:**
- Modify: `docs/项目中文说明.md`
- Modify: `.superpowers/sdd/2026-12-28-knowledge-base-architecture/progress.md`

- [ ] 补充导入跳过/重试、取消语义和检索分页使用说明。
- [ ] 运行 `python -m unittest discover -s tests -v`。
- [ ] 运行 `py_compile`、PySide6 离屏冒烟和 `git diff --check`。
