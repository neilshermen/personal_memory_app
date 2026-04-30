from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.memory_item import MemoryItem


FILTER_PATTERN = re.compile(r"(?P<key>[A-Za-z][A-Za-z0-9_]*)\s*(?:=|:)\s*(?P<value>\"[^\"]+\"|'[^']+'|\S+)")


FIELD_ALIASES = {
    "type": "item_type",
    "itemtype": "item_type",
    "item_type": "item_type",
    "area": "life_area",
    "lifearea": "life_area",
    "life_area": "life_area",
    "action": "action_type",
    "actiontype": "action_type",
    "action_type": "action_type",
    "reminder": "reminder_type",
    "remindertype": "reminder_type",
    "reminder_type": "reminder_type",
    "mode": "search_mode",
    "searchmode": "search_mode",
    "search_mode": "search_mode",
    "status": "status",
    "priority": "priority",
    "created": "created_date",
    "createddate": "created_date",
    "updated": "updated_date",
    "updateddate": "updated_date",
    "due": "due_date",
    "duedate": "due_date",
    "tag": "tag",
    "entity": "entity",
}


@dataclass(frozen=True, slots=True)
class ParsedSearch:
    terms: list[str]
    filters: dict[str, list[str]]


class SearchService:
    """Provides simple ranked keyword search and exact-style filters."""

    def search(
        self,
        items: list[MemoryItem],
        query: str = "",
        filters: dict[str, str | list[str]] | None = None,
    ) -> list[MemoryItem]:
        parsed = self.parse_query(query)
        combined_filters = parsed.filters
        for key, value in (filters or {}).items():
            values = value if isinstance(value, list) else [value]
            normalized_values = [str(item).strip() for item in values if str(item).strip()]
            if normalized_values:
                combined_filters.setdefault(self._normalize_filter_key(key), []).extend(normalized_values)

        scored_items: list[tuple[int, MemoryItem]] = []
        for item in items:
            if not self._matches_filters(item, combined_filters):
                continue
            score = self._score_item(item, parsed.terms)
            if score > 0:
                scored_items.append((score, item))

        scored_items.sort(key=lambda result: (result[0], result[1].updated_date, result[1].created_date), reverse=True)
        return [item for _, item in scored_items]

    def parse_query(self, query: str) -> ParsedSearch:
        filters: dict[str, list[str]] = {}
        cleaned_query = query or ""
        for match in FILTER_PATTERN.finditer(query or ""):
            key = self._normalize_filter_key(match.group("key"))
            value = self._clean_filter_value(match.group("value"))
            if key and value:
                filters.setdefault(key, []).append(value)
                cleaned_query = cleaned_query.replace(match.group(0), " ")

        terms = [term.casefold() for term in re.findall(r"[A-Za-z0-9_\-]+", cleaned_query)]
        return ParsedSearch(terms=terms, filters=filters)

    def _score_item(self, item: MemoryItem, terms: list[str]) -> int:
        if not terms:
            return 1

        searchable_text = item.keyword_text().casefold()
        if any(term not in searchable_text for term in terms):
            return 0

        title = item.title.casefold()
        details = item.details.casefold()
        tags = " ".join(item.tags).casefold()
        hints = " ".join(item.search_hints).casefold()

        score = 0
        for term in terms:
            if term in title:
                score += 12
            if term in tags:
                score += 8
            if term in hints:
                score += 6
            if term in details:
                score += 4
            if term in searchable_text:
                score += 2
        if item.is_today_reminder:
            score += 4
        if item.is_overdue:
            score += 4
        if item.is_important:
            score += 3
        return score

    def _matches_filters(self, item: MemoryItem, filters: dict[str, list[str]]) -> bool:
        for key, expected_values in filters.items():
            if key == "tag":
                actual_values = [tag.casefold() for tag in item.tags]
                if not any(expected.casefold() in actual_values for expected in expected_values):
                    return False
                continue

            if key == "entity":
                entity_values = [entity.value.casefold() for entity in item.linked_entities]
                if not any(
                    any(expected.casefold() in entity_value for entity_value in entity_values)
                    for expected in expected_values
                ):
                    return False
                continue

            actual_value = str(getattr(item, key, "")).casefold()
            if not any(actual_value == expected.casefold() for expected in expected_values):
                return False
        return True

    @staticmethod
    def _normalize_filter_key(key: str) -> str:
        compact_key = key.replace("-", "_").casefold()
        return FIELD_ALIASES.get(compact_key, compact_key)

    @staticmethod
    def _clean_filter_value(value: str) -> str:
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            return value[1:-1].strip()
        return value
