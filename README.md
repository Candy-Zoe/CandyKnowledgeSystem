# CandyKnowledgeSystem

一个本地桌面端知识库工具，核心目标是：用项目内的解析代码读取各种文件内容，导入 SQLite 知识库，再通过关键词快速定位原文。

完整的中文项目说明见：[docs/项目中文说明.md](docs/项目中文说明.md)。

## 当前核心功能

1. **自研文档解析工具集**
   - 统一入口：`core/parser_toolkit.py`
   - 解析调度：`core/document_parser.py`
   - 格式解析器：`core/parsers/`
   - 支持 PDF、DOCX/DOC、TXT/Markdown、XLSX/XLS、PPTX/PPT、EPUB、RTF、OpenDocument、MHTML、CSV/TSV、JSON/XML/YAML/TOML、代码文件、字幕、ZIP、图片 OCR、音视频元数据等。
   - DOCX、XLSX、PPTX、EPUB、RTF、OpenDocument、MHTML 等优先使用项目内代码解析。PDF 已调整为纯 Python 解析优先，第三方库只作为兼容回退。
   - 容器类文档会扫描内嵌图片、音频、视频资源，并把资源清单写入索引文本。

2. **SQLite 知识库**
   - 上传文件后自动解析、分块、写入 `data/knowledge.db`。
   - 支持一次选择多个文件批量导入。
   - “文件处理”中心会持久化批量任务，显示每个文件的进度、结果和错误原因。
   - 支持暂停、继续、取消剩余任务、失败重试；未变化文件会自动跳过解析。
   - 支持多个知识库分类管理，文档和知识库是多对多关系。
   - 知识库管理页支持编辑名称和描述；默认知识库也可以改名，但仍不能删除。
   - 文档管理页可以把选中文档复制到其他知识库、移动到其他知识库，或只从指定知识库移除；“彻底删除文档”会明确删除文档本体及其全部关联。
   - 打开文档详情可以通过复选框一次维护该文档关联的多个知识库，关联保存与标签、收藏、备注保存相互独立。
   - 文档删除默认进入回收站，保留内容和关联；可以恢复，只有回收站中的“永久删除”才会真正清理文档。
   - 文档记录、分块内容、全文检索索引都保存在 SQLite。

3. **关键词检索与原文预览**
   - 在“内容检索”页输入一个或多个关键词。
   - 可选择“全部关键词”或“任一关键词”。
   - 搜索同时覆盖正文和文件名，支持中文短词/子串检索，并按相关度排序。
   - 可按知识库和文件类型筛选，结果显示相关度、命中来源、命中词和摘要。
   - 双击结果或点击“查看原文”，可以查看命中片段及前后上下文，关键词会高亮显示。
   - 选中结果后，页面下方会直接显示命中片段和相邻上下文，不必每次双击。
   - 选中搜索结果后可以点击“打开原文件”；PDF 会尽量按检索片段里的页码打开到对应页。

4. **导入性能设置**
   - 普通 PDF 默认使用快速文本解析，不逐页执行表格识别，也不人为休眠。
   - 需要识别复杂 PDF 表格时，可在上传页手动开启“PDF 表格提取（较慢）”。

5. **知识卡片与个人笔记**
   - 在内容检索页选中命中结果后，可以保存为知识卡片，保留重点片段、来源文件、页码和分块信息。
   - 卡片支持编辑结论和个人备注、加入收藏夹、归档到专题目录，以及建立卡片关联。
   - “知识卡片”页面支持关键词/专题/收藏筛选，单卡片或专题目录导出为 UTF-8 Markdown。

## 启动

```bash
pip install -r requirements.txt
python CandyTool.py
```

## 项目结构

```text
CandyTool.py                 桌面应用入口
config.py                    本地配置
core/
  parser_toolkit.py          解析工具统一入口
  document_parser.py         文件类型调度与嵌入资源扫描
  parsers/                   各格式解析器集合
  ingestion_service.py       文件导入编排：解析、分块、状态和保存
  ingestion_job_service.py   批量文件处理任务调度
  knowledge_base_service.py  知识库、文档和检索应用服务
  knowledge_card_service.py  知识卡片、来源和 Markdown 导出服务
  service_factory.py         桌面端服务组装入口
  database.py                SQLite 知识库与检索
  text_processor.py          文本分块
gui/
  main_window.py             主窗口
  pages/
    upload_page.py           文件处理中心与任务历史
    search_page.py           关键词检索与原文预览
    documents_page.py        文档管理
  knowledge_bases_page.py  知识库管理
    cards_page.py            知识卡片与个人笔记
  workers/                   后台导入/编辑任务
data/
  knowledge.db               SQLite 数据库
```

## 核心模块边界

系统在产品层面分为“文件解析”和“知识库处理”两大模块；代码层面进一步拆成四个职责单元：

- 文件解析层：`document_parser.py`、`parser_toolkit.py` 和 `parsers/`，只负责把文件转换为文本/元数据。
- 内容处理层：`text_processor.py`，负责文本分块和 token 统计。
- 知识库服务层：`ingestion_service.py` 和 `knowledge_base_service.py`，负责导入、检索、文档及知识库管理用例。
- 持久化层：`database.py`，负责 SQLite、FTS5、表结构和查询实现。

GUI 页面和后台 worker 通过 `service_factory.py` 获取应用服务，不直接操作 SQLite。详细设计见 [`docs/superpowers/specs/2026-12-28-knowledge-base-architecture-design.md`](docs/superpowers/specs/2026-12-28-knowledge-base-architecture-design.md)。
