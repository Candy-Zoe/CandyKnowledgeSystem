# 知识资产管理能力实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 增加标签/收藏/备注、文档详情增强、知识库健康检查和检索结果导出能力。

**Architecture:** 使用新增 SQLite 元数据表承载文档标签、收藏和备注；`KnowledgeBaseService` 暴露文档元数据与健康检查用例；导出由独立的标准库服务完成，GUI 页面只负责交互和展示。

**Tech Stack:** Python、SQLite、PySide6、标准库 `csv` 和 `unittest`。

**Spec:** `docs/superpowers/specs/2026-12-28-knowledge-assets-design.md`

## Global Constraints

- 不增加第三方依赖。
- 不修改已有 `documents` 表字段，不破坏当前数据库。
- 健康检查只读，不自动删除内容。
- 保持白底黑字主题和现有服务边界。

## Review Focus

- 标签有空值、重复值和首尾空格：保存后应规范化。
- 没有备注或标签的旧文档：读取应返回空值/空列表而不是报错。
- 健康检查面对空知识库：所有计数应为 0。
- CSV 内容包含中文和换行：文件可被标准 CSV 读取器正确解析。
- 搜索结果缺少页码或相关度字段：导出仍应生成稳定的占位值。

---

### Task 1: 文档元数据持久化

**Files:**
- Modify: `core/database.py`
- Modify: `core/knowledge_base_service.py`
- Test: `tests/test_document_metadata.py`

**Interfaces:**
- `DatabaseManager.set_document_tags(doc_id, tags) -> list[str]`
- `DatabaseManager.get_document_annotations(doc_id) -> dict`
- `DatabaseManager.set_document_favorite(doc_id, favorite) -> bool`
- `DatabaseManager.set_document_note(doc_id, note) -> str`

- [ ] 写失败测试：标签规范化、收藏/备注持久化、旧文档读取空元数据。
- [ ] 运行专项测试确认失败。
- [ ] 在初始化脚本中新增元数据表并实现上述方法，查询文档时附带 tags/is_favorite/note。
- [ ] 运行专项测试确认通过。

### Task 2: 文档详情与收藏筛选

**Files:**
- Modify: `gui/pages/documents_page.py`
- Test: `tests/test_document_metadata.py`

**Interfaces:**
- `DocumentDetailDialog` 提供标签输入、收藏复选框、备注编辑和保存按钮。
- `DocumentsPage` 提供“只看收藏”筛选，并在列表中展示标签/收藏状态。

- [ ] 写失败测试：详情页控件存在，文档表包含标签/收藏列。
- [ ] 运行 GUI 专项测试确认失败。
- [ ] 实现详情保存和列表筛选，沿用 `KnowledgeBaseService`。
- [ ] 运行专项测试和离屏冒烟。

### Task 3: 知识库健康检查

**Files:**
- Modify: `core/database.py`
- Modify: `core/knowledge_base_service.py`
- Modify: `gui/pages/knowledge_bases_page.py`
- Test: `tests/test_knowledge_base_health.py`

**Interfaces:**
- `DatabaseManager.get_maintenance_report(kb_id=None) -> dict`
- `KnowledgeBaseService.get_maintenance_report(kb_id=None) -> dict`

- [ ] 写失败测试：空库、失败文档、空分块文档、重复文件组统计。
- [ ] 运行专项测试确认失败。
- [ ] 实现只读统计查询和知识库页面健康检查展示。
- [ ] 运行专项测试和离屏冒烟。

### Task 4: 检索结果导出

**Files:**
- Create: `core/export_service.py`
- Modify: `gui/pages/search_page.py`
- Test: `tests/test_result_export.py`

**Interfaces:**
- `ResultExportService.export(results, output_path, file_format) -> int`
- GUI 新增“导出结果”按钮，支持 `md`、`txt`、`csv`。

- [ ] 写失败测试：三种格式均包含核心字段，CSV 可由 `csv.DictReader` 读取。
- [ ] 运行专项测试确认失败。
- [ ] 用标准库实现导出服务并接入搜索页；无结果时禁用按钮。
- [ ] 运行专项测试和离屏冒烟。

### Task 5: 文档与全量验证

**Files:**
- Modify: `docs/项目中文说明.md`
- Modify: `.superpowers/sdd/2026-12-28-knowledge-assets/progress.md`

- [ ] 更新中文文档的标签、健康检查和导出说明。
- [ ] 运行 `python -m unittest discover -s tests -v`。
- [ ] 运行 `py_compile`、PySide6 离屏冒烟和 `git diff --check`。
