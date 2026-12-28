# 检索资产过滤能力实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将文档标签和收藏状态接入检索与文档管理筛选。

**Architecture:** `DatabaseManager.search_content` 接收可选 `tag` 和 `favorite_only` 条件，在 SQL 候选查询阶段过滤；`KnowledgeBaseService` 只做参数转发；GUI 页面负责控件和展示。

**Spec:** `docs/superpowers/specs/2026-12-28-search-asset-filters-design.md`

## Global Constraints

- 不增加第三方依赖。
- 新参数必须有默认值，兼容现有服务调用。
- 保持 FTS5/LIKE 联合检索、分页、排序和白底黑字主题。
- 不修改文档元数据表结构。

## Task 1: 数据库和服务过滤

**Files:** `core/database.py`, `core/knowledge_base_service.py`, `tests/test_search_experience.py`, `tests/test_knowledge_base_service.py`

- 写失败测试：按标签、只看收藏过滤；默认搜索保持结果；服务转发新参数。
- 在候选 SQL 中使用 `EXISTS` 过滤标签和收藏。
- 对检索结果批量附加 `tags` 和 `is_favorite`。
- 运行专项测试。

## Task 2: 检索页结果展示与过滤控件

**Files:** `gui/pages/search_page.py`, `tests/test_search_page_controls.py`

- 写失败测试：标签控件、收藏开关、结果表列存在，搜索调用包含过滤参数。
- 增加标签输入和收藏复选框，搜索时传给服务。
- 结果表增加标签/收藏列。
- 运行 GUI 专项测试和离屏冒烟。

## Task 3: 文档页标签筛选

**Files:** `gui/pages/documents_page.py`, `tests/test_document_metadata.py`

- 写失败测试：标签筛选控件存在，筛选逻辑能匹配标签。
- 增加标签输入筛选，并与文件名、知识库和收藏条件组合。
- 运行专项测试。

## Task 4: 文档与全量验证

**Files:** `docs/项目中文说明.md`, `.superpowers/sdd/2026-12-28-search-asset-filters/progress.md`

- 更新中文文档。
- 运行全量测试、`py_compile`、离屏冒烟和 `git diff --check`。
