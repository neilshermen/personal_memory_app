from __future__ import annotations

from typing import Any

from app.models.memory_item import MemoryItem


def serialize_memory_item(item: MemoryItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "title": item.title,
        "details": item.details,
        "item_type": item.item_type,
        "life_area": item.life_area,
        "action_type": item.action_type,
        "reminder_type": item.reminder_type,
        "search_mode": item.search_mode,
        "status": item.status,
        "priority": item.priority,
        "tags": item.tags,
        "search_hints": item.search_hints,
        "linked_entities": [
            {"type": entity.type, "value": entity.value}
            for entity in item.linked_entities
        ],
        "created_date": item.created_date,
        "updated_date": item.updated_date,
        "due_date": item.due_date,
        "reminder_datetime": item.reminder_datetime,
        "reminder_date": item.reminder_date,
        "completed_date": item.completed_date,
        "archived_date": item.archived_date,
        "recurrence": item.recurrence,
        "source_context": item.source_context,
        "notes": item.notes,
        "search_keywords": item.search_keywords,
        "history": [
            {"date_time": entry.date_time, "text": entry.text}
            for entry in item.history
        ],
        "flags": {
            "is_archived": item.is_archived,
            "is_done": item.is_done,
            "is_important": item.is_important,
            "is_today_reminder": item.is_today_reminder,
            "is_overdue": item.is_overdue,
        },
    }


def serialize_memory_items(items: list[MemoryItem]) -> list[dict[str, Any]]:
    return [serialize_memory_item(item) for item in items]


def item_to_form_mapping(item: MemoryItem) -> dict[str, str]:
    return {
        "title": item.title,
        "details": item.details,
        "item_type": item.item_type,
        "life_area": item.life_area,
        "action_type": item.action_type,
        "reminder_type": item.reminder_type,
        "search_mode": item.search_mode,
        "status": item.status,
        "priority": item.priority,
        "tags": ", ".join(item.tags),
        "search_hints": ", ".join(item.search_hints),
        "person": _entity_values(item, "person"),
        "project": _entity_values(item, "project"),
        "topic": _entity_values(item, "topic"),
        "place": _entity_values(item, "place"),
        "organization": _entity_values(item, "organization"),
        "event": _entity_values(item, "event"),
        "due_date": item.due_date,
        "reminder_datetime": item.reminder_datetime,
        "completed_date": item.completed_date,
        "archived_date": item.archived_date,
        "recurrence": item.recurrence,
        "source_context": item.source_context,
        "notes": item.notes,
    }


def _entity_values(item: MemoryItem, entity_type: str) -> str:
    return ", ".join(
        entity.value for entity in item.linked_entities if entity.type == entity_type
    )
