from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QLineEdit, QComboBox, QTableWidget, QTableWidgetItem, QCheckBox,
    QDialog, QTextEdit, QMessageBox, QSplitter, QScrollArea, QFileDialog,
    QInputDialog, QAbstractItemView, QApplication, QFormLayout, QPlainTextEdit,
    QDialogButtonBox
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QPixmap
import html
import re
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import config
from core.service_factory import create_knowledge_base_service
from core.export_service import ResultExportService


class PdfPagePreviewDialog(QDialog):
    """使用 PyMuPDF 渲染命中页，避免依赖外部阅读器的跳页参数。"""

    def __init__(self, file_path: str, page_number: int, parent=None):
        super().__init__(parent)
        self.file_path = file_path
        self.document = None
        self.page_count = 0
        try:
            self.current_page = int(page_number)
        except (TypeError, ValueError):
            self.current_page = 1
        self.resize(900, 800)

        layout = QVBoxLayout(self)
        self.setWindowTitle("PDF 原文预览")
        self.info_label = QLabel(os.path.basename(file_path))
        self.info_label.setStyleSheet("color: #4b5563; font-size: 13px;")
        layout.addWidget(self.info_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        self.image_label.setStyleSheet("background-color: #f3f4f6;")
        scroll.setWidget(self.image_label)
        layout.addWidget(scroll, 1)

        navigation_row = QHBoxLayout()
        self.previous_btn = QPushButton("上一页")
        self.previous_btn.clicked.connect(self.go_previous)
        self.page_label = QLabel("页码加载中")
        self.page_label.setAlignment(Qt.AlignCenter)
        self.page_input = QLineEdit()
        self.page_input.setFixedWidth(64)
        self.page_input.setAlignment(Qt.AlignCenter)
        self.page_input.setPlaceholderText("页码")
        self.page_input.returnPressed.connect(self.jump_to_page)
        jump_btn = QPushButton("跳转")
        jump_btn.clicked.connect(self.jump_to_page)
        self.next_btn = QPushButton("下一页")
        self.next_btn.clicked.connect(self.go_next)
        navigation_row.addStretch()
        navigation_row.addWidget(self.previous_btn)
        navigation_row.addWidget(self.page_label)
        navigation_row.addWidget(self.page_input)
        navigation_row.addWidget(jump_btn)
        navigation_row.addWidget(self.next_btn)
        navigation_row.addStretch()
        layout.addLayout(navigation_row)

        btn_row = QHBoxLayout()
        self.system_open_btn = QPushButton("调用系统程序打开 PDF")
        self.system_open_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(file_path))
        )
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        btn_row.addStretch()
        btn_row.addWidget(self.system_open_btn)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        try:
            import fitz

            self.document = fitz.open(file_path)
            self.page_count = len(self.document)
            if self.page_count <= 0:
                raise ValueError("PDF 没有可预览页面")
            self.current_page = self._clamp_page(self.current_page)
            self._load_page(self.current_page)
        except Exception as exc:
            self.page_count = 0
            self.page_label.setText("无法读取页数")
            self.page_input.clear()
            self.page_input.setEnabled(False)
            self.previous_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.image_label.setText(f"PDF 页面预览失败：{exc}")

    def _clamp_page(self, page_number: int) -> int:
        if self.page_count <= 0:
            return 1
        return max(1, min(int(page_number), self.page_count))

    def _update_navigation_state(self):
        has_pages = self.page_count > 0
        self.page_label.setText(
            f"第 {self.current_page} / {self.page_count} 页" if has_pages else "无法读取页数"
        )
        self.page_input.setText(str(self.current_page) if has_pages else "")
        self.page_input.setEnabled(has_pages)
        self.previous_btn.setEnabled(has_pages and self.current_page > 1)
        self.next_btn.setEnabled(has_pages and self.current_page < self.page_count)
        if has_pages:
            self.setWindowTitle(
                f"PDF 原文预览 - 第 {self.current_page} 页 / 共 {self.page_count} 页"
            )

    def _load_page(self, page_number: int):
        if self.document is None or self.page_count <= 0:
            return

        self.current_page = self._clamp_page(page_number)
        self._update_navigation_state()
        try:
            import fitz

            page = self.document.load_page(self.current_page - 1)
            pixmap = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
            image = QImage(
                pixmap.samples,
                pixmap.width,
                pixmap.height,
                pixmap.stride,
                QImage.Format_RGB888,
            ).copy()
            self.image_label.setPixmap(QPixmap.fromImage(image))
        except Exception as exc:
            self.image_label.setText(f"PDF 页面预览失败：{exc}")

    def go_previous(self):
        self._load_page(self.current_page - 1)

    def go_next(self):
        self._load_page(self.current_page + 1)

    def jump_to_page(self):
        try:
            target_page = int(self.page_input.text().strip())
        except (TypeError, ValueError):
            self.page_input.setText(str(self.current_page))
            return

        if target_page < 1 or target_page > self.page_count:
            self.page_input.setText(str(self.current_page))
            return
        self._load_page(target_page)

    def closeEvent(self, event):
        if self.document is not None:
            self.document.close()
            self.document = None
        super().closeEvent(event)


class SearchResultDialog(QDialog):
    def __init__(self, result: dict, keywords=None, parent=None):
        super().__init__(parent)
        self.result = result
        self.keywords = keywords or []
        self.setWindowTitle(f"原文预览 - {result.get('original_name', '')}")
        self.setMinimumSize(900, 650)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; color: #111827; }
            QLabel { color: #111827; }
            QTextEdit {
                background-color: #ffffff;
                color: #111827;
                border: 1px solid #d1d5db;
                border-radius: 6px;
                padding: 8px;
                font-size: 14px;
            }
            QPushButton {
                background-color: #ffffff;
                color: #111827;
                border: 1px solid #d1d5db;
                padding: 8px 18px;
                border-radius: 4px;
            }
            QPushButton:hover { background-color: #f3f4f6; }
        """)

        layout = QVBoxLayout(self)
        info = QLabel(
            f"文件: {result.get('original_name', '')} | "
            f"类型: {result.get('file_type', '')} | "
            f"片段: {result.get('chunk_index', 0) + 1}/{result.get('total_chunks', 0)} | "
            f"相关度: {result.get('relevance_score', 0):.1f} | "
            f"命中: {self._match_summary()} | "
            f"页码: {self._page_text()}"
        )
        info.setStyleSheet("color: #4b5563; font-size: 13px;")
        layout.addWidget(info)

        path_label = QLabel(f"路径: {result.get('file_path', '')}")
        path_label.setStyleSheet("color: #6b7280; font-size: 12px;")
        path_label.setWordWrap(True)
        layout.addWidget(path_label)

        text = QTextEdit()
        text.setReadOnly(True)
        text.setHtml(self._format_context_html(result, self.keywords))
        layout.addWidget(text, 1)

        btn_row = QHBoxLayout()
        self.copy_citation_btn = QPushButton("复制引用")
        self.copy_citation_btn.clicked.connect(self.copy_citation)
        open_btn = QPushButton("打开原文")
        open_btn.clicked.connect(self.open_original)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        btn_row.addStretch()
        btn_row.addWidget(self.copy_citation_btn)
        btn_row.addWidget(open_btn)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _match_summary(self):
        sources = {
            "content": "正文",
            "filename": "文件名",
        }
        matched_terms = ", ".join(self.result.get("matched_terms", [])) or "无"
        source_text = ", ".join(
            sources.get(source, source) for source in self.result.get("match_sources", [])
        ) or "正文"
        return f"{matched_terms}（{source_text}）"

    def _page_text(self):
        page = self._infer_page_number(self.result)
        return str(page) if page else "未检测到"

    @staticmethod
    def _citation_text(result: dict) -> str:
        page = SearchResultDialog._infer_page_number(result)
        if page:
            location = f"第 {page} 页"
        elif result.get("chunk_index") is not None:
            location = f"分块 {int(result.get('chunk_index', 0)) + 1}"
        else:
            location = "未标注位置"
        content = result.get("snippet") or result.get("content")
        if not content:
            content = f"文件名命中：{result.get('original_name', '')}".rstrip("：")
        return (
            f"文件：{result.get('original_name', '')}\n"
            f"位置：{location}\n"
            f"原文路径：{result.get('file_path', '')}\n"
            f"内容：{content}"
        )

    def copy_citation(self):
        try:
            QApplication.clipboard().setText(self._citation_text(self.result))
        except Exception as exc:
            QMessageBox.warning(self, "复制失败", f"无法复制引用到剪贴板：{exc}")
            return
        self.copy_citation_btn.setToolTip("引用已复制到剪贴板")

    def open_original(self):
        file_path = self.result.get("file_path", "")
        if not file_path or not os.path.exists(file_path):
            QMessageBox.warning(self, "打开失败", "原文件不存在或路径不可用")
            return

        page = self._infer_page_number(self.result)
        if self.result.get("file_type", "").lower() == "pdf" and page:
            dialog = PdfPagePreviewDialog(file_path, page, self)
            dialog.exec()
            return
        else:
            url = QUrl.fromLocalFile(file_path)

        if not QDesktopServices.openUrl(url):
            QMessageBox.warning(self, "打开失败", "无法调用系统默认程序打开原文")

    @staticmethod
    def _format_context_html(result: dict, keywords: list) -> str:
        context = result.get("context") or [result]
        parts = []
        target_id = result.get("id")
        for chunk in context:
            marker = "命中片段" if chunk.get("id") == target_id else "上下文片段"
            text = (
                f"[{marker} {chunk.get('chunk_index', 0) + 1}]\n"
                f"{chunk.get('content', '')}"
            )
            parts.append(SearchResultDialog._highlight_html(text, keywords))
        return "<br><br>".join(parts)

    @staticmethod
    def _highlight_html(text: str, keywords: list) -> str:
        escaped = html.escape(text).replace("\n", "<br>")
        terms = sorted([t for t in keywords if t], key=len, reverse=True)
        for term in terms:
            pattern = re.escape(html.escape(term))
            escaped = re.sub(
                pattern,
                lambda m: (
                    "<span style=\"color:#111827; background-color:#fef3c7; "
                    "font-weight:700; padding:1px 3px;\">"
                    + m.group(0)
                    + "</span>"
                ),
                escaped,
                flags=re.IGNORECASE,
            )
        return escaped

    @staticmethod
    def _infer_page_number(result: dict):
        if result.get("page_number"):
            return int(result["page_number"])
        texts = [result.get("content", "")]
        texts.extend([c.get("content", "") for c in result.get("context", [])])
        for text in texts:
            match = re.search(r"\[第\s*(\d+)\s*页\]", text or "")
            if match:
                return int(match.group(1))
        return None


class DocumentSearchResultDialog(QDialog):
    """展示文档汇总信息，并允许在多个命中分块之间切换。"""

    def __init__(self, result: dict, service, keywords=None, parent=None):
        super().__init__(parent)
        self.result = result
        self.service = service
        self.keywords = keywords or []
        self.current_detail = {}
        self.setWindowTitle(f"检索详情 - {result.get('original_name', '')}")
        self.setMinimumSize(900, 650)

        layout = QVBoxLayout(self)
        info = QLabel(
            f"文件: {result.get('original_name', '')} | "
            f"命中分块: {result.get('matched_chunk_count', 0)} | "
            f"页码: {', '.join(str(page) for page in result.get('matched_pages', [])) or '-'}"
        )
        info.setStyleSheet("color: #4b5563; font-size: 13px;")
        layout.addWidget(info)

        self.chunk_combo = QComboBox()
        chunks = result.get("chunks") or []
        for index, chunk in enumerate(chunks, 1):
            page = chunk.get("page_number") or "-"
            score = chunk.get("relevance_score", 0)
            self.chunk_combo.addItem(
                f"命中分块 {index} | 第 {page} 页 | 相关度 {score:.1f}",
                chunk.get("id"),
            )
        self.chunk_combo.currentIndexChanged.connect(self._load_selected_chunk)
        self.chunk_combo.setEnabled(bool(chunks))
        layout.addWidget(self.chunk_combo)

        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setStyleSheet("""
            QTextEdit {
                background-color: #ffffff;
                color: #111827;
                border: 1px solid #d1d5db;
                border-radius: 6px;
                padding: 8px;
                font-size: 14px;
            }
        """)
        layout.addWidget(self.preview_text, 1)

        btn_row = QHBoxLayout()
        self.copy_citation_btn = QPushButton("复制引用")
        self.copy_citation_btn.clicked.connect(self.copy_citation)
        open_btn = QPushButton("打开原文")
        open_btn.clicked.connect(self.open_original)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        btn_row.addStretch()
        btn_row.addWidget(self.copy_citation_btn)
        btn_row.addWidget(open_btn)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        if chunks:
            self._load_selected_chunk(0)
        else:
            self._show_filename_only_result()

    def _load_selected_chunk(self, index):
        if index < 0:
            return
        chunks = self.result.get("chunks") or []
        if index >= len(chunks):
            return
        chunk = chunks[index]
        try:
            detail = self.service.get_chunk_context(chunk["id"], radius=1) or dict(chunk)
        except Exception:
            detail = dict(chunk)
        detail.update({
            key: self.result[key]
            for key in ("original_name", "file_type", "file_path", "total_chunks")
            if key in self.result
        })
        detail.update({
            key: chunk[key]
            for key in ("matched_terms", "match_sources", "relevance_score", "snippet", "page_number")
            if key in chunk
        })
        self.current_detail = detail
        self.preview_text.setHtml(
            SearchResultDialog._format_context_html(detail, self.keywords)
        )

    def _show_filename_only_result(self):
        detail = dict(self.result)
        detail["content"] = self.result.get("snippet") or (
            f"文件名命中：{self.result.get('original_name', '')}"
        )
        detail["context"] = [detail]
        self.current_detail = detail
        self.preview_text.setHtml(
            SearchResultDialog._format_context_html(detail, self.keywords)
        )

    def open_original(self):
        detail = self.current_detail or self.result
        dialog = SearchResultDialog(detail, keywords=self.keywords, parent=self)
        dialog.open_original()

    def copy_citation(self):
        detail = self.current_detail or self.result
        try:
            QApplication.clipboard().setText(SearchResultDialog._citation_text(detail))
        except Exception as exc:
            QMessageBox.warning(self, "复制失败", f"无法复制引用到剪贴板：{exc}")


class SearchCardDialog(QDialog):
    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.setWindowTitle("保存为知识卡片")
        self.resize(560, 340)
        layout = QFormLayout(self)
        default_title = result.get("original_name") or "知识卡片"
        self.title_edit = QLineEdit(default_title)
        self.conclusion_edit = QPlainTextEdit()
        self.notes_edit = QPlainTextEdit()
        self.conclusion_edit.setMinimumHeight(70)
        self.notes_edit.setMinimumHeight(70)
        layout.addRow("标题", self.title_edit)
        layout.addRow("结论", self.conclusion_edit)
        layout.addRow("个人备注", self.notes_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self):
        return {
            "title": self.title_edit.text().strip(),
            "conclusion": self.conclusion_edit.toPlainText().strip(),
            "notes": self.notes_edit.toPlainText().strip(),
        }


class SearchPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.results = []
        self.service = None
        self.search_offset = 0
        self.search_page_size = 50
        self.has_more_results = False
        self.search_meta = {}
        self.search_history = []
        self.saved_searches = []
        self.init_ui()

    def _get_service(self):
        if self.service is None:
            self.service = create_knowledge_base_service()
        return self.service

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(24, 24, 24, 24)

        title = QLabel("内容检索")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #111827;")
        layout.addWidget(title)

        search_row = QHBoxLayout()
        self.keyword_input = QLineEdit()
        self.keyword_input.setPlaceholderText("输入一个或多个关键词，用空格或逗号分隔")
        self.keyword_input.returnPressed.connect(self.search)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("全部关键词", "all")
        self.mode_combo.addItem("任一关键词", "any")

        self.kb_combo = QComboBox()
        self.kb_combo.setMinimumWidth(160)

        self.file_type_combo = QComboBox()
        self.file_type_combo.setMinimumWidth(120)
        self.file_type_combo.addItem("所有类型", None)

        self.tag_input = QLineEdit()
        self.tag_input.setPlaceholderText("标签筛选")
        self.tag_input.setMinimumWidth(100)

        self.favorite_only = QCheckBox("只看收藏")

        self.sort_combo = QComboBox()
        self.sort_combo.setMinimumWidth(120)
        self.sort_combo.addItem("相关度优先", "relevance")
        self.sort_combo.addItem("文件名优先", "filename")
        self.sort_combo.setToolTip("排序方式会在下一次搜索时生效")

        search_btn = QPushButton("搜索")
        search_btn.clicked.connect(self.search)

        search_row.addWidget(self.keyword_input, 1)
        search_row.addWidget(self.mode_combo)
        search_row.addWidget(self.kb_combo)
        search_row.addWidget(self.file_type_combo)
        search_row.addWidget(self.tag_input)
        search_row.addWidget(self.favorite_only)
        search_row.addWidget(self.sort_combo)
        search_row.addWidget(search_btn)
        layout.addLayout(search_row)

        workbench_row = QHBoxLayout()
        self.history_combo = QComboBox()
        self.history_combo.setMinimumWidth(180)
        self.history_combo.addItem("最近搜索", None)
        self.history_combo.activated.connect(
            lambda index: self.restore_history_search(index - 1)
        )
        self.saved_search_combo = QComboBox()
        self.saved_search_combo.setMinimumWidth(180)
        self.saved_search_combo.addItem("保存的搜索", None)
        self.saved_search_combo.activated.connect(
            lambda index: self.restore_saved_search(index - 1)
        )
        self.saved_search_combo.currentIndexChanged.connect(
            self._update_saved_search_actions
        )
        self.save_search_btn = QPushButton("保存当前搜索")
        self.save_search_btn.clicked.connect(self.save_current_search)
        self.rename_saved_btn = QPushButton("重命名")
        self.rename_saved_btn.clicked.connect(self.rename_saved_search)
        self.rename_saved_btn.setEnabled(False)
        self.delete_saved_btn = QPushButton("删除保存搜索")
        self.delete_saved_btn.clicked.connect(self.delete_saved_search)
        self.delete_saved_btn.setEnabled(False)
        workbench_row.addWidget(QLabel("历史"))
        workbench_row.addWidget(self.history_combo)
        workbench_row.addWidget(QLabel("已保存"))
        workbench_row.addWidget(self.saved_search_combo)
        workbench_row.addWidget(self.save_search_btn)
        workbench_row.addWidget(self.rename_saved_btn)
        workbench_row.addWidget(self.delete_saved_btn)
        workbench_row.addStretch()
        layout.addLayout(workbench_row)

        self.status_label = QLabel("输入关键词后搜索，双击结果查看原文上下文。")
        self.status_label.setStyleSheet("color: #4b5563; font-size: 12px;")
        layout.addWidget(self.status_label)

        self.table = QTableWidget()
        self.table.setColumnCount(11)
        self.table.setHorizontalHeaderLabels([
            "文件", "类型", "相关度", "命中分块", "页码", "命中来源", "命中词", "标签", "收藏", "摘要", "路径"
        ])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.doubleClicked.connect(self.open_selected)
        self.preview_text = QTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setPlaceholderText("选中搜索结果后，这里会直接显示命中片段和前后上下文。")
        self.preview_text.setMinimumHeight(180)
        self.preview_text.setStyleSheet("""
            QTextEdit {
                background-color: #ffffff;
                color: #111827;
                border: 1px solid #d1d5db;
                border-radius: 6px;
                padding: 8px;
                font-size: 13px;
            }
        """)
        self.table.itemSelectionChanged.connect(self.preview_selected)
        self.table.itemSelectionChanged.connect(self._update_selection_actions)
        result_splitter = QSplitter(Qt.Vertical)
        result_splitter.addWidget(self.table)
        result_splitter.addWidget(self.preview_text)
        result_splitter.setStretchFactor(0, 3)
        result_splitter.setStretchFactor(1, 2)
        layout.addWidget(result_splitter, 1)

        btn_row = QHBoxLayout()
        open_btn = QPushButton("预览原文")
        open_btn.clicked.connect(self.open_selected)
        open_file_btn = QPushButton("打开原文")
        open_file_btn.clicked.connect(self.open_original_file)
        self.load_more_btn = QPushButton("加载更多")
        self.load_more_btn.clicked.connect(self.load_more_results)
        self.load_more_btn.setEnabled(False)
        self.export_btn = QPushButton("导出结果")
        self.export_btn.clicked.connect(self.export_results)
        self.export_btn.setEnabled(False)
        self.favorite_selected_btn = QPushButton("收藏选中")
        self.favorite_selected_btn.clicked.connect(lambda: self.set_selected_favorite(True))
        self.favorite_selected_btn.setEnabled(False)
        self.unfavorite_selected_btn = QPushButton("取消收藏")
        self.unfavorite_selected_btn.clicked.connect(lambda: self.set_selected_favorite(False))
        self.unfavorite_selected_btn.setEnabled(False)
        self.export_selected_btn = QPushButton("导出选中")
        self.export_selected_btn.clicked.connect(self.export_selected_results)
        self.export_selected_btn.setEnabled(False)
        self.save_card_btn = QPushButton("保存为卡片")
        self.save_card_btn.clicked.connect(self.save_selected_as_card)
        self.save_card_btn.setEnabled(False)
        refresh_btn = QPushButton("刷新知识库")
        refresh_btn.clicked.connect(self.load_knowledge_bases)
        btn_row.addWidget(open_btn)
        btn_row.addWidget(open_file_btn)
        btn_row.addWidget(self.load_more_btn)
        btn_row.addWidget(self.export_btn)
        btn_row.addWidget(self.favorite_selected_btn)
        btn_row.addWidget(self.unfavorite_selected_btn)
        btn_row.addWidget(self.export_selected_btn)
        btn_row.addWidget(self.save_card_btn)
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def showEvent(self, event):
        super().showEvent(event)
        self.load_knowledge_bases()
        self.load_search_workbench_state()

    def load_knowledge_bases(self):
        current = self.kb_combo.currentData()
        self.kb_combo.clear()
        self.kb_combo.addItem("所有知识库", None)
        try:
            service = self._get_service()
            for kb in service.list_knowledge_bases():
                self.kb_combo.addItem(kb["name"], kb["id"])
        except Exception:
            pass
        if current is not None:
            idx = self.kb_combo.findData(current)
            if idx >= 0:
                self.kb_combo.setCurrentIndex(idx)
        self.load_file_types()

    def load_file_types(self):
        current = self.file_type_combo.currentData()
        self.file_type_combo.clear()
        self.file_type_combo.addItem("所有类型", None)
        try:
            for file_type in self._get_service().list_file_types(self.kb_combo.currentData()):
                self.file_type_combo.addItem(file_type.upper(), file_type)
        except Exception:
            pass
        if current:
            idx = self.file_type_combo.findData(current)
            if idx >= 0:
                self.file_type_combo.setCurrentIndex(idx)

    def _current_search_criteria(self) -> dict:
        return {
            "keywords": self.keyword_input.text().strip(),
            "match_mode": self.mode_combo.currentData() or "all",
            "kb_id": self.kb_combo.currentData(),
            "file_type": self.file_type_combo.currentData(),
            "tag": self.tag_input.text().strip(),
            "favorite_only": self.favorite_only.isChecked(),
            "sort_by": self.sort_combo.currentData() or "relevance",
        }

    @staticmethod
    def _set_combo_data(combo, value):
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)
        elif combo.count():
            combo.setCurrentIndex(0)

    def _apply_search_criteria(self, criteria: dict) -> None:
        criteria = criteria if isinstance(criteria, dict) else {}
        self.keyword_input.setText(str(criteria.get("keywords") or ""))
        self._set_combo_data(self.mode_combo, criteria.get("match_mode") or "all")
        self._set_combo_data(self.kb_combo, criteria.get("kb_id"))
        self.load_file_types()
        self._set_combo_data(self.file_type_combo, criteria.get("file_type"))
        self.tag_input.setText(str(criteria.get("tag") or ""))
        self.favorite_only.setChecked(bool(criteria.get("favorite_only")))
        self._set_combo_data(self.sort_combo, criteria.get("sort_by") or "relevance")

    @staticmethod
    def _search_criteria_label(criteria: dict) -> str:
        keywords = str((criteria or {}).get("keywords") or "").strip()
        return keywords or "未命名搜索"

    def load_search_history(self):
        try:
            history = self._get_service().list_search_history(limit=20)
        except Exception:
            history = []
        self.search_history = history or []
        self.history_combo.blockSignals(True)
        self.history_combo.clear()
        self.history_combo.addItem("最近搜索", None)
        for item in self.search_history:
            self.history_combo.addItem(
                self._search_criteria_label(item.get("criteria", {})),
                item.get("id"),
            )
        self.history_combo.setCurrentIndex(0)
        self.history_combo.blockSignals(False)

    def load_saved_searches(self):
        try:
            saved_searches = self._get_service().list_saved_searches()
        except Exception:
            saved_searches = []
        self.saved_searches = saved_searches or []
        self.saved_search_combo.blockSignals(True)
        self.saved_search_combo.clear()
        self.saved_search_combo.addItem("保存的搜索", None)
        for item in self.saved_searches:
            self.saved_search_combo.addItem(item.get("name", "未命名搜索"), item.get("id"))
        self.saved_search_combo.setCurrentIndex(0)
        self.saved_search_combo.blockSignals(False)
        self._update_saved_search_actions()

    def load_search_workbench_state(self):
        self.load_search_history()
        self.load_saved_searches()

    def restore_history_search(self, index: int) -> None:
        if index < 0 or index >= len(self.search_history):
            return
        self._apply_search_criteria(self.search_history[index].get("criteria", {}))
        self.search()

    def restore_saved_search(self, index: int) -> None:
        if index < 0 or index >= len(self.saved_searches):
            return
        self._apply_search_criteria(self.saved_searches[index].get("criteria", {}))
        self.search()

    def _update_saved_search_actions(self, *_):
        enabled = self.saved_search_combo.currentIndex() > 0
        self.rename_saved_btn.setEnabled(enabled)
        self.delete_saved_btn.setEnabled(enabled)

    def save_current_search(self):
        name, accepted = QInputDialog.getText(self, "保存搜索", "名称：")
        if not accepted:
            return
        if not name.strip():
            QMessageBox.information(self, "提示", "请输入保存搜索的名称")
            return
        criteria = self._current_search_criteria()
        if not criteria["keywords"]:
            QMessageBox.information(self, "提示", "请输入关键词后再保存搜索")
            return
        try:
            self._get_service().create_saved_search(name, criteria)
            self.load_saved_searches()
            self.status_label.setText(f"已保存搜索：{name.strip()}")
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def rename_saved_search(self):
        index = self.saved_search_combo.currentIndex() - 1
        if index < 0 or index >= len(self.saved_searches):
            return
        current = self.saved_searches[index]
        name, accepted = QInputDialog.getText(
            self, "重命名搜索", "名称：", text=current.get("name", "")
        )
        if not accepted or not name.strip():
            return
        try:
            self._get_service().update_saved_search(
                current["id"], name, current.get("criteria", {})
            )
            self.load_saved_searches()
        except Exception as exc:
            QMessageBox.warning(self, "重命名失败", str(exc))

    def delete_saved_search(self):
        index = self.saved_search_combo.currentIndex() - 1
        if index < 0 or index >= len(self.saved_searches):
            return
        current = self.saved_searches[index]
        answer = QMessageBox.question(
            self,
            "删除保存搜索",
            f"确定删除“{current.get('name', '')}”吗？",
        )
        if answer != QMessageBox.Yes:
            return
        try:
            self._get_service().delete_saved_search(current["id"])
            self.load_saved_searches()
        except Exception as exc:
            QMessageBox.warning(self, "删除失败", str(exc))

    def search(self):
        keywords = self.keyword_input.text().strip()
        if not keywords:
            QMessageBox.information(self, "提示", "请输入关键词")
            return

        self.search_offset = 0
        self.results = []
        self.has_more_results = False
        self._fetch_results(reset=True)

    def load_more_results(self):
        if self.has_more_results:
            self._fetch_results(reset=False)

    def _fetch_results(self, reset=False):
        keywords = self.keyword_input.text().strip()

        try:
            payload = self._get_service().search_documents_with_meta(
                keywords,
                kb_id=self.kb_combo.currentData(),
                match_mode=self.mode_combo.currentData(),
                file_types=([self.file_type_combo.currentData()]
                            if self.file_type_combo.currentData() else None),
                tag=self.tag_input.text().strip() or None,
                favorite_only=self.favorite_only.isChecked(),
                limit=self.search_page_size + 1,
                offset=self.search_offset,
                sort_by=self.sort_combo.currentData() or "relevance",
            )
            fetched = payload.get("results", [])
            if reset:
                record_history = getattr(self._get_service(), "record_search_history", None)
                if record_history:
                    try:
                        record_history(self._current_search_criteria(), max_items=20)
                        self.load_search_history()
                    except Exception:
                        # 搜索历史是附加能力，持久化失败不能影响当前结果展示。
                        pass
            self.search_meta = payload
            self.has_more_results = bool(payload.get("has_more")) or len(fetched) > self.search_page_size
            page_results = fetched[:self.search_page_size]
            if reset:
                self.results = page_results
            else:
                self.results.extend(page_results)
            self.search_offset += len(page_results)
            self.load_more_btn.setEnabled(self.has_more_results)
            self.export_btn.setEnabled(bool(self.results))
            self.populate_table()
            if self.results:
                sort_text = "文件名" if self.sort_combo.currentData() == "filename" else "相关度"
                total = payload.get("total", len(self.results))
                duration = payload.get("duration_ms")
                status_parts = [
                    f"已加载 {len(self.results)} 个文档，共 {total} 个文档",
                    f"本次耗时 {duration} ms" if duration is not None else "",
                    f"按{sort_text}排序",
                ]
                if payload.get("truncated"):
                    status_parts.append("结果可能被截断，请缩小范围")
                elif self.has_more_results:
                    status_parts.append("还有更多结果，点击“加载更多”继续")
                else:
                    status_parts.append("已显示全部结果")
                self.status_label.setText(
                    "，".join(part for part in status_parts if part)
                )
            else:
                self.status_label.setText(
                    "没有找到结果。可以尝试缩短关键词、切换为“任一关键词”或取消文件类型筛选。"
                )
        except Exception as e:
            self.has_more_results = False
            self.search_meta = {}
            self.load_more_btn.setEnabled(False)
            self.export_btn.setEnabled(False)
            self.status_label.setText(f"搜索失败：{e}")
            QMessageBox.warning(self, "搜索失败", str(e))

    def _export_result_items(self, results, default_name):
        if not results:
            return
        output_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出检索结果",
            default_name,
            "Markdown (*.md);;文本文件 (*.txt);;CSV 文件 (*.csv)",
        )
        if not output_path:
            return
        suffix = os.path.splitext(output_path)[1].lower().lstrip(".")
        if suffix not in {"md", "txt", "csv"}:
            output_path += ".md"
            suffix = "md"
        try:
            count = ResultExportService.export(results, output_path, suffix)
            QMessageBox.information(self, "导出完成", f"已导出 {count} 条结果：\n{output_path}")
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))

    def export_results(self):
        self._export_result_items(self.results, "search_results.md")

    def _selected_results(self) -> list:
        if not self.table.selectionModel():
            return []
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        return [self.results[row] for row in rows if 0 <= row < len(self.results)]

    def _update_selection_actions(self):
        selected = self._selected_results()
        enabled = bool(selected)
        self.favorite_selected_btn.setEnabled(enabled)
        self.unfavorite_selected_btn.setEnabled(enabled)
        self.export_selected_btn.setEnabled(enabled)
        self.save_card_btn.setEnabled(len(selected) == 1)

    def set_selected_favorite(self, favorite: bool):
        selected_rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        if not selected_rows:
            return
        service = self._get_service()
        changed = 0
        for row in selected_rows:
            if row < 0 or row >= len(self.results):
                continue
            item = self.results[row]
            document_id = item.get("document_id")
            if document_id is None:
                continue
            service.set_document_favorite(document_id, favorite)
            item["is_favorite"] = bool(favorite)
            if self.table.item(row, 8):
                self.table.item(row, 8).setText("是" if favorite else "")
            changed += 1
        self.status_label.setText(f"已{'' if favorite else '取消'}收藏 {changed} 个文档")

    def export_selected_results(self):
        self._export_result_items(self._selected_results(), "selected_search_results.md")

    def save_selected_as_card(self):
        selected = self._selected_results()
        if len(selected) != 1:
            return
        result = selected[0]
        dialog = SearchCardDialog(result, self)
        if dialog.exec() != QDialog.Accepted:
            return
        values = dialog.values()
        if not values["title"]:
            QMessageBox.information(self, "提示", "请输入卡片标题")
            return
        try:
            card_id = self._get_service().create_card_from_search_result(result, **values)
            self.status_label.setText(f"已保存为知识卡片 #{card_id}")
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def populate_table(self):
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(self.results))
        for row, item in enumerate(self.results):
            file_item = QTableWidgetItem(item.get("original_name", ""))
            file_item.setToolTip(item.get("file_path", ""))
            self.table.setItem(row, 0, file_item)
            self.table.setItem(row, 1, QTableWidgetItem(str(item.get("file_type", "")).upper()))
            score_item = QTableWidgetItem(f"{item.get('relevance_score', 0):.1f}")
            score_item.setTextAlignment(Qt.AlignCenter)
            score_item.setToolTip("相关度越高，结果越靠前")
            self.table.setItem(row, 2, score_item)
            chunk_count = item.get("matched_chunk_count", 0)
            self.table.setItem(row, 3, QTableWidgetItem(str(chunk_count)))
            page_text = ", ".join(str(page) for page in item.get("matched_pages", [])) or "-"
            self.table.setItem(row, 4, QTableWidgetItem(page_text))
            source_names = {"content": "正文", "filename": "文件名"}
            source_text = ", ".join(
                source_names.get(source, source)
                for source in item.get("match_sources", [])
            )
            self.table.setItem(row, 5, QTableWidgetItem(source_text))
            self.table.setItem(row, 6, QTableWidgetItem(", ".join(item.get("matched_terms", []))))
            self.table.setItem(row, 7, QTableWidgetItem(item.get("tags", "")))
            self.table.setItem(row, 8, QTableWidgetItem("是" if item.get("is_favorite") else ""))
            snippet_item = QTableWidgetItem(item.get("snippet", ""))
            snippet_item.setToolTip(item.get("content", ""))
            self.table.setItem(row, 9, snippet_item)
            path_item = QTableWidgetItem(item.get("file_path", ""))
            path_item.setToolTip(item.get("file_path", ""))
            self.table.setItem(row, 10, path_item)
        self.table.setColumnWidth(0, 190)
        self.table.setColumnWidth(1, 70)
        self.table.setColumnWidth(2, 70)
        self.table.setColumnWidth(3, 70)
        self.table.setColumnWidth(4, 90)
        self.table.setColumnWidth(5, 90)
        self.table.setColumnWidth(6, 150)
        self.table.setColumnWidth(7, 150)
        self.table.setColumnWidth(8, 55)
        self.table.setColumnWidth(9, 520)
        self.table.setColumnWidth(10, 260)
        self.table.setUpdatesEnabled(True)

    def preview_selected(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.results):
            self.preview_text.clear()
            return
        try:
            selected = self.results[row]
            detail = self._get_selected_detail(selected, radius=1)
            self.preview_text.setHtml(
                SearchResultDialog._format_context_html(detail, self._current_terms())
            )
        except Exception as exc:
            self.preview_text.setPlainText(f"预览失败：{exc}")

    def open_selected(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.results):
            QMessageBox.information(self, "提示", "请先选择一条结果")
            return
        try:
            selected = self.results[row]
            dialog = DocumentSearchResultDialog(
                selected,
                self._get_service(),
                keywords=self._current_terms(),
                parent=self,
            )
            dialog.exec()
        except Exception as e:
            QMessageBox.warning(self, "打开失败", str(e))

    def open_original_file(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.results):
            QMessageBox.information(self, "提示", "请先选择一条结果")
            return
        try:
            selected = self.results[row]
            dialog = DocumentSearchResultDialog(
                selected,
                self._get_service(),
                keywords=self._current_terms(),
                parent=self,
            )
            dialog.open_original()
        except Exception as e:
            QMessageBox.warning(self, "打开失败", str(e))

    def _current_terms(self):
        return [
            t.strip()
            for t in self.keyword_input.text().replace("，", " ").replace(",", " ").replace("；", " ").replace(";", " ").split()
            if t.strip()
        ]

    def _get_selected_detail(self, selected, radius=1):
        chunks = selected.get("chunks") or []
        if not chunks:
            detail = dict(selected)
            detail["content"] = selected.get("snippet") or (
                f"文件名命中：{selected.get('original_name', '')}"
            )
            detail["context"] = [detail]
            return detail

        chunk = chunks[0]
        detail = self._get_service().get_chunk_context(chunk["id"], radius=radius) or dict(chunk)
        detail.update({
            key: selected[key]
            for key in ("original_name", "file_type", "file_path", "total_chunks")
            if key in selected
        })
        detail.update({
            key: chunk[key]
            for key in ("matched_terms", "match_sources", "relevance_score", "snippet", "page_number")
            if key in chunk
        })
        return detail
