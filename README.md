# Personal Memory App

A lightweight FastAPI application for storing, finding, updating, and archiving personal memories in a local XML file.

## Architecture

The app keeps route handlers thin and puts behavior in focused services:

- `app/models/memory_item.py` defines the in-memory shape of a memory item and safe form normalization.
- `app/services/taxonomy_service.py` loads taxonomy directly from XML, caches it by file modified time and size, and validates taxonomy-backed fields.
- `app/services/xml_storage_service.py` owns XML creation, parsing, ID generation, search index updates, history entries, and atomic saves.
- `app/services/search_service.py` owns keyword search, ranking, and filter-style queries such as `itemType:task`, `status:open`, `tag:python`, and `entity:Raj`.
- `app/services/memory_service.py` coordinates use cases such as add, edit, mark done, archive, recent items, and quick views.
- `app/routes/memory_routes.py` exposes the FastAPI web routes and renders Jinja2 templates.

Data is stored at `data/memory_database.xml` by default. Paths and owner/app labels are configured in `config.ini`.

## Folder Structure

```text
personal_memory_app/
    main.py
    memory_mcp_server.py
    config.ini
    requirements.txt
    README.md
    app/
        config.py
        mcp/
            server.py
            tools.py
            serialization.py
        routes/
            memory_routes.py
        services/
            memory_service.py
            search_service.py
            taxonomy_service.py
            xml_storage_service.py
        models/
            memory_item.py
        templates/
            base.html
            index.html
            add_memory.html
            edit_memory.html
            view_memory.html
            search_results.html
            quick_view.html
        static/
            css/styles.css
            js/app.js
    data/
        memory_database.xml
    logs/
        app.log
```

## Run Locally

```powershell
cd personal_memory_app
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000`.

## MCP Server

The app also includes a local stdio MCP server at:

```text
C:\junk\programs\memoryVault\personal_memory_app\memory_mcp_server.py
```

Install dependencies, then let VS Code or Copilot CLI launch the script as a child process:

```powershell
pip install -r requirements.txt
python memory_mcp_server.py
```

The server uses the same `config.ini`, service layer, dynamic XML taxonomy loader, and `data/memory_database.xml` datastore as the web app. Tool registration is isolated under `app/mcp/tools.py`, so new `@mcp.tool()` functions can be added without changing the IDE launch script.

Main MCP tools:

- `get_taxonomy`
- `list_memories`
- `search_memories`
- `get_memory`
- `add_memory`
- `update_memory`
- `mark_memory_done`
- `archive_memory`

Compatibility aliases such as `get_memory_taxonomy` and `list_recent_memories` remain available for older clients.

VS Code user or workspace `mcp.json` shape:

```json
{
  "servers": {
    "personalMemory": {
      "type": "stdio",
      "command": "python",
      "args": [
        "C:\\junk\\programs\\memoryVault\\personal_memory_app\\memory_mcp_server.py"
      ],
      "cwd": "C:\\junk\\programs\\memoryVault\\personal_memory_app"
    }
  }
}
```

Copilot CLI `~/.copilot/mcp-config.json` shape:

```json
{
  "mcpServers": {
    "personalMemory": {
      "type": "local",
      "command": "python",
      "args": [
        "C:\\junk\\programs\\memoryVault\\personal_memory_app\\memory_mcp_server.py"
      ],
      "env": {},
      "tools": ["*"]
    }
  }
}
```

## User Guide

Open `user_guide.html` in a browser for a responsive, print-friendly guide covering the web app, MCP server, personal-memory Codex skill, Windows setup, Codex/Copilot configuration, and moving the app/MCP/skill to another Windows machine.

## Search Examples

```text
python xml
itemType:task status:open
lifeArea:work priority:high
tag:finance
entity:Raj
reminderType:daily
searchMode:actionNeeded
```

## Dynamic Taxonomy

The XML datastore taxonomy is the source of truth for dropdowns, web validation, MCP validation, and taxonomy discovery. To add values, edit `data/memory_database.xml` under the existing taxonomy groups, then refresh/restart the app or MCP client if needed.

Example additions:

```xml
<itemTypes>
    <itemType>note</itemType>
    <itemType>quote</itemType>
</itemTypes>
<lifeAreas>
    <lifeArea>personal</lifeArea>
    <lifeArea>legal</lifeArea>
</lifeAreas>
<statuses>
    <status>open</status>
    <status>delegated</status>
</statuses>
<priorities>
    <priority>medium</priority>
    <priority>urgent</priority>
</priorities>
```

Use stable machine-readable strings such as `legal`, `delegated`, `urgent`, or `referenceOnly`. Avoid display-only labels with punctuation or long prose.

Supported first-class dynamic groups are:

- `itemTypes`
- `lifeAreas`
- `actionTypes`
- `reminderTypes`
- `searchModes`
- `statuses`
- `priorities`

If future XML taxonomy groups are added, `get_taxonomy` and `/taxonomy` expose them, but the app does not treat them as memory item fields unless a custom metadata design is added later.

## XML Notes

The datastore starts with taxonomy and an empty `memoryItems` section. If the XML file is deleted, the storage service recreates it safely on app startup. If a required taxonomy group is missing, the storage layer bootstraps that missing section from defaults without regenerating user-edited groups. Saves are written to a temporary file first and then moved into place under a process-level write lock.

Taxonomy reads use a lightweight cache keyed by the XML file modified time and file size. When the XML changes, the next web or MCP taxonomy read reparses it automatically.

Each saved item includes:

- Attributes for item type, life area, action type, reminder type, search mode, status, and priority.
- A `searchIndex` section for index-friendly fields and generated keywords.
- Tags, linked entities, dates, reminder details, search hints, extra context, and history entries.
