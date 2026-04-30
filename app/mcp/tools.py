from __future__ import annotations

from configparser import ConfigParser
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from app.mcp.serialization import (
    item_to_form_mapping,
    serialize_memory_item,
    serialize_memory_items,
)
from app.services.memory_service import MemoryService
from app.services.taxonomy_service import TAXONOMY_FIELD_GROUPS, TaxonomyValidationError


MAX_RESULT_LIMIT = 100


def register_memory_tools(
    mcp: FastMCP,
    service: MemoryService,
    base_dir: Path,
    config: ConfigParser,
) -> None:
    """Register tools against the provided FastMCP instance."""

    @mcp.tool()
    def memory_ping() -> dict[str, Any]:
        """Health-check tool for the local memory MCP server."""
        return {
            "ok": True,
            "server": "personalMemory",
            "owner": config.get("app", "owner", fallback="Neil"),
            "datastore": str(service.storage.xml_file_path),
            "item_count": len(service.storage.get_all_items()),
        }

    @mcp.tool()
    def get_taxonomy() -> dict[str, list[str]]:
        """Return every taxonomy group currently present in the XML datastore."""
        return service.get_taxonomy()

    @mcp.tool()
    def get_memory_taxonomy() -> dict[str, list[str]]:
        """Compatibility alias for get_taxonomy."""
        return get_taxonomy()

    @mcp.tool()
    def list_memories(
        limit: int = 25,
        include_archived: bool = False,
    ) -> dict[str, Any]:
        """List recently updated memories from the XML datastore."""
        items = service.list_recent(
            limit=_normalize_limit(limit),
            include_archived=include_archived,
        )
        return {"ok": True, **_result_set(items)}

    @mcp.tool()
    def list_recent_memories(
        limit: int = 25,
        include_archived: bool = False,
    ) -> dict[str, Any]:
        """Compatibility alias for list_memories."""
        return list_memories(limit=limit, include_archived=include_archived)

    @mcp.tool()
    def list_memory_quick_views() -> dict[str, str]:
        """Return the supported quick view keys and display labels."""
        return service.quick_view_labels()

    @mcp.tool()
    def get_memory(memory_id: str) -> dict[str, Any]:
        """Get one memory by its id, such as MEM-0001."""
        item = service.get_memory(memory_id.strip())
        if item is None:
            return {"ok": False, "found": False, "memory_id": memory_id}
        return {"ok": True, "found": True, "item": serialize_memory_item(item)}

    @mcp.tool()
    def search_memories(
        query: str = "",
        itemType: str = "",
        lifeArea: str = "",
        actionType: str = "",
        reminderType: str = "",
        searchMode: str = "",
        status: str = "",
        priority: str = "",
        tag: str = "",
        entity: str = "",
        include_archived: bool = True,
        limit: int = 25,
        item_type: str = "",
        life_area: str = "",
        action_type: str = "",
        reminder_type: str = "",
        search_mode: str = "",
    ) -> dict[str, Any]:
        """Search memories by text and optional exact filters."""
        filters = _compact_filters(
            {
                "item_type": _coalesce(itemType, item_type),
                "life_area": _coalesce(lifeArea, life_area),
                "action_type": _coalesce(actionType, action_type),
                "reminder_type": _coalesce(reminderType, reminder_type),
                "search_mode": _coalesce(searchMode, search_mode),
                "status": status,
                "priority": priority,
                "tag": tag,
                "entity": entity,
            }
        )
        try:
            _validate_taxonomy_filters(service, query, filters)
        except TaxonomyValidationError as exc:
            return _error_response(exc)

        items = service.search(query=query, filters=filters or None)
        if not include_archived:
            items = [item for item in items if not item.is_archived]
        return {"ok": True, **_result_set(items[: _normalize_limit(limit)])}

    @mcp.tool()
    def get_memory_quick_view(view_key: str, limit: int = 50) -> dict[str, Any]:
        """Return memories for a named quick view such as open-tasks, important, or archived."""
        labels = service.quick_view_labels()
        normalized_view_key = view_key.strip()
        if normalized_view_key not in labels:
            return _error_response(ValueError(f"Unknown quick view: {view_key}"))
        items = service.quick_view(normalized_view_key)
        return {
            "ok": True,
            "view_key": normalized_view_key,
            "view_label": labels[normalized_view_key],
            **_result_set(items[: _normalize_limit(limit)]),
        }

    @mcp.tool()
    def add_memory(
        title: str,
        details: str = "",
        itemType: str = "",
        lifeArea: str = "",
        actionType: str = "",
        reminderType: str = "",
        searchMode: str = "",
        status: str = "",
        priority: str = "",
        tags: str = "",
        search_hints: str = "",
        person: str = "",
        project: str = "",
        topic: str = "",
        place: str = "",
        organization: str = "",
        event: str = "",
        due_date: str = "",
        reminder_datetime: str = "",
        recurrence: str = "",
        source_context: str = "mcp",
        notes: str = "",
        item_type: str = "",
        life_area: str = "",
        action_type: str = "",
        reminder_type: str = "",
        search_mode: str = "",
    ) -> dict[str, Any]:
        """Create a memory item using the same XML datastore as the web app."""
        data = {
            "title": title,
            "details": details,
            "item_type": _coalesce(itemType, item_type),
            "life_area": _coalesce(lifeArea, life_area),
            "action_type": _coalesce(actionType, action_type),
            "reminder_type": _coalesce(reminderType, reminder_type),
            "search_mode": _coalesce(searchMode, search_mode),
            "status": status,
            "priority": priority,
            "tags": tags,
            "search_hints": search_hints,
            "person": person,
            "project": project,
            "topic": topic,
            "place": place,
            "organization": organization,
            "event": event,
            "due_date": due_date,
            "reminder_datetime": reminder_datetime,
            "recurrence": recurrence,
            "source_context": source_context,
            "notes": notes,
        }
        try:
            item = service.add_memory(data)
        except (TaxonomyValidationError, ValueError) as exc:
            return _error_response(exc)
        return {"ok": True, "created": True, "item": serialize_memory_item(item)}

    @mcp.tool()
    def update_memory(
        memory_id: str,
        title: str | None = None,
        details: str | None = None,
        itemType: str | None = None,
        lifeArea: str | None = None,
        actionType: str | None = None,
        reminderType: str | None = None,
        searchMode: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        tags: str | None = None,
        search_hints: str | None = None,
        person: str | None = None,
        project: str | None = None,
        topic: str | None = None,
        place: str | None = None,
        organization: str | None = None,
        event: str | None = None,
        due_date: str | None = None,
        reminder_datetime: str | None = None,
        completed_date: str | None = None,
        archived_date: str | None = None,
        recurrence: str | None = None,
        source_context: str | None = None,
        notes: str | None = None,
        item_type: str | None = None,
        life_area: str | None = None,
        action_type: str | None = None,
        reminder_type: str | None = None,
        search_mode: str | None = None,
    ) -> dict[str, Any]:
        """Update a memory item. Omitted fields keep their current values; empty strings clear text fields."""
        normalized_memory_id = memory_id.strip()
        existing = service.get_memory(normalized_memory_id)
        if existing is None:
            return _error_response(ValueError(f"Memory item not found: {normalized_memory_id}"))

        data = item_to_form_mapping(existing)
        updates = {
            "title": title,
            "details": details,
            "item_type": _coalesce_optional(itemType, item_type),
            "life_area": _coalesce_optional(lifeArea, life_area),
            "action_type": _coalesce_optional(actionType, action_type),
            "reminder_type": _coalesce_optional(reminderType, reminder_type),
            "search_mode": _coalesce_optional(searchMode, search_mode),
            "status": status,
            "priority": priority,
            "tags": tags,
            "search_hints": search_hints,
            "person": person,
            "project": project,
            "topic": topic,
            "place": place,
            "organization": organization,
            "event": event,
            "due_date": due_date,
            "reminder_datetime": reminder_datetime,
            "completed_date": completed_date,
            "archived_date": archived_date,
            "recurrence": recurrence,
            "source_context": source_context,
            "notes": notes,
        }
        for key, value in updates.items():
            if value is not None:
                data[key] = value

        try:
            item = service.update_memory(normalized_memory_id, data)
        except (TaxonomyValidationError, ValueError) as exc:
            return _error_response(exc)
        return {"ok": True, "updated": True, "item": serialize_memory_item(item)}

    @mcp.tool()
    def mark_memory_done(memory_id: str) -> dict[str, Any]:
        """Mark a memory item as done and set its completion date."""
        try:
            item = service.mark_done(memory_id.strip())
        except ValueError as exc:
            return _error_response(exc)
        return {"ok": True, "updated": True, "item": serialize_memory_item(item)}

    @mcp.tool()
    def archive_memory(memory_id: str) -> dict[str, Any]:
        """Archive a memory item."""
        try:
            item = service.archive_memory(memory_id.strip())
        except ValueError as exc:
            return _error_response(exc)
        return {"ok": True, "updated": True, "item": serialize_memory_item(item)}


def _result_set(items: list[Any]) -> dict[str, Any]:
    return {
        "count": len(items),
        "items": serialize_memory_items(items),
    }


def _compact_filters(raw_filters: dict[str, str]) -> dict[str, str]:
    return {
        key: value.strip()
        for key, value in raw_filters.items()
        if value and value.strip()
    }


def _normalize_limit(limit: int) -> int:
    return max(1, min(int(limit), MAX_RESULT_LIMIT))


def _coalesce(primary: str | None, alias: str | None) -> str:
    primary = primary or ""
    alias = alias or ""
    return primary if primary.strip() else alias


def _coalesce_optional(primary: str | None, alias: str | None) -> str | None:
    if primary is not None:
        return primary
    return alias


def _error_response(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, TaxonomyValidationError):
        return {"ok": False, "error": exc.to_error_payload()}
    return {
        "ok": False,
        "error": {
            "code": "memory_error",
            "message": str(exc),
        },
    }


def _validate_taxonomy_filters(
    service: MemoryService,
    query: str,
    filters: dict[str, str],
) -> None:
    for field_name, value in filters.items():
        if field_name in TAXONOMY_FIELD_GROUPS:
            service.storage.taxonomy_service.validate_values({field_name: value}, fields={field_name})

    parsed_query = service.search_service.parse_query(query)
    for field_name, values in parsed_query.filters.items():
        if field_name not in TAXONOMY_FIELD_GROUPS:
            continue
        for value in values:
            service.storage.taxonomy_service.validate_values({field_name: value}, fields={field_name})
