import unittest

from core.knowledge_base_service import KnowledgeBaseService


class RecordingDatabase:
    def __init__(self):
        self.calls = []

    def create_knowledge_base(self, name, description=""):
        self.calls.append(("create_knowledge_base", name, description))
        return 11

    def list_knowledge_bases(self):
        self.calls.append(("list_knowledge_bases",))
        return [{"id": 11, "name": "研发资料"}]

    def delete_knowledge_base(self, kb_id):
        self.calls.append(("delete_knowledge_base", kb_id))
        return True

    def update_knowledge_base(self, kb_id, name, description=""):
        self.calls.append(("update_knowledge_base", kb_id, name, description))
        return {"id": kb_id, "name": name, "description": description}

    def list_documents(
        self, status=None, kb_id=None, keyword=None, tag=None,
        file_type=None, favorite_only=False, limit=None, offset=0, include_deleted=False,
    ):
        self.calls.append(
            (
                "list_documents", status, kb_id, keyword, tag,
                file_type, favorite_only, limit, offset, include_deleted,
            )
        )
        return [{"id": 1}]

    def list_documents_by_knowledge_base(self, kb_id, **filters):
        self.calls.append(("list_documents_by_knowledge_base", kb_id, filters))
        return [{"id": 2}]

    def list_file_types(self, kb_id=None):
        self.calls.append(("list_file_types", kb_id))
        return ["md", "pdf"]

    def get_document(self, doc_id):
        self.calls.append(("get_document", doc_id))
        return {"id": doc_id}

    def get_document_content(self, doc_id):
        self.calls.append(("get_document_content", doc_id))
        return "content"

    def search_content(
        self, keywords, kb_id=None, match_mode="all", limit=500,
        file_types=None, offset=0, sort_by="relevance", tag=None, favorite_only=False
    ):
        self.calls.append(
            ("search_content", keywords, kb_id, match_mode, limit, file_types, offset, sort_by, tag, favorite_only)
        )
        return [{"id": 3}]

    def search_documents(
        self, keywords, kb_id=None, match_mode="all", limit=500,
        file_types=None, offset=0, sort_by="relevance", tag=None, favorite_only=False
    ):
        self.calls.append(
            ("search_documents", keywords, kb_id, match_mode, limit, file_types, offset, sort_by, tag, favorite_only)
        )
        return [{"document_id": 4}]

    def search_documents_with_meta(
        self, keywords, kb_id=None, match_mode="all", limit=500,
        file_types=None, offset=0, sort_by="relevance", tag=None,
        favorite_only=False, max_scan_documents=50000,
    ):
        self.calls.append(
            (
                "search_documents_with_meta", keywords, kb_id, match_mode,
                limit, file_types, offset, sort_by, tag, favorite_only,
                max_scan_documents,
            )
        )
        return {"results": [{"document_id": 5}], "total": 1}

    def get_chunk_context(self, chunk_id, radius=1):
        self.calls.append(("get_chunk_context", chunk_id, radius))
        return {"id": chunk_id}

    def add_document_to_knowledge_base(self, doc_id, kb_id):
        self.calls.append(("add_document_to_knowledge_base", doc_id, kb_id))
        return True

    def list_document_knowledge_base_ids(self, doc_id):
        self.calls.append(("list_document_knowledge_base_ids", doc_id))
        return [2, 3]

    def remove_document_from_knowledge_base(self, doc_id, kb_id):
        self.calls.append(("remove_document_from_knowledge_base", doc_id, kb_id))
        return True

    def move_document_to_knowledge_base(self, doc_id, kb_id):
        self.calls.append(("move_document_to_knowledge_base", doc_id, kb_id))
        return True

    def delete_document(self, doc_id):
        self.calls.append(("delete_document", doc_id))
        return True

    def soft_delete_document(self, doc_id):
        self.calls.append(("soft_delete_document", doc_id))
        return True

    def restore_document(self, doc_id):
        self.calls.append(("restore_document", doc_id))
        return True

    def list_deleted_documents(self, **filters):
        self.calls.append(("list_deleted_documents", filters))
        return [{"id": 8}]

    def batch_soft_delete_documents(self, document_ids):
        self.calls.append(("batch_soft_delete_documents", document_ids))
        return {"requested": len(document_ids)}

    def batch_restore_documents(self, document_ids):
        self.calls.append(("batch_restore_documents", document_ids))
        return {"requested": len(document_ids)}

    def batch_purge_documents(self, document_ids):
        self.calls.append(("batch_purge_documents", document_ids))
        return {"requested": len(document_ids)}

    def batch_add_documents_to_knowledge_base(self, document_ids, kb_id):
        self.calls.append(("batch_add_documents_to_knowledge_base", document_ids, kb_id))
        return {"requested": len(document_ids)}

    def batch_remove_documents_from_knowledge_base(self, document_ids, kb_id):
        self.calls.append(("batch_remove_documents_from_knowledge_base", document_ids, kb_id))
        return {"requested": len(document_ids)}

    def batch_move_documents_to_knowledge_base(self, document_ids, kb_id):
        self.calls.append(("batch_move_documents_to_knowledge_base", document_ids, kb_id))
        return {"requested": len(document_ids)}

    def batch_set_document_favorite(self, document_ids, favorite):
        self.calls.append(("batch_set_document_favorite", document_ids, favorite))
        return {"requested": len(document_ids)}

    def batch_set_document_tags(self, document_ids, tags):
        self.calls.append(("batch_set_document_tags", document_ids, tags))
        return {"requested": len(document_ids)}

    def record_search_history(self, criteria, max_items=20):
        self.calls.append(("record_search_history", criteria, max_items))
        return {"criteria": criteria}

    def list_search_history(self, limit=20):
        self.calls.append(("list_search_history", limit))
        return [{"criteria": {"keywords": "alpha"}}]

    def clear_search_history(self):
        self.calls.append(("clear_search_history",))

    def create_saved_search(self, name, criteria):
        self.calls.append(("create_saved_search", name, criteria))
        return 7

    def list_saved_searches(self):
        self.calls.append(("list_saved_searches",))
        return [{"id": 7, "name": "常用", "criteria": {"keywords": "alpha"}}]

    def update_saved_search(self, saved_id, name, criteria):
        self.calls.append(("update_saved_search", saved_id, name, criteria))
        return True

    def delete_saved_search(self, saved_id):
        self.calls.append(("delete_saved_search", saved_id))
        return True


class KnowledgeBaseServiceTests(unittest.TestCase):
    def setUp(self):
        self.database = RecordingDatabase()
        self.service = KnowledgeBaseService(self.database)

    def test_search_passes_keywords_scope_mode_and_limit(self):
        result = self.service.search_content("python", kb_id=4, match_mode="any", limit=20)

        self.assertEqual(result, [{"id": 3}])
        self.assertEqual(
            self.database.calls[-1],
            ("search_content", "python", 4, "any", 20, None, 0, "relevance", None, False),
        )

    def test_search_passes_file_type_filter(self):
        self.service.search_content("python", file_types=["pdf", "md"])

        self.assertEqual(
            self.database.calls[-1],
            ("search_content", "python", None, "all", 500, ["pdf", "md"], 0, "relevance", None, False),
        )

    def test_search_passes_pagination_and_sorting(self):
        self.service.search_content("python", limit=30, offset=60, sort_by="filename")

        self.assertEqual(
            self.database.calls[-1],
            ("search_content", "python", None, "all", 30, None, 60, "filename", None, False),
        )

    def test_search_passes_asset_filters(self):
        self.service.search_content("python", tag="重点", favorite_only=True)

        self.assertEqual(
            self.database.calls[-1],
            ("search_content", "python", None, "all", 500, None, 0, "relevance", "重点", True),
        )

    def test_document_search_passes_all_filters_and_pagination(self):
        result = self.service.search_documents(
            "python",
            kb_id=4,
            match_mode="any",
            limit=20,
            file_types=["pdf"],
            offset=40,
            sort_by="filename",
            tag="重点",
            favorite_only=True,
        )

        self.assertEqual(result, [{"document_id": 4}])
        self.assertEqual(
            self.database.calls[-1],
            ("search_documents", "python", 4, "any", 20, ["pdf"], 40, "filename", "重点", True),
        )

    def test_document_search_with_meta_passes_all_arguments(self):
        result = self.service.search_documents_with_meta(
            "python",
            kb_id=4,
            match_mode="any",
            limit=20,
            file_types=["pdf"],
            offset=40,
            sort_by="filename",
            tag="重点",
            favorite_only=True,
            max_scan_documents=1234,
        )

        self.assertEqual(result, {"results": [{"document_id": 5}], "total": 1})
        self.assertEqual(
            self.database.calls[-1],
            (
                "search_documents_with_meta", "python", 4, "any", 20,
                ["pdf"], 40, "filename", "重点", True, 1234,
            ),
        )

    def test_knowledge_base_and_document_queries_delegate_to_database(self):
        self.assertEqual(self.service.create_knowledge_base("研发资料", "说明"), 11)
        self.assertEqual(self.service.list_knowledge_bases(), [{"id": 11, "name": "研发资料"}])
        self.assertEqual(self.service.list_documents(status="completed"), [{"id": 1}])
        self.assertEqual(self.service.list_documents_by_knowledge_base(11), [{"id": 2}])
        self.assertEqual(self.service.list_file_types(11), ["md", "pdf"])
        self.assertEqual(self.service.get_document(1), {"id": 1})
        self.assertEqual(self.service.get_document_content(1), "content")
        self.assertEqual(self.service.get_chunk_context(3, radius=2), {"id": 3})

    def test_knowledge_base_update_delegates_to_database(self):
        result = self.service.update_knowledge_base(11, "新名称", "新说明")

        self.assertEqual(result, {"id": 11, "name": "新名称", "description": "新说明"})
        self.assertEqual(self.database.calls[-1], ("update_knowledge_base", 11, "新名称", "新说明"))

    def test_document_relationship_mutations_delegate_to_database(self):
        self.assertTrue(self.service.add_document_to_knowledge_base(1, 2))
        self.assertEqual(self.service.list_document_knowledge_base_ids(1), [2, 3])
        self.assertTrue(self.service.remove_document_from_knowledge_base(1, 2))
        self.assertTrue(self.service.move_document_to_knowledge_base(1, 3))
        self.assertTrue(self.service.delete_document(1))
        self.assertTrue(self.service.delete_knowledge_base(3))
        self.assertEqual(
            self.database.calls[-6:],
            [
                ("add_document_to_knowledge_base", 1, 2),
                ("list_document_knowledge_base_ids", 1),
                ("remove_document_from_knowledge_base", 1, 2),
                ("move_document_to_knowledge_base", 1, 3),
                ("delete_document", 1),
                ("delete_knowledge_base", 3),
            ],
        )

    def test_document_trash_operations_delegate_to_database(self):
        self.assertTrue(self.service.soft_delete_document(1))
        self.assertTrue(self.service.restore_document(1))
        self.assertEqual(self.service.list_deleted_documents(status="completed"), [{"id": 8}])
        self.assertEqual(
            self.database.calls[-3:],
            [
                ("soft_delete_document", 1),
                ("restore_document", 1),
                ("list_deleted_documents", {"status": "completed"}),
            ],
        )

    def test_batch_document_operations_delegate_to_database(self):
        ids = [1, 2]

        self.assertEqual(self.service.batch_soft_delete_documents(ids)["requested"], 2)
        self.assertEqual(self.service.batch_restore_documents(ids)["requested"], 2)
        self.assertEqual(self.service.batch_purge_documents(ids)["requested"], 2)
        self.assertEqual(self.service.batch_add_documents_to_knowledge_base(ids, 4)["requested"], 2)
        self.assertEqual(self.service.batch_remove_documents_from_knowledge_base(ids, 4)["requested"], 2)
        self.assertEqual(self.service.batch_move_documents_to_knowledge_base(ids, 4)["requested"], 2)
        self.assertEqual(self.service.batch_set_document_favorite(ids, True)["requested"], 2)
        self.assertEqual(self.service.batch_set_document_tags(ids, ["重点"])["requested"], 2)

        self.assertEqual(
            self.database.calls[-8:],
            [
                ("batch_soft_delete_documents", ids),
                ("batch_restore_documents", ids),
                ("batch_purge_documents", ids),
                ("batch_add_documents_to_knowledge_base", ids, 4),
                ("batch_remove_documents_from_knowledge_base", ids, 4),
                ("batch_move_documents_to_knowledge_base", ids, 4),
                ("batch_set_document_favorite", ids, True),
                ("batch_set_document_tags", ids, ["重点"]),
            ],
        )

    def test_search_workbench_operations_delegate_to_database(self):
        criteria = {"keywords": "alpha", "match_mode": "all"}

        self.assertEqual(self.service.record_search_history(criteria, max_items=5), {"criteria": criteria})
        self.assertEqual(self.service.list_search_history(limit=5), [{"criteria": {"keywords": "alpha"}}])
        self.service.clear_search_history()
        self.assertEqual(self.service.create_saved_search("常用", criteria), 7)
        self.assertEqual(self.service.list_saved_searches()[0]["name"], "常用")
        self.assertTrue(self.service.update_saved_search(7, "更新", criteria))
        self.assertTrue(self.service.delete_saved_search(7))

        self.assertEqual(
            self.database.calls[-7:],
            [
                ("record_search_history", criteria, 5),
                ("list_search_history", 5),
                ("clear_search_history",),
                ("create_saved_search", "常用", criteria),
                ("list_saved_searches",),
                ("update_saved_search", 7, "更新", criteria),
                ("delete_saved_search", 7),
            ],
        )

    def test_reingest_delegates_to_ingestion_service(self):
        class RecordingIngestion:
            def reingest_document(self, doc_id, on_progress=None):
                self.call = (doc_id, on_progress)
                return {"doc_id": doc_id, "status": "completed"}

        ingestion = RecordingIngestion()
        service = KnowledgeBaseService(self.database, ingestion_service=ingestion)

        result = service.reingest_document(8)

        self.assertEqual(result, {"doc_id": 8, "status": "completed"})
        self.assertEqual(ingestion.call[0], 8)


if __name__ == "__main__":
    unittest.main()
