"""Application-level use cases for knowledge-base and document management."""


class KnowledgeBaseService:
    """Expose knowledge-base operations without leaking persistence details."""

    def __init__(self, database, ingestion_service=None):
        self.database = database
        self.ingestion_service = ingestion_service

    def create_knowledge_base(self, name, description=""):
        return self.database.create_knowledge_base(name, description)

    def update_knowledge_base(self, kb_id, name, description=""):
        return self.database.update_knowledge_base(kb_id, name, description)

    def list_knowledge_bases(self):
        return self.database.list_knowledge_bases()

    def get_knowledge_base_stats(self, kb_id):
        return self.database.get_knowledge_base_stats(kb_id)

    def get_maintenance_report(self, kb_id=None):
        return self.database.get_maintenance_report(kb_id=kb_id)

    def delete_knowledge_base(self, kb_id):
        return self.database.delete_knowledge_base(kb_id)

    def list_documents(
        self,
        status=None,
        kb_id=None,
        keyword=None,
        tag=None,
        file_type=None,
        favorite_only=False,
        limit=None,
        offset=0,
        include_deleted=False,
    ):
        return self.database.list_documents(
            status=status,
            kb_id=kb_id,
            keyword=keyword,
            tag=tag,
            file_type=file_type,
            favorite_only=favorite_only,
            limit=limit,
            offset=offset,
            include_deleted=include_deleted,
        )

    def list_documents_by_knowledge_base(self, kb_id, **filters):
        return self.database.list_documents_by_knowledge_base(kb_id, **filters)

    def list_file_types(self, kb_id=None):
        return self.database.list_file_types(kb_id=kb_id)

    def get_document(self, doc_id):
        return self.database.get_document(doc_id)

    def get_document_content(self, doc_id):
        return self.database.get_document_content(doc_id)

    def find_duplicate_documents(self, doc_id):
        return self.database.find_duplicate_documents(doc_id)

    def set_document_tags(self, doc_id, tags):
        return self.database.set_document_tags(doc_id, tags)

    def get_document_annotations(self, doc_id):
        return self.database.get_document_annotations(doc_id)

    def set_document_favorite(self, doc_id, favorite):
        return self.database.set_document_favorite(doc_id, favorite)

    def set_document_note(self, doc_id, note):
        return self.database.set_document_note(doc_id, note)

    def create_knowledge_card(self, title, **fields):
        return self.database.create_knowledge_card(title, **fields)

    def get_knowledge_card(self, card_id):
        return self.database.get_knowledge_card(card_id)

    def create_card_from_search_result(self, result, **fields):
        from core.knowledge_card_service import KnowledgeCardService

        return KnowledgeCardService(self.database).create_card_from_search_result(result, **fields)

    def record_search_history(self, criteria, max_items=20):
        return self.database.record_search_history(criteria, max_items=max_items)

    def list_search_history(self, limit=20):
        return self.database.list_search_history(limit=limit)

    def clear_search_history(self):
        return self.database.clear_search_history()

    def create_saved_search(self, name, criteria):
        return self.database.create_saved_search(name, criteria)

    def list_saved_searches(self):
        return self.database.list_saved_searches()

    def update_saved_search(self, saved_id, name, criteria):
        return self.database.update_saved_search(saved_id, name, criteria)

    def delete_saved_search(self, saved_id):
        return self.database.delete_saved_search(saved_id)

    def create_ingestion_job(self, file_paths, kb_id=None):
        return self.database.create_ingestion_job(file_paths, kb_id=kb_id)

    def get_ingestion_job(self, job_id):
        return self.database.get_ingestion_job(job_id)

    def list_ingestion_jobs(self, limit=50, status=None):
        return self.database.list_ingestion_jobs(limit=limit, status=status)

    def list_ingestion_job_items(self, job_id):
        return self.database.list_ingestion_job_items(job_id)

    def set_ingestion_job_status(self, job_id, status, error_message=None):
        return self.database.set_ingestion_job_status(job_id, status, error_message)

    def update_ingestion_job_item(self, item_id, **updates):
        return self.database.update_ingestion_job_item(item_id, **updates)

    def recover_interrupted_jobs(self):
        return self.database.recover_interrupted_jobs()

    def search_content(
        self,
        keywords,
        kb_id=None,
        match_mode="all",
        limit=500,
        file_types=None,
        offset=0,
        sort_by="relevance",
        tag=None,
        favorite_only=False,
    ):
        return self.database.search_content(
            keywords,
            kb_id=kb_id,
            match_mode=match_mode,
            limit=limit,
            file_types=file_types,
            offset=offset,
            sort_by=sort_by,
            tag=tag,
            favorite_only=favorite_only,
        )

    def search_documents(
        self,
        keywords,
        kb_id=None,
        match_mode="all",
        limit=500,
        file_types=None,
        offset=0,
        sort_by="relevance",
        tag=None,
        favorite_only=False,
    ):
        return self.database.search_documents(
            keywords,
            kb_id=kb_id,
            match_mode=match_mode,
            limit=limit,
            file_types=file_types,
            offset=offset,
            sort_by=sort_by,
            tag=tag,
            favorite_only=favorite_only,
        )

    def search_documents_with_meta(
        self,
        keywords,
        kb_id=None,
        match_mode="all",
        limit=500,
        file_types=None,
        offset=0,
        sort_by="relevance",
        tag=None,
        favorite_only=False,
        max_scan_documents=50000,
    ):
        return self.database.search_documents_with_meta(
            keywords,
            kb_id=kb_id,
            match_mode=match_mode,
            limit=limit,
            file_types=file_types,
            offset=offset,
            sort_by=sort_by,
            tag=tag,
            favorite_only=favorite_only,
            max_scan_documents=max_scan_documents,
        )

    def get_chunk_context(self, chunk_id, radius=1):
        return self.database.get_chunk_context(chunk_id, radius=radius)

    def add_document_to_knowledge_base(self, doc_id, kb_id):
        return self.database.add_document_to_knowledge_base(doc_id, kb_id)

    def list_document_knowledge_base_ids(self, doc_id):
        return self.database.list_document_knowledge_base_ids(doc_id)

    def remove_document_from_knowledge_base(self, doc_id, kb_id):
        return self.database.remove_document_from_knowledge_base(doc_id, kb_id)

    def move_document_to_knowledge_base(self, doc_id, kb_id):
        return self.database.move_document_to_knowledge_base(doc_id, kb_id)

    def delete_document(self, doc_id):
        return self.database.delete_document(doc_id)

    def soft_delete_document(self, doc_id):
        return self.database.soft_delete_document(doc_id)

    def restore_document(self, doc_id):
        return self.database.restore_document(doc_id)

    def list_deleted_documents(self, **filters):
        return self.database.list_deleted_documents(**filters)

    def batch_soft_delete_documents(self, document_ids):
        return self.database.batch_soft_delete_documents(document_ids)

    def batch_restore_documents(self, document_ids):
        return self.database.batch_restore_documents(document_ids)

    def batch_purge_documents(self, document_ids):
        return self.database.batch_purge_documents(document_ids)

    def batch_add_documents_to_knowledge_base(self, document_ids, kb_id):
        return self.database.batch_add_documents_to_knowledge_base(document_ids, kb_id)

    def batch_remove_documents_from_knowledge_base(self, document_ids, kb_id):
        return self.database.batch_remove_documents_from_knowledge_base(document_ids, kb_id)

    def batch_move_documents_to_knowledge_base(self, document_ids, kb_id):
        return self.database.batch_move_documents_to_knowledge_base(document_ids, kb_id)

    def batch_set_document_favorite(self, document_ids, favorite):
        return self.database.batch_set_document_favorite(document_ids, favorite)

    def batch_set_document_tags(self, document_ids, tags):
        return self.database.batch_set_document_tags(document_ids, tags)

    def reingest_document(self, doc_id, on_progress=None):
        if self.ingestion_service is None:
            raise RuntimeError("当前服务未配置重解析能力")
        return self.ingestion_service.reingest_document(doc_id, on_progress=on_progress)
