from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTableWidget, QTableWidgetItem, QInputDialog, QMessageBox, QDialog,
    QFormLayout, QLineEdit, QPlainTextEdit, QDialogButtonBox, QComboBox
)
from PySide6.QtCore import Qt
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import config
from core.service_factory import create_knowledge_base_service


class KnowledgeBaseEditDialog(QDialog):
    def __init__(self, knowledge_base, parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑知识库")
        self.resize(520, 260)
        layout = QFormLayout(self)
        self.name_edit = QLineEdit(str((knowledge_base or {}).get("name", "")))
        self.description_edit = QPlainTextEdit(str((knowledge_base or {}).get("description", "")))
        self.description_edit.setMinimumHeight(100)
        layout.addRow("名称", self.name_edit)
        layout.addRow("描述", self.description_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.save_btn = buttons.button(QDialogButtonBox.Save)
        layout.addRow(buttons)

    def values(self):
        return {
            "name": self.name_edit.text().strip(),
            "description": self.description_edit.toPlainText().strip(),
        }

    def accept(self):
        if not self.name_edit.text().strip():
            QMessageBox.information(self, "提示", "知识库名称不能为空")
            self.name_edit.setFocus()
            return
        super().accept()


class HealthIssueDialog(QDialog):
    def __init__(self, issue_name, documents, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"健康问题 - {issue_name}")
        self.resize(760, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"{issue_name}：{len(documents)} 个"))
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["ID", "文件名", "状态", "知识库", "路径"])
        self.table.setRowCount(len(documents))
        for row, document in enumerate(documents):
            self.table.setItem(row, 0, QTableWidgetItem(str(document.get("id", ""))))
            self.table.setItem(row, 1, QTableWidgetItem(str(document.get("original_name", ""))))
            self.table.setItem(row, 2, QTableWidgetItem(str(document.get("status", ""))))
            self.table.setItem(row, 3, QTableWidgetItem(str(document.get("kb_names", "") or "未关联")))
            self.table.setItem(row, 4, QTableWidgetItem(str(document.get("file_path", ""))))
        self.table.resizeColumnsToContents()
        layout.addWidget(self.table)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class KnowledgeBasesPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.service = None
        self.init_ui()

    def _get_service(self):
        if self.service is None:
            self.service = create_knowledge_base_service()
        return self.service

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        title = QLabel("知识库管理")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #111827;")
        layout.addWidget(title)

        btn_row = QHBoxLayout()
        add_btn = QPushButton("新建知识库")
        add_btn.clicked.connect(self.add_knowledge_base)
        self.edit_btn = QPushButton("编辑选中")
        self.edit_btn.clicked.connect(self.edit_selected)
        self.edit_btn.setEnabled(False)
        delete_btn = QPushButton("删除选中")
        delete_btn.clicked.connect(self.delete_selected)
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.load_data)
        self.health_btn = QPushButton("健康检查")
        self.health_btn.clicked.connect(self.show_health_report)
        btn_row.addWidget(add_btn)
        btn_row.addWidget(self.edit_btn)
        btn_row.addWidget(delete_btn)
        btn_row.addWidget(refresh_btn)
        btn_row.addWidget(self.health_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.health_label = QLabel("健康检查：尚未执行")
        self.health_label.setStyleSheet("color: #4b5563; font-size: 12px;")
        layout.addWidget(self.health_label)

        issue_row = QHBoxLayout()
        issue_row.addWidget(QLabel("问题定位:"))
        self.health_issue_combo = QComboBox()
        self.health_issue_btn = QPushButton("查看问题文档")
        self.health_issue_btn.clicked.connect(self.open_health_issue)
        issue_row.addWidget(self.health_issue_combo, 1)
        issue_row.addWidget(self.health_issue_btn)
        layout.addLayout(issue_row)
        self.health_issue_data = {}

        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "ID", "名称", "描述", "文档数", "分块数", "容量", "处理状态", "创建时间"
        ])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table)

        self.doc_label = QLabel("关联文档:")
        self.doc_label.setStyleSheet("font-weight: bold; margin-top: 16px; color: #111827;")
        layout.addWidget(self.doc_label)

        self.doc_table = QTableWidget()
        self.doc_table.setColumnCount(4)
        self.doc_table.setHorizontalHeaderLabels(["ID", "文件名", "状态", "分块数"])
        self.doc_table.horizontalHeader().setStretchLastSection(True)
        self.doc_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.doc_table.setMaximumHeight(200)
        layout.addWidget(self.doc_table)

        self.table.currentCellChanged.connect(self.on_kb_selected)

    def showEvent(self, event):
        super().showEvent(event)
        self.load_data()

    def load_data(self):
        try:
            current_id = None
            current_row = self.table.currentRow()
            if current_row >= 0 and self.table.item(current_row, 0):
                current_id = int(self.table.item(current_row, 0).text())
            kbs = self._get_service().list_knowledge_bases()
            self.table.setRowCount(len(kbs))
            for row, kb in enumerate(kbs):
                self.table.setItem(row, 0, QTableWidgetItem(str(kb["id"])))
                self.table.setItem(row, 1, QTableWidgetItem(kb["name"]))
                self.table.setItem(row, 2, QTableWidgetItem(kb.get("description", "")))
                self.table.setItem(row, 3, QTableWidgetItem(str(kb.get("document_count", 0))))
                self.table.setItem(row, 4, QTableWidgetItem(str(kb.get("chunk_count", 0))))
                self.table.setItem(row, 5, QTableWidgetItem(self._format_size(kb.get("total_size", 0))))
                status = (
                    f"完成 {kb.get('completed_count', 0)} / "
                    f"失败 {kb.get('failed_count', 0)}"
                )
                self.table.setItem(row, 6, QTableWidgetItem(status))
                self.table.setItem(row, 7, QTableWidgetItem(kb.get("created_at", "")))
            self.table.resizeColumnsToContents()
            if current_id is not None:
                for row, kb in enumerate(kbs):
                    if kb.get("id") == current_id:
                        self.table.selectRow(row)
                        break
            self._update_edit_state()
        except Exception as e:
            print(f"加载知识库失败: {e}")

    def on_kb_selected(self, row, col, prev_row, prev_col):
        self._update_edit_state()
        if row < 0:
            return
        kb_id = int(self.table.item(row, 0).text())
        try:
            docs = self._get_service().list_documents_by_knowledge_base(kb_id)
            self.doc_table.setRowCount(len(docs))
            for r, doc in enumerate(docs):
                self.doc_table.setItem(r, 0, QTableWidgetItem(str(doc["id"])))
                self.doc_table.setItem(r, 1, QTableWidgetItem(doc["original_name"]))
                self.doc_table.setItem(r, 2, QTableWidgetItem(doc["status"]))
                self.doc_table.setItem(r, 3, QTableWidgetItem(str(doc.get("total_chunks", 0))))
            self.doc_label.setText(f"关联文档 ({len(docs)} 个):")
        except Exception:
            pass

    def _update_edit_state(self):
        self.edit_btn.setEnabled(self.table.currentRow() >= 0)

    @staticmethod
    def _format_size(size):
        size = int(size or 0)
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        if size < 1024 * 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        return f"{size / (1024 * 1024 * 1024):.1f} GB"

    def add_knowledge_base(self):
        name, ok = QInputDialog.getText(self, "新建知识库", "知识库名称:")
        if ok and name:
            desc, ok2 = QInputDialog.getText(self, "新建知识库", "描述 (可选):")
            if not ok2:
                desc = ""
            try:
                self._get_service().create_knowledge_base(name, desc)
                self.load_data()
            except Exception as e:
                QMessageBox.warning(self, "错误", str(e))

    def edit_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        kb_id = int(self.table.item(row, 0).text())
        knowledge_base = {
            "id": kb_id,
            "name": self.table.item(row, 1).text(),
            "description": self.table.item(row, 2).text(),
        }
        dialog = KnowledgeBaseEditDialog(knowledge_base, self)
        if dialog.exec() != QDialog.Accepted:
            return
        values = dialog.values()
        if not values["name"]:
            QMessageBox.information(self, "提示", "知识库名称不能为空")
            return
        try:
            self._get_service().update_knowledge_base(kb_id, values["name"], values["description"])
            self.load_data()
        except Exception as e:
            QMessageBox.warning(self, "编辑失败", str(e))

    def delete_selected(self):
        row = self.table.currentRow()
        if row < 0:
            return
        kb_id = int(self.table.item(row, 0).text())
        name = self.table.item(row, 1).text()
        if kb_id == 1:
            QMessageBox.information(self, "提示", "默认知识库不能删除，请删除其中的文档或移动文档。")
            return
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除知识库 '{name}' 吗？\n该知识库下的文档将被取消关联。",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            try:
                self._get_service().delete_knowledge_base(kb_id)
                self.load_data()
            except Exception as e:
                QMessageBox.warning(self, "错误", str(e))

    def show_health_report(self):
        row = self.table.currentRow()
        kb_id = int(self.table.item(row, 0).text()) if row >= 0 else None
        try:
            report = self._get_service().get_maintenance_report(kb_id)
            self._populate_health_issue_choices(report)
            scope = "当前知识库" if kb_id else "全部知识库"
            message = (
                f"{scope}\n"
                f"文档：{report['document_count']}（完成 {report['completed_count']}，失败 {report['failed_count']}）\n"
                f"空分块文档：{report['empty_count']}\n"
                f"未关联文档：{report.get('unassociated_count', 0)}\n"
                f"缺失源文件：{len(report.get('missing_source_documents', []))}\n"
                f"重复文件组：{report['duplicate_group_count']}\n"
                f"回收站文档：{report.get('trash_count', 0)}\n"
                f"分块总数：{report['chunk_count']}"
            )
            self.health_label.setText(message.replace("\n", "　"))
            QMessageBox.information(self, "知识库健康检查", message)
        except Exception as e:
            QMessageBox.warning(self, "检查失败", str(e))

    def _populate_health_issue_choices(self, report):
        issue_names = {
            "failed_documents": "失败文档",
            "empty_documents": "空分块文档",
            "unassociated_documents": "未关联文档",
            "duplicate_groups": "重复文件组",
            "missing_source_documents": "缺失源文件",
            "trash_documents": "回收站文档",
        }
        self.health_issue_data = {}
        self.health_issue_combo.blockSignals(True)
        self.health_issue_combo.clear()
        for key, name in issue_names.items():
            documents = report.get(key, []) or []
            if key == "duplicate_groups":
                documents = [
                    document
                    for group in documents
                    for document in group.get("documents", [])
                ]
            self.health_issue_data[key] = documents
            self.health_issue_combo.addItem(f"{name} ({len(documents)})", key)
        self.health_issue_combo.blockSignals(False)

    def open_health_issue(self):
        issue_key = self.health_issue_combo.currentData()
        documents = self.health_issue_data.get(issue_key, [])
        if not documents:
            QMessageBox.information(self, "提示", "当前问题类型没有可定位的文档")
            return
        document_ids = [document["id"] for document in documents if document.get("id") is not None]
        host = self.window()
        if host is not self and callable(getattr(host, "navigate_to", None)):
            host.navigate_to(
                "documents",
                document_filter={
                    "document_ids": document_ids,
                    "view": "trash" if issue_key == "trash_documents" else "normal",
                },
            )
            return
        issue_names = {
            "failed_documents": "失败文档",
            "empty_documents": "空分块文档",
            "unassociated_documents": "未关联文档",
            "duplicate_groups": "重复文件",
            "missing_source_documents": "缺失源文件",
            "trash_documents": "回收站文档",
        }
        dialog = HealthIssueDialog(issue_names.get(issue_key, "问题文档"), documents, self)
        dialog.exec()
