"""
MCPRuntime — Production-grade Python runtime for the Model Context Protocol.

Built and maintained by Hassan Saleem
GitHub: https://github.com/hassansaleem-aptly
Repository: https://github.com/hassansaleem-aptly/mcpruntime

MCPRuntime is a fully-featured Python SDK implementing the Model Context Protocol,
enhanced for production deployments: lifecycle hooks, rate limiting, live metrics,
health endpoints, tool caching, connection pooling, and a modular registry system.

Quick Start:
    >>> from mcpruntime.server.mcpserver import MCPServer
    >>> server = MCPServer("my-agent")
    >>>
    >>> @server.tool()
    >>> def greet(name: str) -> str:
    ...     return f"Hello, {name}!"
    >>>
    >>> server.run()

CLI:
    $ mcpruntime dev server.py
    $ mcpruntime run server.py
    $ mcpruntime info
    $ mr dev server.py        # short alias

Production features:
    >>> from mcpruntime.server.mcpserver import (
    ...     MCPServer,
    ...     HookManager,
    ...     MetricsMiddleware,
    ...     RateLimitMiddleware,
    ...     RequestTimingMiddleware,
    ...     install_health_routes,
    ... )
    >>> from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry, registry
    >>> from mcpruntime.server.mcpserver.tool_cache import ToolCache
    >>> from mcpruntime.server.mcpserver.connection_pool import ConnectionPool
"""

__version__ = "1.0.0"
__author__ = "Hassan Saleem"
__author_email__ = "hassansaleem@users.noreply.github.com"
__github__ = "https://github.com/hassansaleem-aptly"
__repository__ = "https://github.com/hassansaleem-aptly/mcpruntime"
__license__ = "MIT"

from mcpruntime.client.client import Client
from mcpruntime.client.session import ClientSession
from mcpruntime.client.session_group import ClientSessionGroup
from mcpruntime.client.stdio import StdioServerParameters, stdio_client
from mcpruntime.server.session import ServerSession
from mcpruntime.server.stdio import stdio_server
from mcpruntime.shared.exceptions import MCPError, UrlElicitationRequiredError
from mcpruntime.types import (
    CallToolRequest,
    ClientCapabilities,
    ClientNotification,
    ClientRequest,
    ClientResult,
    CompleteRequest,
    CreateMessageRequest,
    CreateMessageResult,
    ElicitRequest,
    ElicitResult,
    GetPromptRequest,
    GetPromptResult,
    ImageContent,
    InitializeRequest,
    ListPromptsRequest,
    ListResourcesRequest,
    ListToolsRequest,
    LoggingMessageNotification,
    Prompt,
    PromptArgument,
    PromptMessage,
    ReadResourceRequest,
    Resource,
    ResourceContents,
    ResourceTemplate,
    ServerCapabilities,
    ServerNotification,
    ServerRequest,
    ServerResult,
    TextContent,
    Tool,
)

__all__ = [
    # Core client
    "Client",
    "ClientSession",
    "ClientSessionGroup",
    "StdioServerParameters",
    "stdio_client",
    # Core server
    "ServerSession",
    "stdio_server",
    # Exceptions
    "MCPError",
    "UrlElicitationRequiredError",
    # Protocol types
    "CallToolRequest",
    "ClientCapabilities",
    "ClientNotification",
    "ClientRequest",
    "ClientResult",
    "CompleteRequest",
    "CreateMessageRequest",
    "CreateMessageResult",
    "ElicitRequest",
    "ElicitResult",
    "GetPromptRequest",
    "GetPromptResult",
    "ImageContent",
    "InitializeRequest",
    "ListPromptsRequest",
    "ListResourcesRequest",
    "ListToolsRequest",
    "LoggingMessageNotification",
    "Prompt",
    "PromptArgument",
    "PromptMessage",
    "ReadResourceRequest",
    "Resource",
    "ResourceContents",
    "ResourceTemplate",
    "ServerCapabilities",
    "ServerNotification",
    "ServerRequest",
    "ServerResult",
    "TextContent",
    "Tool",
]
