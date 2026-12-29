"""Application-level operations for knowledge cards and personal notes."""


class KnowledgeCardService:
    def __init__(self, database):
        self.database = database

    def create_folder(self, name, parent_id=None):
        return self.database.create_card_folder(name, parent_id=parent_id)

    def list_folders(self):
        return self.database.list_card_folders()

    def delete_folder(self, folder_id):
        return self.database.delete_card_folder(folder_id)

    def create_card(
        self,
        title,
        highlight="",
        conclusion="",
        notes="",
        folder_id=None,
        is_favorite=False,
        source=None,
    ):
        return self.database.create_knowledge_card(
            title,
            highlight=highlight,
            conclusion=conclusion,
            notes=notes,
            folder_id=folder_id,
            is_favorite=is_favorite,
            source=source,
        )

    def create_card_from_search_result(
        self,
        result,
        title=None,
        conclusion="",
        notes="",
        folder_id=None,
        is_favorite=False,
    ):
        result = result if isinstance(result, dict) else {}
        chunks = result.get("chunks") if isinstance(result.get("chunks"), list) else []
        primary_chunk = chunks[0] if chunks else {}
        excerpt = result.get("snippet") or primary_chunk.get("snippet") or result.get("content") or primary_chunk.get("content") or ""
        default_title = result.get("original_name") or result.get("source_name")
        if not default_title:
            default_title = next((line.strip() for line in str(excerpt).splitlines() if line.strip()), "未命名知识卡片")
        matched_pages = result.get("matched_pages") if isinstance(result.get("matched_pages"), list) else []
        source = {
            "document_id": result.get("document_id"),
            "chunk_id": result.get("id", result.get("chunk_id", primary_chunk.get("id"))),
            "source_name": result.get("original_name", result.get("source_name", "")),
            "source_path": result.get("file_path", result.get("source_path", "")),
            "page_number": result.get("page_number") or (matched_pages[0] if matched_pages else primary_chunk.get("page_number")),
            "chunk_index": result.get("chunk_index", primary_chunk.get("chunk_index")),
            "excerpt": excerpt,
        }
        return self.create_card(
            title or default_title,
            highlight=excerpt,
            conclusion=conclusion,
            notes=notes,
            folder_id=folder_id,
            is_favorite=is_favorite,
            source=source,
        )

    def get_card(self, card_id):
        return self.database.get_knowledge_card(card_id)

    def list_cards(self, keyword=None, folder_id=None, favorite_only=False):
        return self.database.list_knowledge_cards(
            keyword=keyword, folder_id=folder_id, favorite_only=favorite_only
        )

    def update_card(self, card_id, **fields):
        return self.database.update_knowledge_card(card_id, **fields)

    def delete_card(self, card_id):
        return self.database.delete_knowledge_card(card_id)

    def add_relation(self, card_id, related_card_id, relation_type="related"):
        return self.database.add_card_relation(card_id, related_card_id, relation_type=relation_type)

    def remove_relation(self, card_id, related_card_id):
        return self.database.remove_card_relation(card_id, related_card_id)

    @staticmethod
    def _source_markdown(source):
        name = source.get("source_name") or "未知来源"
        path = source.get("source_path") or ""
        location = []
        if source.get("page_number") is not None:
            location.append(f"第 {source['page_number']} 页")
        if source.get("chunk_index") is not None:
            location.append(f"分块 {int(source['chunk_index']) + 1}")
        suffix = f"（{'，'.join(location)}）" if location else ""
        link = f" — `{path}`" if path else ""
        return f"- {name}{suffix}{link}"

    def export_card_markdown(self, card_id):
        card = self.get_card(card_id)
        if not card:
            raise ValueError("知识卡片不存在")
        lines = [f"# {card['title']}", ""]
        if card.get("folder_name"):
            lines.extend([f"专题目录：{card['folder_name']}", ""])
        lines.extend(["## 结论", "", card.get("conclusion") or "（未填写）", ""])
        lines.extend(["## 重点片段", "", card.get("highlight") or "（未填写）", ""])
        lines.extend(["## 个人备注", "", card.get("notes") or "（未填写）", ""])
        lines.extend(["## 来源", ""])
        sources = card.get("sources") or []
        lines.extend(self._source_markdown(source) for source in sources)
        if not sources:
            lines.append("- 暂无来源")
        lines.extend(["", "## 关联卡片", ""])
        related = card.get("related_cards") or []
        lines.extend(f"- {item['title']}" for item in related)
        if not related:
            lines.append("- 暂无关联卡片")
        return "\n".join(lines).rstrip() + "\n"

    def export_folder_markdown(self, folder_id):
        folder = next((item for item in self.list_folders() if item["id"] == folder_id), None)
        if not folder:
            raise ValueError("专题目录不存在")
        cards = self.list_cards(folder_id=folder_id)
        lines = [f"# {folder['name']}", ""]
        for card in cards:
            lines.append(self.export_card_markdown(card["id"]).rstrip())
            lines.append("\n---\n")
        return "\n".join(lines).rstrip() + "\n"
