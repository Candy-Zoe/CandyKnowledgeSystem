from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QStackedWidget, QLabel, QStatusBar
)
from PySide6.QtCore import Qt
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Candy 知识库系统")
        self.setMinimumSize(1200, 750)
        self.resize(1400, 850)

        self.pages = {}
        self.nav_buttons = {}

        self.init_ui()
        self.navigate_to("upload")

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        sidebar = QWidget()
        sidebar.setFixedWidth(200)
        sidebar.setStyleSheet("background-color: #f3f4f6;")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 16, 12, 16)
        sidebar_layout.setSpacing(4)

        logo = QLabel("CANDY")
        logo.setStyleSheet("color: #1d4ed8; font-size: 18px; font-weight: bold; padding: 8px;")
        logo.setAlignment(Qt.AlignCenter)
        sidebar_layout.addWidget(logo)

        sep = QLabel()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: #d1d5db;")
        sidebar_layout.addWidget(sep)

        nav_items = [
            ("文件处理", "upload"),
            ("内容检索", "search"),
            ("文档管理", "documents"),
            ("知识卡片", "cards"),
            ("知识库", "knowledge_bases"),
        ]

        from gui.widgets.nav_button import NavButton
        for text, page_id in nav_items:
            btn = NavButton(text, page_id)
            btn.clicked_nav.connect(self.navigate_to)
            sidebar_layout.addWidget(btn)
            self.nav_buttons[page_id] = btn

        sidebar_layout.addStretch()

        main_layout.addWidget(sidebar)

        content = QWidget()
        content.setStyleSheet("background-color: #ffffff;")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)

        self.stack = QStackedWidget()
        content_layout.addWidget(self.stack)
        main_layout.addWidget(content, 1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("就绪")

    def navigate_to(self, page_id, document_filter=None):
        if page_id not in self.pages:
            self.pages[page_id] = self.create_page(page_id)
            self.stack.addWidget(self.pages[page_id])

        page = self.pages[page_id]
        self.stack.setCurrentWidget(page)
        if document_filter and hasattr(page, "apply_external_filter"):
            page.apply_external_filter(document_filter)

        for pid, btn in self.nav_buttons.items():
            btn.set_active(pid == page_id)

    def create_page(self, page_id):
        from gui.pages.upload_page import UploadPage
        from gui.pages.documents_page import DocumentsPage
        from gui.pages.search_page import SearchPage
        from gui.pages.knowledge_bases_page import KnowledgeBasesPage
        from gui.pages.cards_page import CardsPage

        page_map = {
            "upload": UploadPage,
            "search": SearchPage,
            "documents": DocumentsPage,
            "knowledge_bases": KnowledgeBasesPage,
            "cards": CardsPage,
        }
        return page_map[page_id]()

    def closeEvent(self, event):
        event.accept()
