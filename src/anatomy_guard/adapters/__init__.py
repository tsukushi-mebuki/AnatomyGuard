"""Layer 3 adapter protocols and built-in adapters (e.g., local MCP server)."""

from anatomy_guard.adapters.base import PoseAdapter
from anatomy_guard.adapters.mcp_server import MCPAnatomyService, create_mcp_server

__all__ = ["MCPAnatomyService", "PoseAdapter", "create_mcp_server"]
