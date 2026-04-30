from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Iterable


DEFAULT_ITEM_TYPE = "note"
DEFAULT_LIFE_AREA = "personal"
DEFAULT_ACTION_TYPE = "none"
DEFAULT_REMINDER_TYPE = "none"
DEFAULT_SEARCH_MODE = "referenceOnly"
DEFAULT_STATUS = "open"
DEFAULT_PRIORITY = "medium"


@dataclass(slots=True)
class LinkedEntity:
    type: str
    value: str


@dataclass(slots=True)
class HistoryEntry:
    date_time: str
    text: str


@dataclass(slots=True)
class MemoryItem:
    id: str = ""
    title: str = ""
    details: str = ""
    item_type: str = DEFAULT_ITEM_TYPE
    life_area: str = DEFAULT_LIFE_AREA
    action_type: str = DEFAULT_ACTION_TYPE
    reminder_type: str = DEFAULT_REMINDER_TYPE
    search_mode: str = DEFAULT_SEARCH_MODE
    status: str = DEFAULT_STATUS
    priority: str = DEFAULT_PRIORITY
    tags: list[str] = field(default_factory=list)
    search_hints: list[str] = field(default_factory=list)
    linked_entities: list[LinkedEntity] = field(default_factory=list)
    created_date: str = ""
    updated_date: str = ""
    due_date: str = ""
    reminder_datetime: str = ""
    completed_date: str = ""
    archived_date: str = ""
    recurrence: str = ""
    source_context: str = ""
    notes: str = ""
    search_keywords: str = ""
    history: list[HistoryEntry] = field(default_factory=list)

    @property
    def reminder_date(self) -> str:
        if not self.reminder_datetime:
            return ""
        return self.reminder_datetime.split("T", 1)[0]

    @property
    def input_reminder_datetime(self) -> str:
        if not self.reminder_datetime:
            return ""
        return self.reminder_datetime[:16]

    @property
    def is_archived(self) -> bool:
        return self.status == "archived" or self.search_mode == "archived"

    @property
    def is_done(self) -> bool:
        return self.status == "done"

    @property
    def is_important(self) -> bool:
        return self.priority in {"high", "critical"} or self.search_mode == "important"

    @property
    def is_today_reminder(self) -> bool:
        today = date.today().isoformat()
        return bool(self.reminder_date == today and not self.is_archived and not self.is_done)

    @property
    def is_overdue(self) -> bool:
        due = parse_date(self.due_date)
        if due is None:
            return False
        actionable_status = self.status in {"open", "waiting", "someday"}
        return actionable_status and due < date.today() and not self.is_archived

    @property
    def card_classes(self) -> str:
        classes = ["memory-card"]
        if self.is_archived:
            classes.append("is-archived")
        if self.is_overdue:
            classes.append("is-overdue")
        if self.is_today_reminder:
            classes.append("is-today")
        if self.is_important:
            classes.append("is-important")
        return " ".join(classes)

    @property
    def detail_preview(self) -> str:
        text = " ".join((self.details or self.notes or "").split())
        return text if len(text) <= 180 else f"{text[:177]}..."

    def searchable_values(self) -> list[str]:
        entity_values = [entity.value for entity in self.linked_entities]
        entity_types = [entity.type for entity in self.linked_entities]
        return [
            self.id,
            self.title,
            self.details,
            self.item_type,
            self.life_area,
            self.action_type,
            self.reminder_type,
            self.search_mode,
            self.status,
            self.priority,
            self.created_date,
            self.updated_date,
            self.due_date,
            self.reminder_datetime,
            self.completed_date,
            self.archived_date,
            self.recurrence,
            self.source_context,
            self.notes,
            self.search_keywords,
            *self.tags,
            *self.search_hints,
            *entity_values,
            *entity_types,
        ]

    def keyword_text(self) -> str:
        return normalize_space(" ".join(self.searchable_values()))


def normalize_space(value: str | None) -> str:
    return " ".join((value or "").split())


def split_csv(value: str | Iterable[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw_values = value.split(",")
    else:
        raw_values = []
        for item in value:
            raw_values.extend(str(item).split(","))
    seen: set[str] = set()
    values: list[str] = []
    for raw in raw_values:
        cleaned = normalize_space(raw)
        key = cleaned.casefold()
        if cleaned and key not in seen:
            values.append(cleaned)
            seen.add(key)
    return values


def normalize_date(value: str | None) -> str:
    cleaned = normalize_space(value)
    if not cleaned:
        return ""
    try:
        return date.fromisoformat(cleaned[:10]).isoformat()
    except ValueError:
        return ""


def normalize_datetime(value: str | None) -> str:
    cleaned = normalize_space(value)
    if not cleaned:
        return ""
    try:
        if "T" not in cleaned and len(cleaned) == 10:
            return datetime.fromisoformat(f"{cleaned}T00:00").isoformat(timespec="minutes")
        return datetime.fromisoformat(cleaned).isoformat(timespec="minutes")
    except ValueError:
        return ""


def parse_date(value: str | None) -> date | None:
    cleaned = normalize_space(value)
    if not cleaned:
        return None
    try:
        return date.fromisoformat(cleaned[:10])
    except ValueError:
        return None


def utc_now_text() -> str:
    return datetime.now().isoformat(timespec="seconds")


def today_text() -> str:
    return date.today().isoformat()


def memory_item_from_mapping(data: dict[str, str], existing: MemoryItem | None = None) -> MemoryItem:
    existing = existing or MemoryItem()
    linked_entities = _linked_entities_from_mapping(data)

    created_date = existing.created_date or today_text()
    completed_date = existing.completed_date
    archived_date = existing.archived_date

    status = _value_or_default(data.get("status"), existing.status or DEFAULT_STATUS)
    if status != "done":
        completed_date = "" if not data.get("completed_date") else normalize_date(data.get("completed_date"))
    if status != "archived":
        archived_date = "" if not data.get("archived_date") else normalize_date(data.get("archived_date"))

    return MemoryItem(
        id=existing.id,
        title=normalize_space(data.get("title")),
        details=normalize_space(data.get("details")),
        item_type=_value_or_default(data.get("item_type"), existing.item_type or DEFAULT_ITEM_TYPE),
        life_area=_value_or_default(data.get("life_area"), existing.life_area or DEFAULT_LIFE_AREA),
        action_type=_value_or_default(data.get("action_type"), existing.action_type or DEFAULT_ACTION_TYPE),
        reminder_type=_value_or_default(
            data.get("reminder_type"), existing.reminder_type or DEFAULT_REMINDER_TYPE
        ),
        search_mode=_value_or_default(data.get("search_mode"), existing.search_mode or DEFAULT_SEARCH_MODE),
        status=status,
        priority=_value_or_default(data.get("priority"), existing.priority or DEFAULT_PRIORITY),
        tags=split_csv(data.get("tags")),
        search_hints=split_csv(data.get("search_hints")),
        linked_entities=linked_entities,
        created_date=created_date,
        updated_date=today_text(),
        due_date=normalize_date(data.get("due_date")),
        reminder_datetime=normalize_datetime(data.get("reminder_datetime")),
        completed_date=completed_date,
        archived_date=archived_date,
        recurrence=normalize_space(data.get("recurrence")),
        source_context=normalize_space(data.get("source_context")),
        notes=normalize_space(data.get("notes")),
        search_keywords=existing.search_keywords,
        history=list(existing.history),
    )


def _value_or_default(value: str | None, default: str) -> str:
    cleaned = normalize_space(value)
    return cleaned or default


def _linked_entities_from_mapping(data: dict[str, str]) -> list[LinkedEntity]:
    entity_fields = {
        "person": "person",
        "project": "project",
        "topic": "topic",
        "place": "place",
        "organization": "organization",
        "event": "event",
    }
    entities: list[LinkedEntity] = []
    seen: set[tuple[str, str]] = set()
    for field_name, entity_type in entity_fields.items():
        for value in split_csv(data.get(field_name)):
            key = (entity_type, value.casefold())
            if key not in seen:
                entities.append(LinkedEntity(type=entity_type, value=value))
                seen.add(key)
    return entities
