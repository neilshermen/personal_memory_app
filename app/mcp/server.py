from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from app.config import BASE_DIR, load_config
from app.mcp.tools import register_memory_tools
from app.services.memory_service import MemoryService


def create_mcp() -> FastMCP:
    config = load_config()
    service = MemoryService.from_config(config, BASE_DIR)
    server = FastMCP(
        name="Personal Memory",
        instructions=(
            "Local personal memory tools backed by the same XML datastore as "
            "the Personal Memory FastAPI web app."
        ),
    )
    register_memory_tools(server, service=service, base_dir=BASE_DIR, config=config)
    return server


mcp = create_mcp()
