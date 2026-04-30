from __future__ import annotations

import asyncio
import json
import xml.etree.ElementTree as ET
from configparser import ConfigParser
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP

from app.mcp.tools import register_memory_tools
from app.routes import memory_routes
from app.services.memory_service import MemoryService


PROJECT_DIR = Path(__file__).resolve().parents[1]
EXPECTED_MCP_TOOLS = {
    "memory_ping",
    "get_taxonomy",
    "get_memory_taxonomy",
    "list_memories",
    "list_memory_quick_views",
    "list_recent_memories",
    "get_memory",
    "search_memories",
    "get_memory_quick_view",
    "add_memory",
    "update_memory",
    "mark_memory_done",
    "archive_memory",
}


def test_web_routes_support_memory_lifecycle(tmp_path: Path) -> None:
    app = _create_test_web_app(tmp_path)
    _append_taxonomy_values(
        tmp_path,
        {
            "itemTypes": ("itemType", ["quote"]),
            "lifeAreas": ("lifeArea", ["legal"]),
            "statuses": ("status", ["delegated"]),
            "priorities": ("priority", ["urgent"]),
            "customGroups": ("customGroup", ["futureValue"]),
        },
    )
    client = TestClient(app)

    response = client.get("/")
    assert response.status_code == 200
    assert "Recent Memories" in response.text
    assert "futureValue" in client.get("/taxonomy").text

    add_form = client.get("/memories/add")
    assert add_form.status_code == 200
    assert '<option value="legal"' in add_form.text

    add_response = client.post(
        "/memories/add",
        data={
            "title": "MCP/web smoke item",
            "details": "Created by route smoke test",
            "item_type": "quote",
            "life_area": "legal",
            "action_type": "do",
            "reminder_type": "none",
            "search_mode": "referenceOnly",
            "status": "delegated",
            "priority": "urgent",
            "tags": "smoke, route",
            "project": "memoryVault",
        },
        follow_redirects=False,
    )
    assert add_response.status_code == 303
    memory_id = add_response.headers["location"].rstrip("/").split("/")[-1]
    assert memory_id == "MEM-0001"

    view_response = client.get(add_response.headers["location"])
    assert view_response.status_code == 200
    assert "MCP/web smoke item" in view_response.text
    assert "Legal" in view_response.text

    search_response = client.get("/search", params={"q": "tag:smoke lifeArea:legal itemType:quote"})
    assert search_response.status_code == 200
    assert "MCP/web smoke item" in search_response.text

    edit_response = client.post(
        f"/memories/{memory_id}/edit",
        data={
            "title": "Updated smoke item",
            "details": "Updated by route smoke test",
            "item_type": "quote",
            "life_area": "legal",
            "action_type": "do",
            "reminder_type": "none",
            "search_mode": "referenceOnly",
            "status": "delegated",
            "priority": "urgent",
            "tags": "smoke, route, updated",
            "project": "memoryVault",
        },
        follow_redirects=False,
    )
    assert edit_response.status_code == 303
    assert app.state.memory_service.get_memory(memory_id).title == "Updated smoke item"

    done_response = client.post(f"/memories/{memory_id}/done", follow_redirects=False)
    assert done_response.status_code == 303
    assert app.state.memory_service.get_memory(memory_id).status == "done"

    archive_response = client.post(
        f"/memories/{memory_id}/archive",
        follow_redirects=False,
    )
    assert archive_response.status_code == 303
    archived = app.state.memory_service.get_memory(memory_id)
    assert archived.status == "archived"
    assert archived.search_mode == "archived"

    quick_view_response = client.get("/views/archived")
    assert quick_view_response.status_code == 200
    assert "Updated smoke item" in quick_view_response.text

    invalid_response = client.post(
        "/memories/add",
        data={
            "title": "Invalid taxonomy item",
            "item_type": "quote",
            "life_area": "notLegal",
            "action_type": "do",
            "reminder_type": "none",
            "search_mode": "referenceOnly",
            "status": "delegated",
            "priority": "urgent",
        },
    )
    assert invalid_response.status_code == 400
    assert "Invalid Life Area" in invalid_response.text
    assert "legal" in invalid_response.text


def test_real_web_app_serves_current_datastore_readonly() -> None:
    from main import app

    client = TestClient(app)
    items = app.state.memory_service.list_recent(limit=1, include_archived=True)

    assert client.get("/").status_code == 200
    assert client.get("/search", params={"q": ""}).status_code == 200
    assert client.get("/views/archived").status_code == 200

    if items:
        assert client.get(f"/memories/{items[0].id}").status_code == 200


def test_mcp_stdio_server_discovers_tools_and_reads_datastore() -> None:
    asyncio.run(_check_mcp_stdio_server())


def test_mcp_tools_support_memory_lifecycle_on_temp_datastore(tmp_path: Path) -> None:
    asyncio.run(_check_mcp_tool_lifecycle(tmp_path))


async def _check_mcp_stdio_server() -> None:
    params = StdioServerParameters(
        command="python",
        args=[str(PROJECT_DIR / "memory_mcp_server.py")],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            names = {tool.name for tool in tools.tools}
            assert EXPECTED_MCP_TOOLS <= names

            ping = await session.call_tool("memory_ping", {})
            ping_payload = json.loads(ping.content[0].text)
            assert ping_payload["ok"] is True
            assert ping_payload["datastore"].endswith("memory_database.xml")

            recent = await session.call_tool("list_recent_memories", {"limit": 5})
            recent_payload = json.loads(recent.content[0].text)
            assert "count" in recent_payload
            assert "items" in recent_payload

            taxonomy = await session.call_tool("get_memory_taxonomy", {})
            taxonomy_payload = json.loads(taxonomy.content[0].text)
            assert "itemTypes" in taxonomy_payload
            assert "statuses" in taxonomy_payload

            new_taxonomy = await session.call_tool("get_taxonomy", {})
            new_taxonomy_payload = json.loads(new_taxonomy.content[0].text)
            assert "lifeAreas" in new_taxonomy_payload


async def _check_mcp_tool_lifecycle(tmp_path: Path) -> None:
    config = _make_config()
    service = MemoryService.from_config(config, tmp_path)
    _append_taxonomy_values(
        tmp_path,
        {
            "itemTypes": ("itemType", ["quote"]),
            "lifeAreas": ("lifeArea", ["legal"]),
            "statuses": ("status", ["delegated"]),
            "priorities": ("priority", ["urgent"]),
            "futureGroups": ("futureGroup", ["mcpFuture"]),
        },
    )
    mcp = FastMCP("Personal Memory MCP Test")
    register_memory_tools(mcp, service=service, base_dir=tmp_path, config=config)

    tools = await mcp.list_tools()
    names = {tool.name for tool in tools}
    assert EXPECTED_MCP_TOOLS <= names

    taxonomy = _parse_tool_result(await mcp.call_tool("get_taxonomy", {}))
    assert "legal" in taxonomy["lifeAreas"]
    assert taxonomy["futureGroups"] == ["mcpFuture"]

    created = _parse_tool_result(
        await mcp.call_tool(
            "add_memory",
            {
                "title": "MCP write smoke item",
                "details": "Created by MCP smoke test",
                "itemType": "quote",
                "lifeArea": "legal",
                "action_type": "do",
                "searchMode": "referenceOnly",
                "status": "delegated",
                "priority": "urgent",
                "tags": "smoke, mcp",
                "project": "memoryVault",
            },
        )
    )
    memory_id = created["item"]["id"]
    assert created["created"] is True
    assert memory_id == "MEM-0001"
    assert created["item"]["life_area"] == "legal"

    found = _parse_tool_result(
        await mcp.call_tool("search_memories", {"query": "lifeArea:legal tag:smoke", "limit": 10})
    )
    assert found["count"] == 1
    assert found["items"][0]["id"] == memory_id

    updated = _parse_tool_result(
        await mcp.call_tool(
            "update_memory",
            {
                "memory_id": memory_id,
                "title": "Updated MCP smoke item",
                "priority": "urgent",
            },
        )
    )
    assert updated["updated"] is True
    assert updated["item"]["title"] == "Updated MCP smoke item"
    assert updated["item"]["priority"] == "urgent"

    done = _parse_tool_result(
        await mcp.call_tool("mark_memory_done", {"memory_id": memory_id})
    )
    assert done["item"]["status"] == "done"
    assert done["item"]["completed_date"]

    archived = _parse_tool_result(
        await mcp.call_tool("archive_memory", {"memory_id": memory_id})
    )
    assert archived["item"]["status"] == "archived"
    assert archived["item"]["search_mode"] == "archived"

    quick = _parse_tool_result(
        await mcp.call_tool("get_memory_quick_view", {"view_key": "archived"})
    )
    assert quick["count"] == 1
    assert quick["items"][0]["id"] == memory_id

    invalid = _parse_tool_result(
        await mcp.call_tool(
            "add_memory",
            {
                "title": "Bad MCP taxonomy item",
                "itemType": "quote",
                "lifeArea": "notLegal",
            },
        )
    )
    assert invalid["ok"] is False
    assert invalid["error"]["code"] == "invalid_taxonomy_value"
    assert invalid["error"]["fields"][0]["xmlField"] == "lifeArea"

    invalid_search = _parse_tool_result(
        await mcp.call_tool("search_memories", {"lifeArea": "notLegal"})
    )
    assert invalid_search["ok"] is False
    assert invalid_search["error"]["code"] == "invalid_taxonomy_value"


def _create_test_web_app(base_dir: Path) -> FastAPI:
    config = _make_config()
    app = FastAPI(title="Personal Memory Test")
    app.state.config = config
    app.state.base_dir = base_dir
    app.state.memory_service = MemoryService.from_config(config, base_dir)
    app.mount(
        "/static",
        StaticFiles(directory=PROJECT_DIR / "app" / "static"),
        name="static",
    )
    app.include_router(memory_routes.router)
    return app


def _make_config() -> ConfigParser:
    config = ConfigParser()
    config["app"] = {"title": "Personal Memory Test", "owner": "Test Owner"}
    config["storage"] = {"xml_file_path": "data/memory_database.xml"}
    config["ui"] = {"default_page_size": "25"}
    return config


def _append_taxonomy_values(base_dir: Path, additions: dict[str, tuple[str, list[str]]]) -> None:
    xml_path = base_dir / "data" / "memory_database.xml"
    tree = ET.parse(xml_path)
    root = tree.getroot()
    taxonomy = root.find("taxonomy")
    if taxonomy is None:
        taxonomy = ET.SubElement(root, "taxonomy")

    for group_name, (child_name, values) in additions.items():
        group = taxonomy.find(group_name)
        if group is None:
            group = ET.SubElement(taxonomy, group_name)
        existing_values = {node.text for node in group.findall(child_name)}
        for value in values:
            if value not in existing_values:
                ET.SubElement(group, child_name).text = value

    ET.indent(tree, space="    ")
    tree.write(xml_path, encoding="utf-8", xml_declaration=True)


def _parse_tool_result(result):
    if isinstance(result, tuple) and len(result) == 2:
        content, structured = result
        if isinstance(structured, dict):
            return structured
        result = content
    if isinstance(result, dict):
        return result
    if isinstance(result, list) and result and hasattr(result[0], "text"):
        return json.loads(result[0].text)
    raise AssertionError(f"Unexpected tool result: {result!r}")
