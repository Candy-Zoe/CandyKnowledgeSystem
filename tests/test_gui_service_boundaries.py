import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GUI_FILES = [
    PROJECT_ROOT / "gui" / "pages" / "search_page.py",
    PROJECT_ROOT / "gui" / "pages" / "knowledge_bases_page.py",
    PROJECT_ROOT / "gui" / "pages" / "documents_page.py",
    PROJECT_ROOT / "gui" / "pages" / "upload_page.py",
    PROJECT_ROOT / "gui" / "workers" / "upload_worker.py",
]


class GuiServiceBoundaryTests(unittest.TestCase):
    def test_gui_files_do_not_import_database_manager_directly(self):
        for path in GUI_FILES:
            source = path.read_text(encoding="utf-8")
            self.assertNotIn(
                "from core.database import DatabaseManager",
                source,
                f"{path} should depend on an application service instead of SQLite",
            )

    def test_gui_pages_create_database_services_lazily(self):
        page_files = {
            GUI_FILES[0]: "SearchPage",
            GUI_FILES[1]: "KnowledgeBasesPage",
            GUI_FILES[2]: "DocumentsPage",
            GUI_FILES[3]: "UploadPage",
        }
        for path, class_name in page_files.items():
            source = path.read_text(encoding="utf-8")
            class_start = source.index(f"class {class_name}")
            init_start = source.index("    def __init__", class_start)
            init_end = source.index("    def ", init_start + len("    def "))
            init_block = source[init_start:init_end]
            self.assertNotIn(
                "self.service = create_knowledge_base_service()",
                init_block,
                f"{path} should not initialize SQLite during widget construction",
            )


if __name__ == "__main__":
    unittest.main()
