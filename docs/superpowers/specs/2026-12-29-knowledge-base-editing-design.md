# 知识库信息编辑设计

## 目标

补齐知识库管理中的基础编辑能力，让用户可以维护知识库名称和描述，而不是只能新建或删除。

## 范围

- 在 `DatabaseManager` 增加更新知识库接口。
- 在 `KnowledgeBaseService` 增加对应代理。
- 知识库页面增加“编辑选中”按钮和编辑对话框。
- 名称去除首尾空格，不能为空；描述允许为空。
- 默认知识库（ID=1）允许修改名称和描述，但仍不可删除。
- 编辑后刷新知识库列表，保持当前选中项。

本轮不增加知识库图标、权限、标签、默认导入策略或目录树等扩展设置。

## 方案

采用编辑对话框，而不是表格直接编辑。对话框能在提交前完整校验名称，取消操作不会产生半成品数据，也符合现有文档详情编辑模式。

## 接口

- `DatabaseManager.update_knowledge_base(kb_id, name, description='') -> dict | None`
- `KnowledgeBaseService.update_knowledge_base(kb_id, name, description='') -> dict | None`
- `KnowledgeBasesPage.edit_selected()` 打开对话框并保存选中知识库。

## 验收标准

- 编辑后的名称和描述重启后仍然存在。
- 空名称被拒绝，首尾空格不会保存。
- 默认知识库可以编辑但删除行为不变。
- 编辑页面有对应测试，原有测试全部通过。
