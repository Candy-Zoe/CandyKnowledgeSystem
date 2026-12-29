from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QTableWidget, QTableWidgetItem, QLineEdit, QComboBox,
    QMessageBox, QDialog, QPlainTextEdit, QInputDialog, QCheckBox
)
from PySide6.QtCore import Qt, QThread
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
import config
from core.service_factory import create_knowledge_base_service
from gui.workers.reingest_worker import ReingestWorker


class DocumentDetailDialog(QDialog):
    """文档内容查看与元数据编辑对话框。"""

    def __init__(self, doc, content, service=None, parent=None, duplicate_docs=None):
        super().__init__(parent)
        self.doc = doc
        self.service = service
        self.setWindowTitle(f"文档内容 - {doc['original_name']}")
        self.setMinimumSize(800, 600)
        self.setStyleSheet("""
            QDialog { background-color: #ffffff; color: #111827; }
            QPlainTextEdit { background-color: #ffffff; color: #111827; border: 1px solid #d1d5db; }
            QLabel { color: #111827; }
        """)
        layout = QVBoxLayout(self)

        info = QLabel(f"文件: {doc['original_name']} | 类型: {doc['file_type']} | 状态: {doc['status']}")
        info.setStyleSheet("color: #4b5563; font-size: 13px;")
        layout.addWidget(info)
        self.duplicate_label = QLabel()
        duplicate_docs = duplicate_docs or []
        if duplicate_docs:
            names = "、".join(item.get("original_name", "未命名") for item in duplicate_docs[:3])
            more = "" if len(duplicate_docs) <= 3 else f" 等 {len(duplicate_docs)} 个文档"
            self.duplicate_label.setText(f"重复提示：发现相同路径和大小的文档：{names}{more}")
            self.duplicate_label.setStyleSheet("color: #b45309; font-size: 12px;")
        else:
            self.duplicate_label.setText("")
        layout.addWidget(self.duplicate_label)

        layout.addWidget(QLabel("知识库关联:"))
        association_panel = QWidget()
        association_layout = QVBoxLayout(association_panel)
        association_layout.setContentsMargins(8, 0, 8, 0)
        self.knowledge_base_checks = {}
        self._knowledge_base_names = {}
        self.original_kb_ids = set()
        self.association_status_label = QLabel()
        self.association_status_label.setStyleSheet("color: #6b7280; font-size: 12px;")
        association_layout.addWidget(self.association_status_label)
        self.association_save_btn = QPushButton("保存知识库关联")
        self.association_save_btn.clicked.connect(self.save_knowledge_base_links)
        association_layout.addWidget(self.association_save_btn)
        layout.addWidget(association_panel)
        self._load_knowledge_base_links(association_layout)

        metadata_row = QHBoxLayout()
        metadata_row.addWidget(QLabel("标签:"))
        self.tag_input = QLineEdit()
        self.tag_input.setPlaceholderText("多个标签用逗号分隔")
        self.tag_input.setText(doc.get("tags", ""))
        metadata_row.addWidget(self.tag_input, 1)
        self.favorite_check = QCheckBox("收藏")
        self.favorite_check.setChecked(bool(doc.get("is_favorite", False)))
        metadata_row.addWidget(self.favorite_check)
        layout.addLayout(metadata_row)

        layout.addWidget(QLabel("备注:"))
        self.note_edit = QPlainTextEdit()
        self.note_edit.setPlaceholderText("记录这份文档的用途、结论或后续动作")
        self.note_edit.setPlainText(doc.get("note", ""))
        self.note_edit.setMaximumHeight(100)
        layout.addWidget(self.note_edit)

        text_edit = QPlainTextEdit()
        text_edit.setPlainText(content)
        text_edit.setReadOnly(True)
        layout.addWidget(text_edit)

        self.save_btn = QPushButton("保存元数据")
        self.save_btn.clicked.connect(self.save_metadata)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        layout.addWidget(self.save_btn)
        layout.addWidget(close_btn)

    def _load_knowledge_base_links(self, association_layout):
        if not self.service:
            self.association_status_label.setText("当前未连接知识库服务")
            self.association_save_btn.setEnabled(False)
            return
        try:
            knowledge_bases = self.service.list_knowledge_bases()
            self.original_kb_ids = {
                int(kb_id)
                for kb_id in self.service.list_document_knowledge_base_ids(self.doc.get("id"))
            }
            for kb in knowledge_bases:
                kb_id = int(kb["id"])
                name = str(kb.get("name") or f"知识库 {kb_id}")
                check = QCheckBox(name)
                check.setChecked(kb_id in self.original_kb_ids)
                self.knowledge_base_checks[kb_id] = check
                self._knowledge_base_names[kb_id] = name
                association_layout.insertWidget(association_layout.count() - 2, check)
            if knowledge_bases:
                self.association_status_label.setText(
                    f"已关联 {len(self.original_kb_ids)} 个知识库"
                )
            else:
                self.association_status_label.setText("暂无知识库")
        except Exception as exc:
            self.association_status_label.setText(f"关联加载失败：{exc}")
            self.association_save_btn.setEnabled(False)

    def save_knowledge_base_links(self):
        if not self.service:
            return
        current_ids = {
            kb_id for kb_id, check in self.knowledge_base_checks.items()
            if check.isChecked()
        }
        added_ids = sorted(current_ids - self.original_kb_ids)
        removed_ids = sorted(self.original_kb_ids - current_ids)
        try:
            for kb_id in added_ids:
                self.service.add_document_to_knowledge_base(self.doc["id"], kb_id)
            for kb_id in removed_ids:
                self.service.remove_document_from_knowledge_base(self.doc["id"], kb_id)
            self.original_kb_ids = current_ids
            self.doc["kb_names"] = ", ".join(
                self._knowledge_base_names[kb_id]
                for kb_id in sorted(current_ids)
                if kb_id in self._knowledge_base_names
            )
            self.association_status_label.setText(f"已关联 {len(current_ids)} 个知识库")
            QMessageBox.information(self, "完成", "知识库关联已保存")
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def save_metadata(self):
        if self.service:
            tags = [tag.strip() for tag in self.tag_input.text().replace("，", ",").split(",")]
            self.service.set_document_tags(self.doc["id"], tags)
            self.service.set_document_favorite(self.doc["id"], self.favorite_check.isChecked())
            self.service.set_document_note(self.doc["id"], self.note_edit.toPlainText())
        self.doc["tags"] = ", ".join(sorted({tag.strip() for tag in self.tag_input.text().replace("，", ",").split(",") if tag.strip()}))
        self.doc["is_favorite"] = self.favorite_check.isChecked()
        self.doc["note"] = self.note_edit.toPlainText().strip()
        self.accept()


class DocumentsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.service = None
        self.reparse_thread = None
        self.reparse_worker = None
        self._pending_external_filter = None
        self.init_ui()

    def _get_service(self):
        if self.service is None:
            self.service = create_knowledge_base_service()
        return self.service

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        title = QLabel("文档管理")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #111827;")
        layout.addWidget(title)

        filter_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索文档...")
        self.search_input.textChanged.connect(self.filter_documents)
        self.view_filter = QComboBox()
        self.view_filter.addItem("正常文档", "normal")
        self.view_filter.addItem("回收站", "trash")
        self.view_filter.currentIndexChanged.connect(self.load_documents)
        self.kb_filter = QComboBox()
        self.kb_filter.setMinimumWidth(150)
        self.kb_filter.currentIndexChanged.connect(self.load_documents)
        self.tag_filter = QLineEdit()
        self.tag_filter.setPlaceholderText("按标签筛选")
        self.tag_filter.setMinimumWidth(120)
        self.tag_filter.textChanged.connect(self.filter_documents)
        self.file_type_filter = QComboBox()
        self.file_type_filter.setMinimumWidth(100)
        self.file_type_filter.addItem("所有类型", None)
        self.file_type_filter.currentIndexChanged.connect(self.load_documents)
        self.status_filter = QComboBox()
        self.status_filter.setMinimumWidth(120)
        self.status_filter.addItem("全部状态", None)
        self.status_filter.addItem("处理中", "processing")
        self.status_filter.addItem("已完成", "completed")
        self.status_filter.addItem("失败", "failed")
        self.status_filter.addItem("已取消", "cancelled")
        self.status_filter.addItem("空分块", "empty")
        self.status_filter.currentIndexChanged.connect(self.load_documents)
        self.favorite_only = QCheckBox("只看收藏")
        self.favorite_only.stateChanged.connect(self.filter_documents)
        refresh_btn = QPushButton("🔄 刷新")
        refresh_btn.clicked.connect(self.load_documents)
        filter_row.addWidget(self.search_input)
        filter_row.addWidget(self.view_filter)
        filter_row.addWidget(self.kb_filter)
        filter_row.addWidget(self.tag_filter)
        filter_row.addWidget(self.file_type_filter)
        filter_row.addWidget(self.status_filter)
        filter_row.addWidget(self.favorite_only)
        filter_row.addWidget(refresh_btn)
        layout.addLayout(filter_row)

        self.table = QTableWidget()
        self.table.setColumnCount(10)
        self.table.setHorizontalHeaderLabels(["ID", "文件名", "知识库", "类型", "大小", "分块数", "状态", "标签", "收藏", "创建时间"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.doubleClicked.connect(self.view_document)
        self.table.itemSelectionChanged.connect(self._update_selected_count)
        layout.addWidget(self.table)

        batch_row = QHBoxLayout()
        self.selected_count_label = QLabel("已选 0 项")
        self.selected_count_label.setStyleSheet("color: #4b5563; font-size: 12px;")
        self.batch_action_combo = QComboBox()
        self.batch_action_btn = QPushButton("执行批量操作")
        self.batch_action_btn.clicked.connect(self.execute_batch_action)
        batch_row.addWidget(self.selected_count_label)
        batch_row.addWidget(self.batch_action_combo, 1)
        batch_row.addWidget(self.batch_action_btn)
        layout.addLayout(batch_row)

        btn_row = QHBoxLayout()
        view_btn = QPushButton("👁 查看内容")
        view_btn.clicked.connect(self.view_document)
        self.copy_btn = QPushButton("复制到知识库")
        self.copy_btn.clicked.connect(self.copy_to_knowledge_base)
        self.move_btn = QPushButton("移动到知识库")
        self.move_btn.clicked.connect(self.move_to_knowledge_base)
        self.remove_btn = QPushButton("从知识库移除")
        self.remove_btn.clicked.connect(self.remove_from_knowledge_base)
        self.hard_delete_btn = QPushButton("移入回收站")
        self.hard_delete_btn.clicked.connect(self.soft_delete_selected)
        self.restore_btn = QPushButton("恢复文档")
        self.restore_btn.clicked.connect(self.restore_selected)
        self.purge_btn = QPushButton("永久删除")
        self.purge_btn.clicked.connect(self.purge_selected)
        self.reparse_btn = QPushButton("重新解析")
        self.reparse_btn.clicked.connect(self.reparse_selected)
        btn_row.addWidget(view_btn)
        btn_row.addWidget(self.copy_btn)
        btn_row.addWidget(self.move_btn)
        btn_row.addWidget(self.remove_btn)
        btn_row.addWidget(self.reparse_btn)
        btn_row.addWidget(self.hard_delete_btn)
        btn_row.addWidget(self.restore_btn)
        btn_row.addWidget(self.purge_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        self._update_trash_actions()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_knowledge_bases()
        self.load_documents()

    def load_knowledge_bases(self):
        self.kb_filter.clear()
        self.kb_filter.addItem("所有知识库", None)
        try:
            for kb in self._get_service().list_knowledge_bases():
                self.kb_filter.addItem(kb["name"], kb["id"])
            self.load_file_types()
        except Exception:
            pass

    def load_file_types(self):
        current = self.file_type_filter.currentData()
        self.file_type_filter.blockSignals(True)
        self.file_type_filter.clear()
        self.file_type_filter.addItem("所有类型", None)
        try:
            for file_type in self._get_service().list_file_types(self.kb_filter.currentData()):
                self.file_type_filter.addItem(str(file_type).upper(), file_type)
        except Exception:
            pass
        if current:
            index = self.file_type_filter.findData(current)
            if index >= 0:
                self.file_type_filter.setCurrentIndex(index)
        self.file_type_filter.blockSignals(False)

    def _current_document_filters(self):
        filters = {}
        keyword = self.search_input.text().strip()
        tag = self.tag_filter.text().strip()
        status = self.status_filter.currentData()
        file_type = self.file_type_filter.currentData()
        if keyword:
            filters["keyword"] = keyword
        if tag:
            filters["tag"] = tag
        if status:
            filters["status"] = status
        if file_type:
            filters["file_type"] = file_type
        if self.favorite_only.isChecked():
            filters["favorite_only"] = True
        return filters

    def load_documents(self):
        try:
            external_filter = self._pending_external_filter or {}
            kb_id = external_filter.get("kb_id", self.kb_filter.currentData())
            filters = self._current_document_filters()
            if external_filter.get("view") in {"normal", "trash"}:
                view = external_filter["view"]
            else:
                view = self.view_filter.currentData()
            if view == "trash":
                if kb_id:
                    docs = self._get_service().list_deleted_documents(kb_id=kb_id, **filters)
                else:
                    docs = self._get_service().list_deleted_documents(**filters)
            elif kb_id:
                docs = self._get_service().list_documents_by_knowledge_base(kb_id, **filters)
            else:
                docs = self._get_service().list_documents(**filters)
            external_ids = external_filter.get("document_ids")
            if external_ids:
                external_id_set = {int(doc_id) for doc_id in external_ids}
                docs = [doc for doc in docs if int(doc.get("id")) in external_id_set]
            self._pending_external_filter = None
            self.populate_table(docs)
            self._update_trash_actions()
        except Exception as e:
            print(f"加载文档失败: {e}")

    def apply_external_filter(self, document_filter: dict):
        self._pending_external_filter = dict(document_filter or {})
        view = self._pending_external_filter.get("view")
        if view in {"normal", "trash"}:
            index = self.view_filter.findData(view)
            if index >= 0:
                self.view_filter.setCurrentIndex(index)
                # Changing the view can synchronously trigger load_documents;
                # restore the pending filter so the explicit refresh below
                # cannot widen the result set.
                self._pending_external_filter = dict(document_filter or {})
        self.load_documents()

    def _update_trash_actions(self):
        in_trash = self.view_filter.currentData() == "trash"
        self.copy_btn.setVisible(not in_trash)
        self.move_btn.setVisible(not in_trash)
        self.remove_btn.setVisible(not in_trash)
        self.reparse_btn.setVisible(not in_trash)
        self.hard_delete_btn.setVisible(not in_trash)
        self.hard_delete_btn.setText("移入回收站" if not in_trash else "永久删除")
        self.restore_btn.setVisible(in_trash)
        self.purge_btn.setVisible(in_trash)
        if hasattr(self, "batch_action_combo"):
            self.batch_action_combo.blockSignals(True)
            self.batch_action_combo.clear()
            if in_trash:
                self.batch_action_combo.addItem("批量恢复", "restore")
                self.batch_action_combo.addItem("批量永久删除", "purge")
            else:
                self.batch_action_combo.addItem("批量收藏", "favorite")
                self.batch_action_combo.addItem("批量取消收藏", "unfavorite")
                self.batch_action_combo.addItem("批量设置标签", "tags")
                self.batch_action_combo.addItem("批量复制到知识库", "add_kb")
                self.batch_action_combo.addItem("批量移动到知识库", "move_kb")
                self.batch_action_combo.addItem("批量从知识库移除", "remove_kb")
                self.batch_action_combo.addItem("批量移入回收站", "trash")
            self.batch_action_combo.blockSignals(False)

    def _update_selected_count(self):
        if hasattr(self, "selected_count_label"):
            self.selected_count_label.setText(f"已选 {len(self._selected_doc_ids())} 项")

    @staticmethod
    def _batch_result_message(result):
        return (
            f"请求 {result.get('requested', 0)} 项，成功 {result.get('succeeded', 0)} 项，"
            f"跳过 {result.get('skipped', 0)} 项，失败 {result.get('failed', 0)} 项"
        )

    def _run_batch_service_action(self, title, method_name, *args):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            QMessageBox.information(self, "提示", "请先选择一个或多个文档")
            return False
        try:
            result = getattr(self._get_service(), method_name)(doc_ids, *args)
            self.load_documents()
            if result.get("failed", 0):
                detail = "; ".join(result.get("errors") or [])
                QMessageBox.warning(self, f"{title}失败", f"{self._batch_result_message(result)}\n{detail}")
            else:
                QMessageBox.information(self, title, self._batch_result_message(result))
            return result.get("failed", 0) == 0
        except Exception as exc:
            QMessageBox.warning(self, f"{title}失败", str(exc))
            return False

    def execute_batch_action(self):
        action = self.batch_action_combo.currentData()
        actions = {
            "favorite": lambda: self.batch_set_favorite(True),
            "unfavorite": lambda: self.batch_set_favorite(False),
            "tags": self.batch_set_tags,
            "add_kb": self.batch_add_to_knowledge_base,
            "move_kb": self.batch_move_to_knowledge_base,
            "remove_kb": self.batch_remove_from_knowledge_base,
            "trash": self.batch_soft_delete_selected,
            "restore": self.batch_restore_selected,
            "purge": self.batch_purge_selected,
        }
        action_handler = actions.get(action)
        if action_handler:
            action_handler()

    def _apply_filters(self, docs):
        keyword = self.search_input.text().lower().strip()
        tag_keyword = self.tag_filter.text().lower().strip()
        if keyword:
            docs = [doc for doc in docs if keyword in doc.get("original_name", "").lower()]
        if tag_keyword:
            docs = [
                doc for doc in docs
                if tag_keyword in {
                    tag.strip().lower()
                    for tag in str(doc.get("tags", "")).split(",")
                    if tag.strip()
                }
            ]
        if self.favorite_only.isChecked():
            docs = [doc for doc in docs if doc.get("is_favorite")]
        status = self.status_filter.currentData()
        if status == "empty":
            docs = [
                doc for doc in docs
                if doc.get("status") == "completed" and int(doc.get("total_chunks") or 0) == 0
            ]
        elif status:
            docs = [doc for doc in docs if doc.get("status") == status]
        return docs

    def populate_table(self, docs):
        self.table.setRowCount(len(docs))
        for row, doc in enumerate(docs):
            self.table.setItem(row, 0, QTableWidgetItem(str(doc["id"])))
            self.table.setItem(row, 1, QTableWidgetItem(doc["original_name"]))
            self.table.setItem(row, 2, QTableWidgetItem(doc.get("kb_names") or "未关联"))
            self.table.setItem(row, 3, QTableWidgetItem(doc["file_type"]))
            size_mb = doc["file_size"] / (1024 * 1024)
            self.table.setItem(row, 4, QTableWidgetItem(f"{size_mb:.2f} MB"))
            self.table.setItem(row, 5, QTableWidgetItem(str(doc.get("total_chunks", 0))))
            status_item = QTableWidgetItem(doc["status"])
            if doc["status"] == "completed":
                status_item.setForeground(Qt.green)
            elif doc["status"] == "failed":
                status_item.setForeground(Qt.red)
            elif doc["status"] == "edit_failed":
                status_item.setForeground(Qt.red)
            self.table.setItem(row, 6, status_item)
            self.table.setItem(row, 7, QTableWidgetItem(doc.get("tags", "")))
            self.table.setItem(row, 8, QTableWidgetItem("是" if doc.get("is_favorite") else ""))
            self.table.setItem(row, 9, QTableWidgetItem(doc.get("created_at", "")))
        self.table.resizeColumnsToContents()

    def filter_documents(self):
        self.load_documents()

    def _get_selected_doc_id(self) -> int:
        row = self.table.currentRow()
        if row < 0:
            return -1
        return int(self.table.item(row, 0).text())

    def view_document(self):
        doc_id = self._get_selected_doc_id()
        if doc_id < 0:
            QMessageBox.information(self, "提示", "请先选择一个文档")
            return
        try:
            doc = self._get_service().get_document(doc_id)
            content = self._get_service().get_document_content(doc_id)
            duplicate_docs = self._get_service().find_duplicate_documents(doc_id)
            dialog = DocumentDetailDialog(
                doc,
                content,
                service=self._get_service(),
                parent=self,
                duplicate_docs=duplicate_docs,
            )
            if dialog.exec():
                self.load_documents()
        except Exception as e:
            QMessageBox.warning(self, "错误", str(e))

    @staticmethod
    def _is_reparseable(doc):
        return bool(doc) and (
            doc.get("status") in {"failed", "cancelled"}
            or (doc.get("status") == "completed" and int(doc.get("total_chunks") or 0) == 0)
        )

    def reparse_selected(self):
        doc_id = self._get_selected_doc_id()
        if doc_id < 0:
            QMessageBox.information(self, "提示", "请先选择一个文档")
            return
        try:
            doc = self._get_service().get_document(doc_id)
            if not self._is_reparseable(doc):
                QMessageBox.information(self, "提示", "只有失败、取消或空分块文档可以重新解析")
                return
            self.reparse_btn.setEnabled(False)
            self.reparse_worker = ReingestWorker(doc_id, service=self._get_service())
            self.reparse_thread = QThread(self)
            self.reparse_worker.moveToThread(self.reparse_thread)
            self.reparse_thread.started.connect(self.reparse_worker.run)
            self.reparse_worker.progress.connect(self.on_reparse_progress)
            self.reparse_worker.finished.connect(self.on_reparse_finished)
            self.reparse_worker.error.connect(self.on_reparse_error)
            self.reparse_worker.finished.connect(self.reparse_thread.quit)
            self.reparse_worker.error.connect(self.reparse_thread.quit)
            self.reparse_thread.finished.connect(self.on_reparse_thread_finished)
            self.reparse_thread.start()
        except Exception as exc:
            self.reparse_btn.setEnabled(True)
            QMessageBox.warning(self, "重解析失败", str(exc))

    def on_reparse_progress(self, percent, message):
        self.reparse_btn.setToolTip(f"{message} ({percent}%)")

    def on_reparse_finished(self, result):
        self.load_documents()
        if result.get("status") == "completed":
            QMessageBox.information(self, "重解析完成", result.get("message", "文档已重新解析"))
        else:
            QMessageBox.warning(self, "重解析失败", result.get("message", "文档重新解析失败"))

    def on_reparse_error(self, message):
        QMessageBox.warning(self, "重解析失败", message)

    def on_reparse_thread_finished(self):
        self.reparse_btn.setEnabled(True)
        if self.reparse_worker:
            self.reparse_worker.deleteLater()
        if self.reparse_thread:
            self.reparse_thread.deleteLater()
        self.reparse_worker = None
        self.reparse_thread = None

    def _selected_doc_ids(self) -> list:
        rows = sorted(set(idx.row() for idx in self.table.selectedIndexes()))
        doc_ids = []
        for row in rows:
            item = self.table.item(row, 0)
            if item:
                doc_ids.append(int(item.text()))
        return doc_ids

    def batch_set_favorite(self, favorite):
        return self._run_batch_service_action(
            "批量收藏" if favorite else "批量取消收藏",
            "batch_set_document_favorite",
            bool(favorite),
        )

    def batch_set_tags(self, tags=None):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            QMessageBox.information(self, "提示", "请先选择一个或多个文档")
            return False
        if tags is None:
            tags_text, ok = QInputDialog.getText(self, "批量设置标签", "标签（逗号分隔）:")
            if not ok:
                return False
            tags = [tag.strip() for tag in tags_text.replace("，", ",").split(",")]
        try:
            result = self._get_service().batch_set_document_tags(doc_ids, tags)
            self.load_documents()
            QMessageBox.information(self, "批量设置标签", self._batch_result_message(result))
            return result.get("failed", 0) == 0
        except Exception as exc:
            QMessageBox.warning(self, "批量设置标签失败", str(exc))
            return False

    def batch_add_to_knowledge_base(self):
        kb_id = self._choose_knowledge_base("批量复制到知识库")
        if kb_id is None:
            return False
        return self._run_batch_service_action(
            "批量复制到知识库", "batch_add_documents_to_knowledge_base", kb_id
        )

    def batch_move_to_knowledge_base(self):
        kb_id = self._choose_knowledge_base("批量移动到知识库")
        if kb_id is None:
            return False
        return self._run_batch_service_action(
            "批量移动到知识库", "batch_move_documents_to_knowledge_base", kb_id
        )

    def batch_remove_from_knowledge_base(self):
        kb_id = self.kb_filter.currentData()
        if kb_id is None:
            kb_id = self._choose_knowledge_base("批量从知识库移除")
        if kb_id is None:
            return False
        return self._run_batch_service_action(
            "批量从知识库移除", "batch_remove_documents_from_knowledge_base", kb_id
        )

    def batch_soft_delete_selected(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            QMessageBox.information(self, "提示", "请先选择一个或多个文档")
            return False
        reply = QMessageBox.question(
            self,
            "确认批量移入回收站",
            f"确定要将选中的 {len(doc_ids)} 个文档移入回收站吗？\n文档内容和知识库关联会保留。",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return False
        return self._run_batch_service_action("批量移入回收站", "batch_soft_delete_documents")

    def batch_restore_selected(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            QMessageBox.information(self, "提示", "请先选择一个或多个文档")
            return False
        reply = QMessageBox.question(
            self,
            "确认批量恢复",
            f"确定要恢复选中的 {len(doc_ids)} 个文档吗？",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return False
        return self._run_batch_service_action("批量恢复", "batch_restore_documents")

    def batch_purge_selected(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            QMessageBox.information(self, "提示", "请先选择一个或多个文档")
            return False
        reply = QMessageBox.question(
            self,
            "确认批量永久删除",
            f"确定要永久删除选中的 {len(doc_ids)} 个文档吗？\n此操作不可恢复。",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return False
        return self._run_batch_service_action("批量永久删除", "batch_purge_documents")

    def _choose_knowledge_base(self, title: str):
        kbs = self._get_service().list_knowledge_bases()
        if not kbs:
            QMessageBox.information(self, "提示", "请先创建知识库")
            return None
        labels = [f"{kb['id']} - {kb['name']}" for kb in kbs]
        label, ok = QInputDialog.getItem(self, title, "目标知识库:", labels, 0, False)
        if not ok or not label:
            return None
        return int(label.split(" - ", 1)[0])

    def copy_to_knowledge_base(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            QMessageBox.information(self, "提示", "请先选择一个或多个文档")
            return
        kb_id = self._choose_knowledge_base("复制到知识库")
        if not kb_id:
            return
        try:
            for doc_id in doc_ids:
                self._get_service().add_document_to_knowledge_base(doc_id, kb_id)
            self.load_documents()
            QMessageBox.information(self, "完成", f"已复制关联 {len(doc_ids)} 个文档到目标知识库")
        except Exception as e:
            QMessageBox.warning(self, "错误", str(e))

    def move_to_knowledge_base(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            QMessageBox.information(self, "提示", "请先选择一个或多个文档")
            return
        kb_id = self._choose_knowledge_base("移动到知识库")
        if not kb_id:
            return
        try:
            for doc_id in doc_ids:
                self._get_service().move_document_to_knowledge_base(doc_id, kb_id)
            self.load_documents()
            QMessageBox.information(self, "完成", f"已移动 {len(doc_ids)} 个文档到目标知识库")
        except Exception as e:
            QMessageBox.warning(self, "错误", str(e))

    def remove_from_knowledge_base(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            QMessageBox.information(self, "提示", "请先选择一个或多个文档")
            return

        kb_id = self.kb_filter.currentData()
        if kb_id is None:
            kb_id = self._choose_knowledge_base("从知识库移除")
        if kb_id is None:
            return

        try:
            removed_count = 0
            for doc_id in doc_ids:
                if self._get_service().remove_document_from_knowledge_base(doc_id, kb_id):
                    removed_count += 1
            self.load_documents()
            QMessageBox.information(
                self,
                "完成",
                f"已从目标知识库移除 {removed_count} 个文档关联",
            )
        except Exception as e:
            QMessageBox.warning(self, "错误", str(e))

    def soft_delete_selected(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            return
        reply = QMessageBox.question(
            self,
            "确认移入回收站",
            (
                f"确定要将选中的 {len(doc_ids)} 个文档移入回收站吗？\n\n"
                "文档内容和知识库关联会保留，之后可以恢复。"
            ),
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            try:
                for doc_id in doc_ids:
                    self._get_service().soft_delete_document(doc_id)
                self.load_documents()
            except Exception as e:
                QMessageBox.warning(self, "错误", str(e))

    def restore_selected(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            return
        reply = QMessageBox.question(
            self,
            "确认恢复",
            f"确定要恢复选中的 {len(doc_ids)} 个文档吗？",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            try:
                for doc_id in doc_ids:
                    self._get_service().restore_document(doc_id)
                self.load_documents()
            except Exception as e:
                QMessageBox.warning(self, "错误", str(e))

    def purge_selected(self):
        doc_ids = self._selected_doc_ids()
        if not doc_ids:
            return
        reply = QMessageBox.question(
            self,
            "确认永久删除",
            (
                f"确定要永久删除选中的 {len(doc_ids)} 个文档吗？\n\n"
                "此操作不可恢复，将删除原文、分块和所有知识库关联。"
            ),
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            try:
                for doc_id in doc_ids:
                    self._get_service().delete_document(doc_id)
                self.load_documents()
            except Exception as e:
                QMessageBox.warning(self, "错误", str(e))

    def hard_delete_selected(self):
        """Keep the explicit hard-delete callable for integrations."""
        self.purge_selected()

    def delete_selected(self):
        """Keep the old callable name while routing normal deletion to the trash."""
        self.soft_delete_selected()
