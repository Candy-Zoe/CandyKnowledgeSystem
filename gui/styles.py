"""统一的浅色界面主题。DARK_THEME 保留为兼容旧调用方的别名。"""

WHITE_THEME = """
QMainWindow {
    background-color: #ffffff;
}
QWidget {
    background-color: transparent;
    color: #111827;
}
QPushButton {
    background-color: #ffffff;
    color: #111827;
    border: 1px solid #d1d5db;
    padding: 8px 16px;
    border-radius: 6px;
    font-size: 13px;
}
QPushButton:hover {
    background-color: #f3f4f6;
    border-color: #9ca3af;
}
QPushButton:pressed {
    background-color: #e5e7eb;
}
QPushButton:disabled {
    background-color: #f9fafb;
    color: #9ca3af;
    border-color: #e5e7eb;
}
QTableWidget {
    background-color: #ffffff;
    color: #111827;
    gridline-color: #e5e7eb;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    font-size: 12px;
    selection-background-color: #dbeafe;
    selection-color: #111827;
}
QTableWidget::item {
    padding: 4px 8px;
}
QHeaderView::section {
    background-color: #f3f4f6;
    color: #111827;
    border: none;
    padding: 6px 8px;
    font-weight: bold;
}
QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: #ffffff;
    color: #111827;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 8px;
    font-size: 13px;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #2563eb;
}
QComboBox {
    background-color: #ffffff;
    color: #111827;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 13px;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    color: #111827;
    selection-background-color: #dbeafe;
    selection-color: #111827;
    border: 1px solid #d1d5db;
}
QProgressBar {
    border: 1px solid #d1d5db;
    border-radius: 6px;
    text-align: center;
    color: #111827;
    background-color: #f3f4f6;
    height: 20px;
}
QProgressBar::chunk {
    background-color: #2563eb;
    border-radius: 5px;
}
QScrollBar:vertical {
    background-color: #f9fafb;
    width: 10px;
    border: none;
}
QScrollBar::handle:vertical {
    background-color: #d1d5db;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background-color: #9ca3af;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
QTabWidget::pane {
    border: 1px solid #d1d5db;
    border-radius: 6px;
    background-color: #ffffff;
}
QTabBar::tab {
    background-color: #f3f4f6;
    color: #111827;
    padding: 8px 20px;
    border: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 2px;
}
QTabBar::tab:selected {
    background-color: #dbeafe;
}
QTabBar::tab:hover {
    background-color: #e5e7eb;
}
QSpinBox, QDoubleSpinBox {
    background-color: #ffffff;
    color: #111827;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 4px 8px;
}
QSlider::groove:horizontal {
    height: 6px;
    background-color: #e5e7eb;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background-color: #2563eb;
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
}
QSlider::handle:horizontal:hover {
    background-color: #1d4ed8;
}
QCheckBox {
    spacing: 8px;
    color: #111827;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border: 1px solid #d1d5db;
    border-radius: 4px;
    background-color: #ffffff;
}
QCheckBox::indicator:checked {
    background-color: #2563eb;
    border-color: #2563eb;
}
QMessageBox, QInputDialog {
    background-color: #ffffff;
}
QLabel {
    color: #111827;
}
QStatusBar {
    background-color: #f3f4f6;
    color: #4b5563;
    border-top: 1px solid #e5e7eb;
}
"""

NAV_BUTTON_STYLE = """
QPushButton {
    text-align: left;
    padding: 12px 16px;
    border-radius: 8px;
    font-size: 14px;
    color: #111827;
    background-color: #ffffff;
    border: 1px solid #e5e7eb;
    margin: 2px 0px;
}
QPushButton:hover {
    background-color: #f3f4f6;
    border-color: #d1d5db;
}
QPushButton:pressed {
    background-color: #e5e7eb;
}
QPushButton[active="true"] {
    background-color: #dbeafe;
    color: #111827;
    font-weight: bold;
    border-color: #2563eb;
}
"""

# Backward-compatible name used by older launchers.
DARK_THEME = WHITE_THEME
