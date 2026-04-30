from __future__ import annotations

import copy
import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any


LOGGER = logging.getLogger(__name__)


DEFAULT_TAXONOMY: dict[str, list[str]] = {
    "itemTypes": [
        "note",
        "task",
        "reminder",
        "idea",
        "decision",
        "fact",
        "followUp",
        "messageToTell",
        "archiveOnly",
    ],
    "lifeAreas": [
        "personal",
        "family",
        "work",
        "school",
        "finance",
        "health",
        "spiritual",
        "travel",
        "home",
        "business",
        "learning",
    ],
    "actionTypes": [
        "none",
        "do",
        "call",
        "email",
        "ask",
        "tell",
        "buy",
        "research",
        "review",
        "decide",
        "schedule",
        "followUp",
    ],
    "reminderTypes": ["none", "oneTime", "daily", "weekly", "monthly", "yearly", "custom"],
    "searchModes": [
        "actionNeeded",
        "reminder",
        "referenceOnly",
        "archived",
        "waiting",
        "someday",
        "important",
    ],
    "statuses": ["open", "done", "waiting", "archived", "someday"],
    "priorities": ["low", "medium", "high", "critical"],
}


TAXONOMY_CHILD_TAGS: dict[str, str] = {
    "itemTypes": "itemType",
    "lifeAreas": "lifeArea",
    "actionTypes": "actionType",
    "reminderTypes": "reminderType",
    "searchModes": "searchMode",
    "statuses": "status",
    "priorities": "priority",
}


TAXONOMY_FIELD_GROUPS: dict[str, str] = {
    "item_type": "itemTypes",
    "life_area": "lifeAreas",
    "action_type": "actionTypes",
    "reminder_type": "reminderTypes",
    "search_mode": "searchModes",
    "status": "statuses",
    "priority": "priorities",
}


TAXONOMY_FIELD_XML_NAMES: dict[str, str] = {
    "item_type": "itemType",
    "life_area": "lifeArea",
    "action_type": "actionType",
    "reminder_type": "reminderType",
    "search_mode": "searchMode",
    "status": "status",
    "priority": "priority",
}


TAXONOMY_FIELD_LABELS: dict[str, str] = {
    "item_type": "Item Type",
    "life_area": "Life Area",
    "action_type": "Action Type",
    "reminder_type": "Reminder Type",
    "search_mode": "Search Mode",
    "status": "Status",
    "priority": "Priority",
}


@dataclass(frozen=True, slots=True)
class TaxonomyErrorDetail:
    field: str
    xml_field: str
    label: str
    group: str
    value: str
    allowed_values: list[str]

    def message(self) -> str:
        allowed = ", ".join(self.allowed_values) if self.allowed_values else "no values are configured"
        return f"Invalid {self.label}: {self.value!r}. Allowed values: {allowed}."

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "xmlField": self.xml_field,
            "label": self.label,
            "group": self.group,
            "value": self.value,
            "allowedValues": list(self.allowed_values),
        }


class TaxonomyValidationError(ValueError):
    """Raised when submitted first-class taxonomy fields do not match XML values."""

    def __init__(self, details: list[TaxonomyErrorDetail]) -> None:
        self.details = details
        super().__init__("; ".join(detail.message() for detail in details))

    def messages(self) -> list[str]:
        return [detail.message() for detail in self.details]

    def to_error_payload(self) -> dict[str, Any]:
        return {
            "code": "invalid_taxonomy_value",
            "message": str(self),
            "fields": [detail.to_dict() for detail in self.details],
        }


class TaxonomyService:
    """Loads XML taxonomy with a small file-signature cache."""

    def __init__(self, xml_file_path: Path) -> None:
        self.xml_file_path = xml_file_path
        self._cache_key: tuple[int, int] | None = None
        self._cache: dict[str, list[str]] | None = None

    def invalidate(self) -> None:
        self._cache_key = None
        self._cache = None

    def get_taxonomy(self) -> dict[str, list[str]]:
        cache_key = self._current_cache_key()
        if self._cache is not None and cache_key == self._cache_key:
            return copy.deepcopy(self._cache)

        taxonomy = self._load_taxonomy()
        self._cache_key = cache_key
        self._cache = taxonomy
        return copy.deepcopy(taxonomy)

    def default_field_values(self) -> dict[str, str]:
        taxonomy = self.get_taxonomy()
        defaults: dict[str, str] = {}
        for field_name, group_name in TAXONOMY_FIELD_GROUPS.items():
            values = taxonomy.get(group_name) or DEFAULT_TAXONOMY[group_name]
            defaults[field_name] = values[0] if values else ""
        return defaults

    def validate_values(
        self,
        values: dict[str, str],
        *,
        existing_values: dict[str, str] | None = None,
        fields: set[str] | None = None,
    ) -> None:
        taxonomy = self.get_taxonomy()
        details: list[TaxonomyErrorDetail] = []
        existing_values = existing_values or {}
        fields_to_validate = fields or set(TAXONOMY_FIELD_GROUPS)

        for field_name in fields_to_validate:
            group_name = TAXONOMY_FIELD_GROUPS[field_name]
            value = _clean(values.get(field_name))
            if not value:
                continue

            allowed_values = taxonomy.get(group_name, [])
            if value in allowed_values:
                continue

            if existing_values.get(field_name) == value:
                continue

            details.append(
                TaxonomyErrorDetail(
                    field=field_name,
                    xml_field=TAXONOMY_FIELD_XML_NAMES[field_name],
                    label=TAXONOMY_FIELD_LABELS[field_name],
                    group=group_name,
                    value=value,
                    allowed_values=allowed_values,
                )
            )

        if details:
            raise TaxonomyValidationError(details)

    def create_default_taxonomy_node(self) -> ET.Element:
        taxonomy = ET.Element("taxonomy")
        for group_name in DEFAULT_TAXONOMY:
            taxonomy.append(self.create_default_group_node(group_name))
        return taxonomy

    def create_default_group_node(self, group_name: str) -> ET.Element:
        group = ET.Element(group_name)
        child_name = TAXONOMY_CHILD_TAGS[group_name]
        for value in DEFAULT_TAXONOMY[group_name]:
            ET.SubElement(group, child_name).text = value
        return group

    def _current_cache_key(self) -> tuple[int, int] | None:
        try:
            stat_result = self.xml_file_path.stat()
        except FileNotFoundError:
            return None
        return (stat_result.st_mtime_ns, stat_result.st_size)

    def _load_taxonomy(self) -> dict[str, list[str]]:
        if not self.xml_file_path.exists():
            LOGGER.warning("XML datastore does not exist while loading taxonomy: %s", self.xml_file_path)
            return copy.deepcopy(DEFAULT_TAXONOMY)

        try:
            root = ET.parse(self.xml_file_path).getroot()
        except ET.ParseError:
            LOGGER.exception("Unable to parse XML datastore while loading taxonomy: %s", self.xml_file_path)
            raise

        taxonomy_node = root.find("taxonomy")
        if taxonomy_node is None:
            LOGGER.warning("XML datastore has no taxonomy section; using default taxonomy in memory.")
            return copy.deepcopy(DEFAULT_TAXONOMY)

        taxonomy: dict[str, list[str]] = {}
        for group_node in list(taxonomy_node):
            group_name = group_node.tag
            if not group_name:
                LOGGER.warning("Skipping taxonomy group with empty tag in %s", self.xml_file_path)
                continue

            values = self._values_from_group(group_node)
            if not values and group_name in DEFAULT_TAXONOMY:
                LOGGER.warning(
                    "Taxonomy group %s is empty or malformed; using default values in memory.",
                    group_name,
                )
                values = list(DEFAULT_TAXONOMY[group_name])
            taxonomy[group_name] = values

        for group_name, default_values in DEFAULT_TAXONOMY.items():
            if group_name not in taxonomy:
                LOGGER.warning("Taxonomy group %s is missing; using default values in memory.", group_name)
                taxonomy[group_name] = list(default_values)

        return taxonomy

    def _values_from_group(self, group_node: ET.Element) -> list[str]:
        values: list[str] = []
        direct_text = _clean(group_node.text)
        if direct_text:
            LOGGER.warning(
                "Taxonomy group %s has direct text; expected child elements. Using direct text as a value.",
                group_node.tag,
            )
            values.append(direct_text)

        expected_child_tag = TAXONOMY_CHILD_TAGS.get(group_node.tag)
        for child_node in list(group_node):
            if expected_child_tag and child_node.tag != expected_child_tag:
                LOGGER.warning(
                    "Taxonomy group %s contains unexpected child <%s>; expected <%s>.",
                    group_node.tag,
                    child_node.tag,
                    expected_child_tag,
                )

            value = _clean(child_node.text)
            if value:
                values.append(value)
            else:
                LOGGER.warning("Taxonomy group %s contains an empty <%s> value.", group_node.tag, child_node.tag)

        return values


def _clean(value: str | None) -> str:
    return " ".join((value or "").split())
