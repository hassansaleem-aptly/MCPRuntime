"""
MCPRuntime MCPServer — ergonomic, production-ready MCP server.

This module exports everything you need to build and run a production
MCPServer. Import from here; don't import from sub-modules directly.

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>
Repository: https://github.com/hassansaleem-aptly/mcpruntime
"""

from mcpruntime.types import Icon

# Core server API
from .context import Context
from .server import MCPServer

# Rich content helpers
from .utilities.types import Audio, Image

# Exception hierarchy
from .exceptions import (
    InvalidSignature,
    MCPServerError,
    PromptError,
    ResourceError,
    ToolError,
    TransportError,
    ValidationError,
)

# Production features
from .middleware import MetricsMiddleware, RateLimitMiddleware, RequestTimingMiddleware
from .hooks import HookManager
from .health import install_health_routes
from .registry import MCPRuntimeRegistry, registry

__all__ = [
    # ── Core ──────────────────────────────────────────────────────────────
    "MCPServer",
    "Context",
    "Image",
    "Audio",
    "Icon",
    # ── Exceptions ────────────────────────────────────────────────────────
    "MCPServerError",
    "ValidationError",
    "ResourceError",
    "ToolError",
    "PromptError",
    "InvalidSignature",
    "TransportError",
    # ── Middleware ────────────────────────────────────────────────────────
    "RequestTimingMiddleware",
    "RateLimitMiddleware",
    "MetricsMiddleware",
    # ── Lifecycle Hooks ───────────────────────────────────────────────────
    "HookManager",
    # ── Health Endpoints ──────────────────────────────────────────────────
    "install_health_routes",
    # ── Module Registry ───────────────────────────────────────────────────
    "MCPRuntimeRegistry",
    "registry",
]
