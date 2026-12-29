# 知识库信息编辑 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为知识库名称和描述增加安全、可持久化的编辑能力。

**Architecture:** 在现有 `DatabaseManager` 增加校验和更新方法，由 `KnowledgeBaseService` 代理；`KnowledgeBasesPage` 使用独立编辑对话框收集名称/描述并刷新列表。默认知识库只保留现有不可删除规则，不做特殊编辑限制。

**Tech Stack:** Python 3、SQLite、PySide6、unittest。

**Spec:** `docs/superpowers/specs/2026-12-29-knowledge-base-editing-design.md`

## Global Constraints

- 名称去除首尾空格，不能为空；描述允许为空。
- 默认知识库允许修改名称和描述，但仍不可删除。
- 编辑失败不得破坏当前列表和已有文档关联。
- 沿用当前白底黑字 PySide6 界面。

## Review Focus

- 空名称和仅包含空格的名称必须被拒绝；Task 1 测试覆盖。
- 编辑默认知识库不应解除文档关联；Task 1 测试覆盖。
- 取消编辑不应写入数据库；Task 2 GUI 测试覆盖。
- 刷新后仍保留编辑后的名称和描述；Task 2 GUI/数据库测试覆盖。

### Task 1: 数据库与服务编辑接口

**Files:**
- Modify: `core/database.py`
- Modify: `core/knowledge_base_service.py`
- Test: `tests/test_kb_upgrade_and_theme.py`
- Test: `tests/test_knowledge_base_service.py`

**Interfaces:**
- Produces `DatabaseManager.update_knowledge_base(kb_id, name, description='')` and matching service proxy, returning the updated row or `None` when ID does not exist.

- [ ] **Step 1: Write failing tests**

  测试名称首尾空格被清理、空名称抛出 `ValueError`、名称和描述被持久化、默认知识库编辑后文档数量与关联不变；服务测试验证代理参数和返回值。

- [ ] **Step 2: Run tests to verify failure**

  Run: `python -m unittest tests.test_kb_upgrade_and_theme tests.test_knowledge_base_service -v`

  Expected: FAIL because update interface is missing.

- [ ] **Step 3: Implement update methods**

  使用参数化 SQL 更新 `knowledge_bases.name`、`description` 和 `updated_at`（若旧表没有该列则只更新已有字段），返回更新后的知识库行；名称为空时在写库前抛出 `ValueError`。

- [ ] **Step 4: Run focused and full tests**

  Run focused command above and `python -m unittest discover -s tests -q`。

  Expected: all tests PASS。

- [ ] **Step 5: Commit**

  `git add core/database.py core/knowledge_base_service.py tests/test_kb_upgrade_and_theme.py tests/test_knowledge_base_service.py && git commit -m "add knowledge base editing service"`

### Task 2: 知识库页面编辑对话框

**Files:**
- Modify: `gui/pages/knowledge_bases_page.py`
- Test: `tests/test_knowledge_bases_gui.py`（新建）
- Modify: `README.md`
- Modify: `docs/项目中文说明.md`

**Interfaces:**
- Consumes Task 1 的 `update_knowledge_base` 服务接口。
- Produces `KnowledgeBasesPage.edit_btn`、`edit_selected()` 和 `KnowledgeBaseEditDialog`。

- [ ] **Step 1: Write failing GUI tests**

  测试页面有编辑按钮；编辑对话框展示原名称/描述；确认后传递清理后的字段并刷新；取消不调用更新；默认知识库的编辑按钮可用，删除按钮仍由现有逻辑拦截。

- [ ] **Step 2: Run tests to verify failure**

  Run: `python -m unittest tests.test_knowledge_bases_gui -v`

  Expected: FAIL because edit dialog and action do not exist.

- [ ] **Step 3: Implement UI and documentation**

  增加 `KnowledgeBaseEditDialog`，名称使用 `QLineEdit`，描述使用 `QPlainTextEdit`；编辑按钮要求选中一行，确认后调用服务并刷新，保留选中 ID。

- [ ] **Step 4: Run focused and full verification**

  Run: `python -m unittest tests.test_knowledge_bases_gui -v; python -m unittest discover -s tests -q; python -m py_compile core/database.py core/knowledge_base_service.py gui/pages/knowledge_bases_page.py; git diff --check`

  Expected: all tests pass, compilation exits 0, no whitespace errors。

- [ ] **Step 5: Commit**

  `git add gui/pages/knowledge_bases_page.py tests/test_knowledge_bases_gui.py README.md docs/项目中文说明.md && git commit -m "add knowledge base edit dialog"`
