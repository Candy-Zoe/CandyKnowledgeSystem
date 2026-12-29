# 知识卡片与个人笔记设计

## 目标

把现有知识检索结果转化为可长期沉淀、可再次组织和可导出的知识内容。用户可以从命中片段创建知识卡片，补充结论与个人备注，放入专题目录，收藏卡片，并把相关卡片互相连接。

## 范围

### 本轮目标

- 从检索结果创建知识卡片。
- 保存卡片标题、重点片段、结论、个人备注和来源引用。
- 支持卡片收藏和按专题目录归档。
- 支持卡片之间建立和解除关联。
- 提供知识卡片页面，支持筛选、查看、编辑和删除。
- 支持单张卡片和专题目录导出为 Markdown。
- 来源保留文件名、原文路径、页码、分块序号和文档/分块 ID（如果存在）。

### 非本轮目标

- 不引入向量数据库、外部模型或网络服务。
- 不做自动摘要、自动标签和自动知识图谱推理。
- 不改造现有文档解析流程和检索排序算法。
- 不把卡片内容反向写回原始文件。

## 用户体验

### 从检索结果创建

检索结果表或命中片段预览中提供“保存为卡片”。用户可确认标题并填写结论、备注、专题目录和收藏状态。创建完成后保留当前命中片段作为重点内容，并把来源信息写入卡片来源。

如果结果只有文件名命中而没有具体分块，仍允许创建卡片，但重点片段可以为空，来源保留文件信息。

### 卡片管理

新增“知识卡片”页面，包含：

- 关键词搜索。
- 收藏夹筛选。
- 专题目录筛选。
- 卡片列表，显示标题、结论摘要、来源数量、关联数量、收藏状态和更新时间。
- 卡片详情编辑：标题、重点片段、结论、备注、专题目录、收藏状态。
- 来源列表和关联卡片列表。
- 删除卡片、建立关联、解除关联。

首轮界面使用现有 PySide6 控件和白底黑字主题，不引入新的 UI 框架。

### Markdown 导出

单卡片导出包含：标题、结论、重点片段、个人备注、专题目录、来源引用和关联卡片标题。专题目录导出包含目录标题，以及目录内卡片的上述内容。导出内容使用 UTF-8 Markdown，来源链接使用本地文件路径；没有路径时保留可读的来源描述。

## 数据模型

新增四张表：

### `card_folders`

- `id`：主键。
- `name`：目录名，不能为空且唯一。
- `parent_id`：可为空，支持后续目录树。
- `created_at`、`updated_at`。

### `knowledge_cards`

- `id`：主键。
- `folder_id`：可为空，关联专题目录。
- `title`：卡片标题，不能为空。
- `highlight`：重点片段。
- `conclusion`：结论。
- `notes`：个人备注。
- `is_favorite`：收藏状态。
- `created_at`、`updated_at`。

### `knowledge_card_sources`

- `id`：主键。
- `card_id`：所属卡片。
- `document_id`、`chunk_id`：可为空，关联当前文档和分块。
- `source_name`、`source_path`、`page_number`、`chunk_index`：来源快照。
- `excerpt`：创建卡片时保存的命中片段快照。
- `created_at`。

文档或分块删除时只将关联 ID 置空，不删除来源快照，避免卡片内容失去引用上下文。

### `knowledge_card_relations`

- `card_id`、`related_card_id`：两个不同卡片的 ID，使用排序后的组合保存，保证关联无向且不重复。
- `relation_type`：首轮默认为 `related`，为以后扩展“前置知识/对比/补充”保留字段。
- `created_at`。

## 服务接口

新增 `KnowledgeCardService`，由 `service_factory.create_knowledge_card_service()` 创建，并复用现有 `DatabaseManager`。核心接口：

- `create_folder(name, parent_id=None)`、`list_folders()`、`delete_folder(folder_id)`。
- `create_card(title, highlight='', conclusion='', notes='', folder_id=None, is_favorite=False, source=None)`。
- `get_card(card_id)`、`list_cards(keyword=None, folder_id=None, favorite_only=False)`。
- `update_card(card_id, **fields)`、`delete_card(card_id)`。
- `add_relation(card_id, related_card_id, relation_type='related')`、`remove_relation(...)`。
- `export_card_markdown(card_id)`、`export_folder_markdown(folder_id)`。

`KnowledgeBaseService` 同时提供创建卡片的便捷代理，使检索页可以继续只依赖现有知识库服务对象。

## 约束与校验

- 标题去除首尾空白，空标题拒绝保存。
- 重点片段、结论、备注允许为空。
- 目录名去除首尾空白，空目录名拒绝保存，重复目录名不重复创建。
- 不能把卡片与自身建立关联。
- 已存在的卡片关联再次添加时保持幂等。
- 删除目录时，目录内卡片移到“未分类”，不删除卡片。
- 所有卡片和目录操作失败时向 UI 返回明确错误，不影响已有检索结果。

## 方案比较

### 方案一：轻量卡片方案（采用）

卡片、来源快照、目录和关联独立建模，复用现有检索结果和 SQLite。实现闭环快、依赖少，后续可自然加入批注和图谱视图。

### 方案二：文档批注方案

把卡片做成原文页码/分块批注的聚合视图。原文定位更强，但对非分页内容和文档变更处理复杂，不适合作为首轮范围。

### 方案三：卡片知识图谱方案

首轮直接做关系类型、反向链接和图谱交互。扩展性强，但会把主要工作转移到复杂交互，不能优先解决知识沉淀闭环。

## 验收标准

- 从搜索结果创建卡片后，重启应用仍可看到卡片、重点片段和来源信息。
- 卡片可收藏、编辑、移动到目录，删除目录不会删除卡片。
- 任意两个卡片可以建立一次关联，并可以解除。
- 单卡片和专题目录均能导出可读 Markdown。
- 原有测试继续通过，新增卡片数据层、服务层和界面层测试覆盖核心行为。
