from __future__ import annotations

from pathlib import Path
import sys


BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.mcp.server import mcp  # noqa: E402


def main() -> None:
    """Run the MCP server over stdio for IDE-hosted child processes."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
