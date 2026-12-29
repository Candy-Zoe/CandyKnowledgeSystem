"""Composition helpers for application services used by the desktop client."""

import config

from core.database import DatabaseManager
from core.document_parser import DocumentParser
from core.ingestion_service import IngestionService
from core.knowledge_base_service import KnowledgeBaseService
from core.knowledge_card_service import KnowledgeCardService
from core.text_processor import TextProcessor
from core.ingestion_job_service import IngestionJobService


def create_knowledge_base_service(db_path=None):
    database = DatabaseManager(str(db_path or config.DB_PATH))
    return KnowledgeBaseService(database, ingestion_service=create_ingestion_service(database=database))


def create_ingestion_service(settings=None, database=None):
    settings = settings or config.load_settings()
    database = database or DatabaseManager(str(config.DB_PATH))
    parser = DocumentParser(
        max_pages=settings.get("max_pdf_pages", config.DEFAULT_SETTINGS["max_pdf_pages"]),
        page_sleep_ms=settings.get("page_sleep_ms", config.DEFAULT_SETTINGS["page_sleep_ms"]),
        extract_pdf_tables=settings.get(
            "extract_pdf_tables", config.DEFAULT_SETTINGS["extract_pdf_tables"]
        ),
    )
    text_processor = TextProcessor(
        settings.get("chunk_size", config.CHUNK_SIZE),
        settings.get("chunk_overlap", config.CHUNK_OVERLAP),
        settings.get("chunk_strategy", config.CHUNK_STRATEGY),
    )
    max_size_mb = settings.get("max_file_size_mb", config.DEFAULT_SETTINGS["max_file_size_mb"])
    return IngestionService(
        parser=parser,
        text_processor=text_processor,
        database=database,
        max_file_size_bytes=max_size_mb * 1024 * 1024,
    )


def create_ingestion_job_service(settings=None, database=None):
    database = database or DatabaseManager(str(config.DB_PATH))
    return IngestionJobService(
        ingestion_service=create_ingestion_service(settings=settings, database=database),
        database=database,
    )


def create_knowledge_card_service(db_path=None, database=None):
    database = database or DatabaseManager(str(db_path or config.DB_PATH))
    return KnowledgeCardService(database)
