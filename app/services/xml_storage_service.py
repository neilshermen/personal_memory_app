from __future__ import annotations

import logging
import threading
import xml.etree.ElementTree as ET
from configparser import ConfigParser
from pathlib import Path

from app.models.memory_item import HistoryEntry, LinkedEntity, MemoryItem, today_text, utc_now_text
from app.services.taxonomy_service import TaxonomyService

LOGGER = logging.getLogger(__name__)
WRITE_LOCK = threading.RLock()


class XMLStorageService:
    """Owns XML file creation, parsing, serialization, and atomic saves."""

    def __init__(self, xml_file_path: Path, owner: str = "Neil") -> None:
        self.xml_file_path = xml_file_path
        self.owner = owner
        self.taxonomy_service = TaxonomyService(xml_file_path)
        self.ensure_xml_exists()

    @classmethod
    def from_config(cls, config: ConfigParser, base_dir: Path) -> "XMLStorageService":
        configured_path = config.get("storage", "xml_file_path", fallback="data/memory_database.xml")
        xml_file_path = (base_dir / configured_path).resolve()
        owner = config.get("app", "owner", fallback="Neil")
        return cls(xml_file_path=xml_file_path, owner=owner)

    def ensure_xml_exists(self) -> None:
        self.xml_file_path.parent.mkdir(parents=True, exist_ok=True)
        if self.xml_file_path.exists():
            self._ensure_required_nodes()
            return

        with WRITE_LOCK:
            if self.xml_file_path.exists():
                self._ensure_required_nodes()
                return
            root = self._create_empty_root()
            self._save_tree(ET.ElementTree(root))
        LOGGER.info("Created XML datastore at %s", self.xml_file_path)

    def get_taxonomy(self) -> dict[str, list[str]]:
        self.ensure_xml_exists()
        return self.taxonomy_service.get_taxonomy()

    def load_tree(self) -> ET.ElementTree:
        self.ensure_xml_exists()
        return ET.parse(self.xml_file_path)

    def get_all_items(self) -> list[MemoryItem]:
        tree = self.load_tree()
        root = tree.getroot()
        return [self._element_to_memory_item(element) for element in root.findall("./memoryItems/memoryItem")]

    def get_item(self, memory_id: str) -> MemoryItem | None:
        tree = self.load_tree()
        element = self._find_item_element(tree, memory_id)
        if element is None:
            return None
        return self._element_to_memory_item(element)

    def add_item(self, item: MemoryItem) -> MemoryItem:
        with WRITE_LOCK:
            tree = self.load_tree()
            root = tree.getroot()
            items_node = self._get_or_create(root, "memoryItems")
            item.id = self.generate_next_id(root)
            item.created_date = item.created_date or today_text()
            item.updated_date = today_text()
            item.history.append(HistoryEntry(date_time=utc_now_text(), text="Initial item created."))
            items_node.append(self._memory_item_to_element(item))
            self._save_tree(tree)
        LOGGER.info("Added memory item %s", item.id)
        return item

    def update_item(self, item: MemoryItem, history_text: str = "Memory item updated.") -> MemoryItem:
        with WRITE_LOCK:
            tree = self.load_tree()
            existing_element = self._find_item_element(tree, item.id)
            if existing_element is None:
                raise ValueError(f"Memory item not found: {item.id}")

            item.updated_date = today_text()
            item.history.append(HistoryEntry(date_time=utc_now_text(), text=history_text))

            parent = self._get_or_create(tree.getroot(), "memoryItems")
            index = list(parent).index(existing_element)
            parent.remove(existing_element)
            parent.insert(index, self._memory_item_to_element(item))
            self._save_tree(tree)
        LOGGER.info("Updated memory item %s", item.id)
        return item

    def mark_done(self, memory_id: str) -> MemoryItem:
        item = self.get_item(memory_id)
        if item is None:
            raise ValueError(f"Memory item not found: {memory_id}")
        item.status = "done"
        item.completed_date = today_text()
        return self.update_item(item, "Marked done.")

    def archive_item(self, memory_id: str) -> MemoryItem:
        item = self.get_item(memory_id)
        if item is None:
            raise ValueError(f"Memory item not found: {memory_id}")
        item.status = "archived"
        item.search_mode = "archived"
        item.archived_date = today_text()
        return self.update_item(item, "Archived item.")

    def generate_next_id(self, root: ET.Element | None = None) -> str:
        if root is None:
            root = self.load_tree().getroot()
        highest = 0
        for element in root.findall("./memoryItems/memoryItem"):
            raw_id = element.attrib.get("id", "")
            if raw_id.startswith("MEM-"):
                try:
                    highest = max(highest, int(raw_id.split("-", 1)[1]))
                except ValueError:
                    continue
        return f"MEM-{highest + 1:04d}"

    def _ensure_required_nodes(self) -> None:
        with WRITE_LOCK:
            tree = ET.parse(self.xml_file_path)
            root = tree.getroot()
            changed = False
            if root.tag != "memoryDatabase":
                raise ValueError(f"Unexpected root element in XML datastore: {root.tag}")

            taxonomy = root.find("taxonomy")
            if taxonomy is None:
                root.insert(0, self._create_taxonomy_node())
                changed = True
            else:
                existing_groups = {group.tag for group in taxonomy}
                for group_name in self.taxonomy_service.create_default_taxonomy_node():
                    if group_name.tag not in existing_groups:
                        taxonomy.append(self.taxonomy_service.create_default_group_node(group_name.tag))
                        changed = True

            if root.find("memoryItems") is None:
                ET.SubElement(root, "memoryItems")
                changed = True
            if changed:
                self._save_tree(tree)

    def _create_empty_root(self) -> ET.Element:
        root = ET.Element("memoryDatabase", {"version": "1.1", "owner": self.owner})
        root.append(self._create_taxonomy_node())
        ET.SubElement(root, "memoryItems")
        return root

    def _create_taxonomy_node(self) -> ET.Element:
        return self.taxonomy_service.create_default_taxonomy_node()

    def _find_item_element(self, tree: ET.ElementTree, memory_id: str) -> ET.Element | None:
        root = tree.getroot()
        for element in root.findall("./memoryItems/memoryItem"):
            if element.attrib.get("id") == memory_id:
                return element
        return None

    def _memory_item_to_element(self, item: MemoryItem) -> ET.Element:
        element = ET.Element(
            "memoryItem",
            {
                "id": item.id,
                "itemType": item.item_type,
                "lifeArea": item.life_area,
                "actionType": item.action_type,
                "reminderType": item.reminder_type,
                "searchMode": item.search_mode,
                "status": item.status,
                "priority": item.priority,
            },
        )

        search_index = ET.SubElement(element, "searchIndex")
        self._add_text(search_index, "type", item.item_type)
        self._add_text(search_index, "lifeArea", item.life_area)
        self._add_text(search_index, "actionType", item.action_type)
        self._add_text(search_index, "reminderType", item.reminder_type)
        self._add_text(search_index, "searchMode", item.search_mode)
        self._add_text(search_index, "status", item.status)
        self._add_text(search_index, "priority", item.priority)
        self._add_text(search_index, "createdDate", item.created_date)
        self._add_text(search_index, "updatedDate", item.updated_date)
        self._add_text(search_index, "dueDate", item.due_date)
        self._add_text(search_index, "reminderDate", item.reminder_date)
        self._add_text(search_index, "completedDate", item.completed_date)
        self._add_text(search_index, "archivedDate", item.archived_date)
        self._add_text(search_index, "keywords", item.keyword_text())

        self._add_text(element, "title", item.title)
        self._add_text(element, "details", item.details)

        tags = ET.SubElement(element, "tags")
        for tag in item.tags:
            self._add_text(tags, "tag", tag)

        linked_entities = ET.SubElement(element, "linkedEntities")
        for entity in item.linked_entities:
            entity_node = ET.SubElement(linked_entities, "entity", {"type": entity.type})
            entity_node.text = entity.value

        dates = ET.SubElement(element, "dates")
        self._add_text(dates, "created", item.created_date)
        self._add_text(dates, "updated", item.updated_date)
        self._add_text(dates, "due", item.due_date)
        self._add_text(dates, "reminder", item.reminder_datetime)
        self._add_text(dates, "completed", item.completed_date)
        self._add_text(dates, "archived", item.archived_date)

        reminder_details = ET.SubElement(element, "reminderDetails")
        self._add_text(reminder_details, "recurrence", item.recurrence)

        search_hints = ET.SubElement(element, "searchHints")
        for hint in item.search_hints:
            self._add_text(search_hints, "hint", hint)

        extra_context = ET.SubElement(element, "extraContext")
        self._add_text(extra_context, "source", item.source_context)
        self._add_text(extra_context, "notes", item.notes)

        history = ET.SubElement(element, "history")
        for entry in item.history:
            entry_node = ET.SubElement(history, "entry", {"dateTime": entry.date_time})
            entry_node.text = entry.text

        return element

    def _element_to_memory_item(self, element: ET.Element) -> MemoryItem:
        tags = [node.text or "" for node in element.findall("./tags/tag") if (node.text or "").strip()]
        hints = [node.text or "" for node in element.findall("./searchHints/hint") if (node.text or "").strip()]
        linked_entities = [
            LinkedEntity(type=node.attrib.get("type", "entity"), value=node.text or "")
            for node in element.findall("./linkedEntities/entity")
            if (node.text or "").strip()
        ]
        history = [
            HistoryEntry(date_time=node.attrib.get("dateTime", ""), text=node.text or "")
            for node in element.findall("./history/entry")
        ]

        dates = element.find("dates")
        search_index = element.find("searchIndex")
        taxonomy_defaults = self.taxonomy_service.default_field_values()

        return MemoryItem(
            id=element.attrib.get("id", ""),
            title=self._text(element, "title"),
            details=self._text(element, "details"),
            item_type=element.attrib.get("itemType")
            or self._text(search_index, "type", taxonomy_defaults.get("item_type", "")),
            life_area=element.attrib.get("lifeArea")
            or self._text(search_index, "lifeArea", taxonomy_defaults.get("life_area", "")),
            action_type=element.attrib.get("actionType")
            or self._text(search_index, "actionType", taxonomy_defaults.get("action_type", "")),
            reminder_type=element.attrib.get("reminderType")
            or self._text(search_index, "reminderType", taxonomy_defaults.get("reminder_type", "")),
            search_mode=element.attrib.get("searchMode")
            or self._text(search_index, "searchMode", taxonomy_defaults.get("search_mode", "")),
            status=element.attrib.get("status") or self._text(search_index, "status", taxonomy_defaults.get("status", "")),
            priority=element.attrib.get("priority")
            or self._text(search_index, "priority", taxonomy_defaults.get("priority", "")),
            tags=tags,
            search_hints=hints,
            linked_entities=linked_entities,
            created_date=self._text(dates, "created") or self._text(search_index, "createdDate"),
            updated_date=self._text(dates, "updated") or self._text(search_index, "updatedDate"),
            due_date=self._text(dates, "due") or self._text(search_index, "dueDate"),
            reminder_datetime=self._text(dates, "reminder") or self._text(search_index, "reminderDate"),
            completed_date=self._text(dates, "completed") or self._text(search_index, "completedDate"),
            archived_date=self._text(dates, "archived") or self._text(search_index, "archivedDate"),
            recurrence=self._text(element.find("reminderDetails"), "recurrence"),
            source_context=self._text(element.find("extraContext"), "source"),
            notes=self._text(element.find("extraContext"), "notes"),
            search_keywords=self._text(search_index, "keywords"),
            history=history,
        )

    def _save_tree(self, tree: ET.ElementTree) -> None:
        with WRITE_LOCK:
            self.xml_file_path.parent.mkdir(parents=True, exist_ok=True)
            ET.indent(tree, space="    ")
            temp_path = self.xml_file_path.with_suffix(f"{self.xml_file_path.suffix}.tmp")
            tree.write(temp_path, encoding="utf-8", xml_declaration=True)
            temp_path.replace(self.xml_file_path)
            self.taxonomy_service.invalidate()

    @staticmethod
    def _get_or_create(parent: ET.Element, name: str) -> ET.Element:
        node = parent.find(name)
        if node is None:
            node = ET.SubElement(parent, name)
        return node

    @staticmethod
    def _add_text(parent: ET.Element, name: str, value: str | None) -> ET.Element:
        node = ET.SubElement(parent, name)
        node.text = value or ""
        return node

    @staticmethod
    def _text(parent: ET.Element | None, name: str, default: str = "") -> str:
        if parent is None:
            return default
        node = parent.find(name)
        if node is None or node.text is None:
            return default
        return node.text.strip()
