from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QAbstractItemView,
)

from core.service_factory import create_knowledge_card_service


class CardDetailDialog(QDialog):
    def __init__(self, card=None, folders=None, parent=None):
        super().__init__(parent)
        card = card or {}
        self.setWindowTitle("编辑知识卡片" if card else "新建知识卡片")
        self.resize(620, 520)
        layout = QFormLayout(self)

        self.title_edit = QLineEdit(card.get("title", ""))
        self.highlight_edit = QPlainTextEdit(card.get("highlight", ""))
        self.conclusion_edit = QPlainTextEdit(card.get("conclusion", ""))
        self.notes_edit = QPlainTextEdit(card.get("notes", ""))
        self.highlight_edit.setMinimumHeight(90)
        self.conclusion_edit.setMinimumHeight(70)
        self.notes_edit.setMinimumHeight(70)
        self.folder_combo = QComboBox()
        self.folder_combo.addItem("未分类", None)
        for folder in folders or []:
            self.folder_combo.addItem(folder["name"], folder["id"])
        folder_id = card.get("folder_id")
        index = self.folder_combo.findData(folder_id)
        if index >= 0:
            self.folder_combo.setCurrentIndex(index)
        self.favorite_check = QCheckBox("加入收藏夹")
        self.favorite_check.setChecked(bool(card.get("is_favorite")))

        layout.addRow("标题", self.title_edit)
        layout.addRow("重点片段", self.highlight_edit)
        layout.addRow("结论", self.conclusion_edit)
        layout.addRow("个人备注", self.notes_edit)
        layout.addRow("专题目录", self.folder_combo)
        layout.addRow("收藏", self.favorite_check)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.save_btn = buttons.button(QDialogButtonBox.Save)
        layout.addRow(buttons)

    def values(self):
        return {
            "title": self.title_edit.text().strip(),
            "highlight": self.highlight_edit.toPlainText().strip(),
            "conclusion": self.conclusion_edit.toPlainText().strip(),
            "notes": self.notes_edit.toPlainText().strip(),
            "folder_id": self.folder_combo.currentData(),
            "is_favorite": self.favorite_check.isChecked(),
        }


class CardsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.service = None
        self.cards = []
        self.folders = []
        self.init_ui()

    def _get_service(self):
        if self.service is None:
            self.service = create_knowledge_card_service()
        return self.service

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        title = QLabel("知识卡片")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #111827;")
        layout.addWidget(title)

        filter_row = QHBoxLayout()
        self.keyword_input = QLineEdit()
        self.keyword_input.setPlaceholderText("搜索卡片标题、重点片段、结论或备注")
        self.keyword_input.returnPressed.connect(self.refresh_cards)
        self.folder_combo = QComboBox()
        self.folder_combo.setMinimumWidth(150)
        self.folder_combo.addItem("所有专题", None)
        self.favorite_only = QCheckBox("只看收藏")
        self.favorite_only.stateChanged.connect(self.refresh_cards)
        search_btn = QPushButton("搜索")
        search_btn.clicked.connect(self.refresh_cards)
        self.create_folder_btn = QPushButton("新建专题")
        self.create_folder_btn.clicked.connect(self.create_folder)
        filter_row.addWidget(self.keyword_input, 1)
        filter_row.addWidget(self.folder_combo)
        filter_row.addWidget(self.favorite_only)
        filter_row.addWidget(search_btn)
        filter_row.addWidget(self.create_folder_btn)
        layout.addLayout(filter_row)

        self.status_label = QLabel("可从内容检索页将命中片段保存为知识卡片。")
        self.status_label.setStyleSheet("color: #4b5563; font-size: 12px;")
        layout.addWidget(self.status_label)

        self.table = QTableWidget()
        self.table.setColumnCount(9)
        self.table.setHorizontalHeaderLabels([
            "ID", "标题", "重点片段", "结论", "专题目录", "来源", "关联", "收藏", "更新时间"
        ])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.doubleClicked.connect(self.edit_selected_card)
        layout.addWidget(self.table, 1)

        button_row = QHBoxLayout()
        self.new_card_btn = QPushButton("新建卡片")
        self.new_card_btn.clicked.connect(self.create_card)
        self.edit_btn = QPushButton("编辑卡片")
        self.edit_btn.clicked.connect(self.edit_selected_card)
        self.delete_btn = QPushButton("删除卡片")
        self.delete_btn.clicked.connect(self.delete_selected_card)
        self.relate_btn = QPushButton("建立关联")
        self.relate_btn.clicked.connect(self.relate_selected_cards)
        self.unrelate_btn = QPushButton("解除关联")
        self.unrelate_btn.clicked.connect(self.unrelate_selected_cards)
        self.export_card_btn = QPushButton("导出卡片")
        self.export_card_btn.clicked.connect(self.export_selected_card)
        self.export_folder_btn = QPushButton("导出专题")
        self.export_folder_btn.clicked.connect(self.export_selected_folder)
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.load_folders)
        for button in (
            self.new_card_btn, self.edit_btn, self.delete_btn, self.relate_btn,
            self.unrelate_btn, self.export_card_btn, self.export_folder_btn, refresh_btn,
        ):
            button_row.addWidget(button)
        button_row.addStretch()
        layout.addLayout(button_row)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self._update_buttons()

    def showEvent(self, event):
        super().showEvent(event)
        self.load_folders()

    def load_folders(self):
        current = self.folder_combo.currentData()
        try:
            self.folders = self._get_service().list_folders()
        except Exception as exc:
            self.folders = []
            self.status_label.setText(f"加载专题失败：{exc}")
        self.folder_combo.blockSignals(True)
        self.folder_combo.clear()
        self.folder_combo.addItem("所有专题", None)
        for folder in self.folders:
            self.folder_combo.addItem(folder["name"], folder["id"])
        index = self.folder_combo.findData(current)
        self.folder_combo.setCurrentIndex(index if index >= 0 else 0)
        self.folder_combo.blockSignals(False)
        self.refresh_cards()

    def refresh_cards(self):
        try:
            self.cards = self._get_service().list_cards(
                keyword=self.keyword_input.text().strip() or None,
                folder_id=self.folder_combo.currentData(),
                favorite_only=self.favorite_only.isChecked(),
            )
            self.populate_table()
            self.status_label.setText(f"已加载 {len(self.cards)} 张知识卡片")
        except Exception as exc:
            self.cards = []
            self.populate_table()
            self.status_label.setText(f"加载卡片失败：{exc}")

    def populate_table(self):
        self.table.setRowCount(0)
        for row, card in enumerate(self.cards):
            self.table.insertRow(row)
            values = [
                card.get("id", ""), card.get("title", ""), card.get("highlight", ""),
                card.get("conclusion", ""), card.get("folder_name") or "未分类",
                card.get("source_count", 0), card.get("relation_count", 0),
                "是" if card.get("is_favorite") else "否", card.get("updated_at", ""),
            ]
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(str(value)))
        self._update_buttons()

    def _selected_cards(self):
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        return [self.cards[row] for row in rows if 0 <= row < len(self.cards)]

    def _update_buttons(self):
        count = len(self._selected_cards()) if self.table.rowCount() else 0
        self.edit_btn.setEnabled(count == 1)
        self.delete_btn.setEnabled(count == 1)
        self.export_card_btn.setEnabled(count == 1)
        self.relate_btn.setEnabled(count == 2)
        self.unrelate_btn.setEnabled(count == 2)

    def _open_editor(self, card=None):
        dialog = CardDetailDialog(card, self.folders, self)
        if dialog.exec() != QDialog.Accepted:
            return None
        values = dialog.values()
        if not values["title"]:
            QMessageBox.information(self, "提示", "请输入卡片标题")
            return None
        return values

    def create_card(self):
        values = self._open_editor()
        if values is None:
            return
        try:
            self._get_service().create_card(**values)
            self.refresh_cards()
        except Exception as exc:
            QMessageBox.warning(self, "创建失败", str(exc))

    def edit_selected_card(self):
        selected = self._selected_cards()
        if len(selected) != 1:
            return
        try:
            card = self._get_service().get_card(selected[0]["id"])
            values = self._open_editor(card)
            if values is not None:
                self._get_service().update_card(card["id"], **values)
                self.refresh_cards()
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def delete_selected_card(self):
        selected = self._selected_cards()
        if len(selected) != 1:
            return
        if QMessageBox.question(self, "删除卡片", f"确定删除“{selected[0].get('title', '')}”吗？") != QMessageBox.Yes:
            return
        try:
            self._get_service().delete_card(selected[0]["id"])
            self.refresh_cards()
        except Exception as exc:
            QMessageBox.warning(self, "删除失败", str(exc))

    def create_folder(self):
        name, accepted = QInputDialog.getText(self, "新建专题", "专题名称：")
        if not accepted or not name.strip():
            return
        try:
            self._get_service().create_folder(name)
            self.load_folders()
        except Exception as exc:
            QMessageBox.warning(self, "创建失败", str(exc))

    def relate_selected_cards(self):
        selected = self._selected_cards()
        if len(selected) != 2:
            return
        try:
            self._get_service().add_relation(selected[0]["id"], selected[1]["id"])
            self.refresh_cards()
        except Exception as exc:
            QMessageBox.warning(self, "关联失败", str(exc))

    def unrelate_selected_cards(self):
        selected = self._selected_cards()
        if len(selected) != 2:
            return
        try:
            self._get_service().remove_relation(selected[0]["id"], selected[1]["id"])
            self.refresh_cards()
        except Exception as exc:
            QMessageBox.warning(self, "解除失败", str(exc))

    def export_selected_card(self):
        selected = self._selected_cards()
        if len(selected) != 1:
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出知识卡片", "knowledge-card.md", "Markdown (*.md)")
        if not path:
            return
        try:
            content = self._get_service().export_card_markdown(selected[0]["id"])
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            self.status_label.setText(f"已导出：{path}")
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))

    def export_selected_folder(self):
        folder_id = self.folder_combo.currentData()
        if folder_id is None:
            QMessageBox.information(self, "提示", "请先选择一个专题目录")
            return
        path, _ = QFileDialog.getSaveFileName(self, "导出专题", "knowledge-folder.md", "Markdown (*.md)")
        if not path:
            return
        try:
            content = self._get_service().export_folder_markdown(folder_id)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            self.status_label.setText(f"已导出：{path}")
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
