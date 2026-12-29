# 知识卡片与个人笔记 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将检索结果沉淀为可编辑、可组织、可关联、可导出的本地知识卡片。

**Architecture:** 在现有 SQLite 数据库中增加卡片、来源、专题目录和卡片关系表；通过独立 `KnowledgeCardService` 暴露卡片业务接口，并由 `KnowledgeBaseService` 提供检索页使用的便捷代理。新增“知识卡片”页面，同时在搜索页加入“保存为卡片”入口，所有来源使用快照保存，避免原文变化或删除导致卡片失去上下文。

**Tech Stack:** Python 3、SQLite、PySide6、unittest、现有 `DatabaseManager` / `KnowledgeBaseService` 架构。

**Spec:** `docs/superpowers/specs/2026-12-29-knowledge-cards-design.md`

## Global Constraints

- 不引入向量数据库、外部模型或网络服务。
- 不改造现有文档解析流程和检索排序算法。
- 首轮界面沿用现有 PySide6 控件和白底黑字主题。
- 标题和目录名去除首尾空白，空值拒绝保存。
- 卡片关联无向、幂等且禁止自关联。
- 删除目录只移动目录内卡片到未分类，不删除卡片。
- 文档或分块删除时保留来源快照，只将关联 ID 置空。

## Review Focus

- 原文或分块被删除后，卡片来源快照仍可查看和导出；由 Task 1 的来源删除测试覆盖。
- 空标题、空目录名和重复目录名不能产生脏数据；由 Task 1 的校验测试覆盖。
- 同一对卡片以相反顺序重复关联不应出现两条关系；由 Task 1 的关系幂等测试覆盖。
- 删除目录后卡片仍存在且变为未分类；由 Task 1 的目录删除测试覆盖。
- 无分块的文件名命中结果仍可创建卡片；由 Task 4 的搜索入口测试覆盖。

### Task 1: 卡片持久化与数据库 CRUD

**Files:**
- Modify: `core/database.py`
- Test: `tests/test_knowledge_cards.py`

**Interfaces:**
- Consumes: 现有 `documents`、`chunks` 表和 `DatabaseManager` 连接/事务模式。
- Produces: `create_card_folder`、`list_card_folders`、`delete_card_folder`、`create_knowledge_card`、`get_knowledge_card`、`list_knowledge_cards`、`update_knowledge_card`、`delete_knowledge_card`、`add_card_relation`、`remove_card_relation`。

- [ ] **Step 1: Write the failing tests**

  在 `tests/test_knowledge_cards.py` 增加测试：创建卡片并持久化重点片段/结论/备注/收藏/来源快照；标题和目录名空值拒绝；目录重名幂等；按关键词、目录和收藏筛选；更新和删除卡片；删除目录后卡片移到未分类；来源引用 ID 失效时快照仍存在；关系不能自关联且反向重复添加幂等。

- [ ] **Step 2: Run tests to verify they fail**

  Run: `python -m unittest tests.test_knowledge_cards -v`

  Expected: FAIL because the new database methods and tables do not exist.

- [ ] **Step 3: Implement schema and CRUD in `core/database.py`**

  在 `SCHEMA` 中增加四张表和必要索引；在 `_init_db` 中保持旧数据库可升级。实现上述接口，目录删除使用 `UPDATE knowledge_cards SET folder_id=NULL`，关系保存时按较小 ID 在前，来源使用 `ON DELETE SET NULL` 保留快照。

- [ ] **Step 4: Run focused and full tests**

  Run: `python -m unittest tests.test_knowledge_cards -v`

  Expected: PASS。

  Run: `python -m unittest discover -s tests -q`

  Expected: existing suite and new tests all PASS。

- [ ] **Step 5: Commit**

  ```bash
  git add core/database.py tests/test_knowledge_cards.py
  git commit -m "add knowledge card persistence"
  ```

### Task 2: 卡片服务、来源引用和 Markdown 导出

**Files:**
- Create: `core/knowledge_card_service.py`
- Modify: `core/service_factory.py`
- Modify: `core/knowledge_base_service.py`
- Test: `tests/test_knowledge_card_service.py`

**Interfaces:**
- Consumes: Task 1 的 `DatabaseManager` 卡片 CRUD。
- Produces: `KnowledgeCardService` 以及 `create_knowledge_card_service(db_path=None, database=None)`；服务方法包括目录、卡片、关系、`export_card_markdown`、`export_folder_markdown`，并提供 `create_card_from_search_result(result, ...)`。

- [ ] **Step 1: Write the failing tests**

  增加服务测试：搜索结果可转换为卡片并正确映射文件名、路径、页码、分块和片段；卡片 Markdown 包含标题、结论、重点片段、备注、来源和关联标题；专题 Markdown 只包含目录内卡片；代理服务能调用卡片创建方法。

- [ ] **Step 2: Run tests to verify they fail**

  Run: `python -m unittest tests.test_knowledge_card_service -v`

  Expected: FAIL because `KnowledgeCardService` and factory entry do not exist。

- [ ] **Step 3: Implement the service**

  通过依赖注入复用传入的 `DatabaseManager`；搜索结果转换时使用 `snippet` 优先、`content` 兜底，页码/分块/文档 ID 使用现有字段；Markdown 只从数据库读取并使用 UTF-8 字符串返回，UI 再负责写文件。

- [ ] **Step 4: Run focused and full tests**

  Run: `python -m unittest tests.test_knowledge_card_service -v`

  Expected: PASS。

  Run: `python -m unittest discover -s tests -q`

  Expected: existing suite and new tests all PASS。

- [ ] **Step 5: Commit**

  ```bash
  git add core/knowledge_card_service.py core/service_factory.py core/knowledge_base_service.py tests/test_knowledge_card_service.py
  git commit -m "add knowledge card service and markdown export"
  ```

### Task 3: 知识卡片管理页面

**Files:**
- Create: `gui/pages/cards_page.py`
- Modify: `gui/main_window.py`
- Test: `tests/test_knowledge_cards_gui.py`

**Interfaces:**
- Consumes: Task 2 的 `KnowledgeCardService` 卡片、目录、关系和 Markdown 接口。
- Produces: “知识卡片”导航页；页面支持关键词、专题、收藏筛选，卡片编辑、删除、收藏、目录创建/选择、建立/解除关联和 Markdown 导出。

- [ ] **Step 1: Write the failing tests**

  增加 offscreen GUI 测试：导航包含知识卡片；页面显示卡片字段和筛选控件；卡片详情编辑会传递标题/重点片段/结论/备注/目录/收藏；选择两张卡片可调用关联；导出按钮将服务返回的 Markdown 写入用户选择的文件。

- [ ] **Step 2: Run tests to verify they fail**

  Run: `python -m unittest tests.test_knowledge_cards_gui -v`

  Expected: FAIL because the page and controls do not exist。

- [ ] **Step 3: Implement `gui/pages/cards_page.py` and register navigation**

  沿用 `DocumentsPage` / `SearchPage` 的 service 注入模式和现有白底黑字样式。列表只显示必要摘要，详情使用对话框编辑；关系操作要求恰好选中两张卡片；Markdown 导出通过 `QFileDialog` 写入 UTF-8 文件，并对异常显示提示。

- [ ] **Step 4: Run focused and full tests**

  Run: `python -m unittest tests.test_knowledge_cards_gui -v`

  Expected: PASS。

  Run: `python -m unittest discover -s tests -q`

  Expected: existing suite and new tests all PASS。

- [ ] **Step 5: Commit**

  ```bash
  git add gui/pages/cards_page.py gui/main_window.py tests/test_knowledge_cards_gui.py
  git commit -m "add knowledge cards page"
  ```

### Task 4: 检索结果创建入口与中文文档

**Files:**
- Modify: `gui/pages/search_page.py`
- Modify: `README.md`
- Modify: `docs/项目中文说明.md`
- Test: `tests/test_search_workbench.py`

**Interfaces:**
- Consumes: Task 2 的 `KnowledgeBaseService.create_card_from_search_result` 代理和卡片服务。
- Produces: 搜索页的“保存为卡片”入口，支持当前选中结果并保留来源；无文档 ID 的文件名命中也能创建；中文文档包含卡片数据模型、页面入口、导出和常见使用流程。

- [ ] **Step 1: Write the failing tests**

  增加搜索页测试：选中一条结果后保存为卡片会把完整结果传给服务；文件名命中结果不因缺少 `document_id` 被跳过；没有选中结果时按钮禁用或给出提示；创建成功后刷新卡片入口状态。

- [ ] **Step 2: Run tests to verify they fail**

  Run: `python -m unittest tests.test_search_workbench -v`

  Expected: FAIL because the save-card control and service call do not exist。

- [ ] **Step 3: Implement search integration and documentation**

  在结果操作栏增加“保存为卡片”，使用轻量对话框填写标题、结论和备注；默认标题取文件名或命中片段首行。保存调用 `KnowledgeBaseService` 代理，不改变现有收藏/导出行为。补充 README 和中文项目说明中的卡片使用章节。

- [ ] **Step 4: Run all verification**

  Run: `python -m unittest discover -s tests -q`

  Expected: all tests PASS。

  Run: `python -m py_compile core/database.py core/knowledge_card_service.py core/knowledge_base_service.py core/service_factory.py gui/pages/cards_page.py gui/pages/search_page.py gui/main_window.py`

  Expected: exit code 0。

  Run: `git diff --check`

  Expected: no whitespace errors。

- [ ] **Step 5: Commit**

  ```bash
  git add gui/pages/search_page.py README.md docs/项目中文说明.md tests/test_search_workbench.py
  git commit -m "connect search results to knowledge cards"
  ```

## Final Review

- Run the full suite and compilation checks from Task 4 again after the final commit.
- Inspect the complete diff for accidental changes to unrelated search and ingestion behavior.
- Confirm the new page is reachable from the main navigation and all card operations use the same database path as the other pages.
- Review Markdown output for empty optional fields and source paths containing non-ASCII characters.
