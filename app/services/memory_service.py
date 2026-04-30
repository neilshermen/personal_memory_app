from __future__ import annotations

from configparser import ConfigParser
from pathlib import Path
from typing import Any

from app.models.memory_item import MemoryItem, memory_item_from_mapping, normalize_space
from app.services.search_service import SearchService
from app.services.taxonomy_service import TAXONOMY_FIELD_GROUPS
from app.services.xml_storage_service import XMLStorageService


QUICK_VIEWS: dict[str, str] = {
    "open-tasks": "Open Tasks",
    "today-reminders": "Today's Reminders",
    "recurring-reminders": "Recurring Reminders",
    "important": "Important Memories",
    "things-to-tell": "Things To Tell Someone",
    "ideas": "Ideas To Revisit",
    "decisions": "Decisions",
    "facts": "Facts",
    "waiting": "Waiting Items",
    "archived": "Archived Items",
    "reference-only": "Reference-Only Memories",
    "work": "Work Items",
    "school": "School Items",
    "spiritual": "Spiritual Items",
    "someday": "Someday Ideas",
}


class MemoryService:
    """Coordinates use cases while keeping routes thin."""

    def __init__(self, storage: XMLStorageService, search_service: SearchService) -> None:
        self.storage = storage
        self.search_service = search_service

    @classmethod
    def from_config(cls, config: ConfigParser, base_dir: Path) -> "MemoryService":
        storage = XMLStorageService.from_config(config, base_dir)
        return cls(storage=storage, search_service=SearchService())

    def get_taxonomy(self) -> dict[str, list[str]]:
        return self.storage.get_taxonomy()

    def new_memory_item(self) -> MemoryItem:
        return memory_item_from_mapping(self.taxonomy_defaults())

    def taxonomy_defaults(self) -> dict[str, str]:
        return self.storage.taxonomy_service.default_field_values()

    def item_from_form_data(self, data: dict[str, Any], existing: MemoryItem | None = None) -> MemoryItem:
        prepared_data = self._with_taxonomy_defaults(data, existing=existing)
        return memory_item_from_mapping(prepared_data, existing=existing)

    def quick_view_labels(self) -> dict[str, str]:
        return QUICK_VIEWS

    def list_recent(self, limit: int = 25, include_archived: bool = False) -> list[MemoryItem]:
        items = self.storage.get_all_items()
        if not include_archived:
            items = [item for item in items if not item.is_archived]
        items.sort(key=lambda item: (item.updated_date, item.created_date, item.id), reverse=True)
        return items[:limit]

    def get_memory(self, memory_id: str) -> MemoryItem | None:
        return self.storage.get_item(memory_id)

    def add_memory(self, data: dict[str, str]) -> MemoryItem:
        self._validate_title(data.get("title"))
        prepared_data = self._with_taxonomy_defaults(data)
        self.storage.taxonomy_service.validate_values(prepared_data)
        item = memory_item_from_mapping(prepared_data)
        return self.storage.add_item(item)

    def update_memory(self, memory_id: str, data: dict[str, str]) -> MemoryItem:
        existing = self.storage.get_item(memory_id)
        if existing is None:
            raise ValueError(f"Memory item not found: {memory_id}")
        self._validate_title(data.get("title", existing.title))
        prepared_data = self._with_taxonomy_defaults(data, existing=existing)
        changed_taxonomy_fields = self._changed_taxonomy_fields(prepared_data, existing)
        if changed_taxonomy_fields:
            self.storage.taxonomy_service.validate_values(
                prepared_data,
                existing_values=self._taxonomy_values(existing),
                fields=changed_taxonomy_fields,
            )
        item = memory_item_from_mapping(prepared_data, existing=existing)
        item.id = memory_id
        return self.storage.update_item(item)

    def mark_done(self, memory_id: str) -> MemoryItem:
        return self.storage.mark_done(memory_id)

    def archive_memory(self, memory_id: str) -> MemoryItem:
        return self.storage.archive_item(memory_id)

    def search(self, query: str = "", filters: dict[str, str | list[str]] | None = None) -> list[MemoryItem]:
        return self.search_service.search(self.storage.get_all_items(), query=query, filters=filters)

    def quick_view(self, view_key: str) -> list[MemoryItem]:
        items = self.storage.get_all_items()
        active_items = [item for item in items if not item.is_archived]
        match view_key:
            case "open-tasks":
                results = [item for item in active_items if item.item_type == "task" and item.status == "open"]
            case "today-reminders":
                results = [item for item in active_items if item.is_today_reminder]
            case "recurring-reminders":
                results = [
                    item
                    for item in active_items
                    if item.reminder_type in {"daily", "weekly", "monthly", "yearly", "custom"}
                    or bool(item.recurrence)
                ]
            case "important":
                results = [item for item in active_items if item.is_important]
            case "things-to-tell":
                results = [
                    item
                    for item in active_items
                    if item.item_type == "messageToTell" or item.action_type == "tell"
                ]
            case "ideas" | "someday":
                results = [item for item in active_items if item.item_type == "idea" or item.status == "someday"]
            case "decisions":
                results = [item for item in active_items if item.item_type == "decision"]
            case "facts":
                results = [item for item in active_items if item.item_type == "fact"]
            case "waiting":
                results = [item for item in active_items if item.status == "waiting" or item.search_mode == "waiting"]
            case "archived":
                results = [item for item in items if item.is_archived]
            case "reference-only":
                results = [item for item in active_items if item.search_mode == "referenceOnly"]
            case "work":
                results = [item for item in active_items if item.life_area == "work"]
            case "school":
                results = [item for item in active_items if item.life_area == "school"]
            case "spiritual":
                results = [item for item in active_items if item.life_area == "spiritual"]
            case _:
                results = []

        results.sort(key=lambda item: (item.is_overdue, item.is_today_reminder, item.updated_date), reverse=True)
        return results

    def _with_taxonomy_defaults(
        self,
        data: dict[str, Any],
        *,
        existing: MemoryItem | None = None,
    ) -> dict[str, str]:
        prepared_data = {key: "" if value is None else str(value) for key, value in data.items()}
        defaults = self.taxonomy_defaults()
        for field_name in TAXONOMY_FIELD_GROUPS:
            if normalize_space(prepared_data.get(field_name)):
                continue
            if existing is not None:
                prepared_data[field_name] = getattr(existing, field_name)
            else:
                prepared_data[field_name] = defaults.get(field_name, "")
        return prepared_data

    @staticmethod
    def _taxonomy_values(item: MemoryItem) -> dict[str, str]:
        return {field_name: getattr(item, field_name) for field_name in TAXONOMY_FIELD_GROUPS}

    def _changed_taxonomy_fields(self, data: dict[str, str], existing: MemoryItem) -> set[str]:
        changed: set[str] = set()
        for field_name in TAXONOMY_FIELD_GROUPS:
            submitted_value = normalize_space(data.get(field_name))
            if submitted_value and submitted_value != getattr(existing, field_name):
                changed.add(field_name)
        return changed

    @staticmethod
    def _validate_title(title: str | None) -> None:
        if not normalize_space(title):
            raise ValueError("Title is required.")
