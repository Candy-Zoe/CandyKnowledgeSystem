# 文档生命周期与重解析实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为文档管理增加状态筛选和异常文档重解析，并保留知识资产元数据。

**Architecture:** 在 `IngestionService` 增加单文档重解析用例；`KnowledgeBaseService` 暴露服务接口；数据库提供可重解析状态判断和重复文件查询；GUI 只负责选择、提示和后台任务交互。

**Spec:** `docs/superpowers/specs/2026-12-28-document-lifecycle-design.md`

## Global Constraints

- 不增加第三方依赖。
- 不在 GUI 中直接调用解析器或数据库。
- 保持现有后台导入和白底黑字主题。
- 不自动删除或合并重复文档。

## Task 1: 重解析服务用例

**Files:** `core/ingestion_service.py`, `core/knowledge_base_service.py`, `core/database.py`, tests

- 写失败测试：失败/空分块文档可重解析，成功替换旧分块，元数据不变；正常文档拒绝重解析。
- 增加 `IngestionService.reingest_document(doc_id, progress_callback=None)`。
- 增加服务层转发和数据库状态/分块辅助接口。
- 运行专项测试。

## Task 2: 文档管理状态筛选和重解析按钮

**Files:** `gui/pages/documents_page.py`, tests

- 写失败测试：状态下拉框、空分块选项和重解析按钮存在。
- 状态筛选在服务层查询或本地过滤，重解析成功后刷新列表。
- 不可重解析的正常文档显示提示，不调用服务。
- 运行 GUI 专项测试和离屏冒烟。

## Task 3: 重复文件提示与文档说明

**Files:** `core/database.py`, `core/knowledge_base_service.py`, `gui/pages/documents_page.py`, docs

- 写失败测试：相同路径和大小返回重复文档摘要。
- 查看文档时显示重复提示；不自动清理。
- 更新中文文档和实施记录。

## Task 4: 全量验证

- 运行 `python -m unittest discover -s tests -v`。
- 运行 `py_compile`、PySide6 离屏冒烟和 `git diff --check`。
