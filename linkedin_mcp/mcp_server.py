"""Standard MCP stdio server entrypoint delegating to `linkedin_mcp.server`."""

from __future__ import annotations

from linkedin_mcp.server import main, mcp

__all__ = ["mcp", "main"]


if __name__ == "__main__":
    main()
