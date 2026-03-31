"""
MCPRuntime Health — Health check HTTP routes for MCPServer.

Adds /health, /ready, and /info routes to any HTTP-transport MCPServer.
Designed for:
  - Kubernetes liveness and readiness probes
  - Load balancer health checks
  - n8n connectivity verification
  - Dashboard monitoring

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>

Usage:
    from mcpruntime.server.mcpserver import MCPServer
    from mcpruntime.server.mcpserver.health import install_health_routes

    server = MCPServer("my-agent")
    install_health_routes(server)
    server.run(transport="streamable-http", host="0.0.0.0", port=8000)

Endpoints:
    GET /health  →  liveness probe (is the process alive?)
    GET /ready   →  readiness probe (is the server initialised and serving?)
    GET /info    →  server metadata for dashboards and operators
"""

from __future__ import annotations

import importlib.metadata
import time
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

# Module-level start time so uptime is measured from import, not first request
_started_at: float = time.time()


def _uptime() -> float:
    """Return seconds since this module was imported."""
    return round(time.time() - _started_at, 1)


def _sdk_version() -> str:
    """Return the installed mcpruntime package version, or 'unknown'."""
    try:
        return importlib.metadata.version("mcpruntime")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


async def _health_handler(request: Request) -> Response:
    """Liveness probe — returns 200 OK whenever the process is running.

    Use this for Kubernetes livenessProbe: if this returns non-200,
    the pod will be restarted.
    """
    return JSONResponse(
        {
            "status": "ok",
            "uptime_seconds": _uptime(),
            "sdk": "mcpruntime",
        }
    )


async def _ready_handler(request: Request) -> Response:
    """Readiness probe — returns 200 once the server is fully initialised.

    Use this for Kubernetes readinessProbe: traffic will only be routed
    to the pod once this returns 200.

    Note: In the current implementation this is always 200 when the server
    is running. Override this handler if you need startup-gate logic
    (e.g. waiting for a database connection).
    """
    return JSONResponse(
        {
            "status": "ready",
            "uptime_seconds": _uptime(),
        }
    )


async def _info_handler(request: Request) -> Response:
    """Server metadata endpoint — useful for dashboards and operators.

    Returns SDK version, server name, tool count, and transport details.
    """
    server: Any = getattr(request.state, "mcpruntime_server", None)
    tool_count: int | None = None
    server_name: str | None = None

    if server is not None:
        server_name = getattr(server, "name", None)
        try:
            # Count registered tools without triggering async list_tools()
            tool_count = len(server._tool_manager._tools)
        except AttributeError:
            pass

    return JSONResponse(
        {
            "sdk": "mcpruntime",
            "version": _sdk_version(),
            "server_name": server_name,
            "tool_count": tool_count,
            "uptime_seconds": _uptime(),
            "author": "Hassan Saleem",
            "github": "https://github.com/hassansaleem-aptly",
            "repository": "https://github.com/hassansaleem-aptly/mcpruntime",
        }
    )


def install_health_routes(server: Any) -> None:
    """Add /health, /ready, and /info routes to an MCPServer.

    Must be called before server.run(transport="streamable-http") or
    server.run(transport="sse").

    Args:
        server: An MCPServer instance to add the routes to.

    Example:
        server = MCPServer("my-agent")
        install_health_routes(server)
        server.run(transport="streamable-http", port=8000)
    """

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> Response:
        return await _health_handler(request)

    @server.custom_route("/ready", methods=["GET"])
    async def ready(request: Request) -> Response:
        return await _ready_handler(request)

    @server.custom_route("/info", methods=["GET"])
    async def info(request: Request) -> Response:
        # Inject the server reference so _info_handler can read metadata
        request.state.mcpruntime_server = server
        return await _info_handler(request)
