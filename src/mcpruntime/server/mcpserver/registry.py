"""
MCPRuntime Registry — Modular tool/resource/prompt discovery and composition.

The Registry allows you to split server definitions across multiple files and
modules, then compose them onto one MCPServer at startup.

This is the recommended pattern for large deployments where different teams or
feature areas own different groups of tools.

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>

Patterns:
    # tools/search.py
    from mcpruntime.server.mcpserver.registry import registry

    @registry.tool()
    def web_search(query: str) -> str:
        ...

    # tools/database.py
    @registry.tool()
    def query_db(sql: str) -> str:
        ...

    # server.py
    from mcpruntime.server.mcpserver import MCPServer
    from mcpruntime.server.mcpserver.registry import registry
    import tools.search, tools.database

    server = MCPServer("my-agent")
    registry.mount(server)
    server.run()

Multiple named registries:
    from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry

    analytics_reg = MCPRuntimeRegistry("analytics")
    ops_reg = MCPRuntimeRegistry("ops")

    @analytics_reg.tool()
    def run_report(...): ...

    @ops_reg.tool()
    def restart_service(...): ...

    server = MCPServer("platform")
    analytics_reg.mount(server)
    ops_reg.mount(server)
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TYPE_CHECKING

from mcpruntime.server.mcpserver.utilities.logging import get_logger

if TYPE_CHECKING:
    pass

logger = get_logger("server.registry")


# ─────────────────────────────────────────────────────────────────────────────
# Blueprint types — pending registrations before a server is available
# ─────────────────────────────────────────────────────────────────────────────

class ToolBlueprint:
    """Stores a tool function and its registration kwargs until mount()."""
    __slots__ = ("fn", "kwargs")

    def __init__(self, fn: Callable[..., Any], kwargs: dict[str, Any]) -> None:
        self.fn = fn
        self.kwargs = kwargs

    def __repr__(self) -> str:
        return f"ToolBlueprint(name={self.fn.__name__!r})"


class ResourceBlueprint:
    """Stores a resource function, its URI, and kwargs until mount()."""
    __slots__ = ("uri", "fn", "kwargs")

    def __init__(self, uri: str, fn: Callable[..., Any], kwargs: dict[str, Any]) -> None:
        self.uri = uri
        self.fn = fn
        self.kwargs = kwargs

    def __repr__(self) -> str:
        return f"ResourceBlueprint(uri={self.uri!r})"


class PromptBlueprint:
    """Stores a prompt function and its registration kwargs until mount()."""
    __slots__ = ("fn", "kwargs")

    def __init__(self, fn: Callable[..., Any], kwargs: dict[str, Any]) -> None:
        self.fn = fn
        self.kwargs = kwargs

    def __repr__(self) -> str:
        return f"PromptBlueprint(name={self.fn.__name__!r})"


# ─────────────────────────────────────────────────────────────────────────────
# Registry class
# ─────────────────────────────────────────────────────────────────────────────

class MCPRuntimeRegistry:
    """Collect tool/resource/prompt definitions across modules, then mount them.

    A registry acts like a lightweight MCPServer but defers actual registration
    until mount() is called. This lets you define tools in separate modules and
    compose them at startup.

    Args:
        name:            A label for this registry (used in log output).
        allow_override:  If True, mounting a tool whose name already exists on
                         the server will silently overwrite it. If False (default),
                         a warning is logged and the existing registration is kept.
    """

    def __init__(
        self, name: str = "default", *, allow_override: bool = False
    ) -> None:
        self.name = name
        self.allow_override = allow_override
        self._tools: list[ToolBlueprint] = []
        self._resources: list[ResourceBlueprint] = []
        self._prompts: list[PromptBlueprint] = []

    # ──────────────────────────────────────────────────────────────────────
    # Registration decorators
    # ──────────────────────────────────────────────────────────────────────

    def tool(self, **kwargs: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: register a function as a tool blueprint.

        All kwargs are forwarded to server.add_tool() at mount time.

        Example:
            @registry.tool(description="Custom description override")
            def my_tool(x: int) -> int:
                return x * 2
        """
        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            self._tools.append(ToolBlueprint(fn, kwargs))
            logger.debug(f"[registry:{self.name}] tool blueprint queued: {fn.__name__}")
            return fn
        return decorator

    def resource(
        self, uri: str, **kwargs: Any
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: register a function as a resource blueprint.

        Args:
            uri: The MCP resource URI (e.g. "mcpruntime://my-resource").

        All other kwargs are forwarded to server.resource() at mount time.
        """
        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            self._resources.append(ResourceBlueprint(uri, fn, kwargs))
            logger.debug(f"[registry:{self.name}] resource blueprint queued: {uri}")
            return fn
        return decorator

    def prompt(self, **kwargs: Any) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: register a function as a prompt blueprint.

        All kwargs are forwarded to server.prompt() at mount time.
        """
        def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            self._prompts.append(PromptBlueprint(fn, kwargs))
            logger.debug(f"[registry:{self.name}] prompt blueprint queued: {fn.__name__}")
            return fn
        return decorator

    # ──────────────────────────────────────────────────────────────────────
    # Mount
    # ──────────────────────────────────────────────────────────────────────

    def mount(self, server: Any) -> "MountResult":
        """Mount all blueprints onto an MCPServer instance.

        This is the one-shot call that registers everything collected by this
        registry onto a live server. Safe to call multiple times; each call
        re-registers all blueprints (useful for hot-reload scenarios).

        Args:
            server: The MCPServer instance to register onto.

        Returns:
            A MountResult with counts of what was registered.
        """
        existing_tools: set[str] = set(
            getattr(server._tool_manager, "_tools", {}).keys()
        )

        mounted_tools = 0
        skipped_tools = 0
        for bp in self._tools:
            tool_name = bp.fn.__name__
            if tool_name in existing_tools and not self.allow_override:
                logger.warning(
                    f"[registry:{self.name}] Tool '{tool_name}' already registered on "
                    f"server '{server.name}'. Skipping (set allow_override=True to overwrite)."
                )
                skipped_tools += 1
                continue
            server.add_tool(bp.fn, **bp.kwargs)
            mounted_tools += 1

        mounted_resources = 0
        for bp in self._resources:
            decorator = server.resource(bp.uri, **bp.kwargs)
            decorator(bp.fn)
            mounted_resources += 1

        mounted_prompts = 0
        for bp in self._prompts:
            decorator = server.prompt(**bp.kwargs)
            decorator(bp.fn)
            mounted_prompts += 1

        result = MountResult(
            registry_name=self.name,
            server_name=server.name,
            tools=mounted_tools,
            resources=mounted_resources,
            prompts=mounted_prompts,
            skipped=skipped_tools,
        )
        logger.info(str(result))
        return result

    # ──────────────────────────────────────────────────────────────────────
    # Introspection helpers
    # ──────────────────────────────────────────────────────────────────────

    def list_tools(self) -> list[str]:
        """Return the names of all queued tool blueprints."""
        return [bp.fn.__name__ for bp in self._tools]

    def list_resources(self) -> list[str]:
        """Return the URIs of all queued resource blueprints."""
        return [bp.uri for bp in self._resources]

    def list_prompts(self) -> list[str]:
        """Return the names of all queued prompt blueprints."""
        return [bp.fn.__name__ for bp in self._prompts]

    def clear(self) -> None:
        """Remove all queued blueprints from this registry."""
        self._tools.clear()
        self._resources.clear()
        self._prompts.clear()
        logger.debug(f"[registry:{self.name}] Cleared all blueprints")

    def __len__(self) -> int:
        return len(self._tools) + len(self._resources) + len(self._prompts)

    def __repr__(self) -> str:
        return (
            f"MCPRuntimeRegistry(name={self.name!r}, "
            f"tools={len(self._tools)}, "
            f"resources={len(self._resources)}, "
            f"prompts={len(self._prompts)})"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Mount result — returned by mount() for inspection or testing
# ─────────────────────────────────────────────────────────────────────────────

class MountResult:
    """Result of a registry.mount() call."""
    __slots__ = ("registry_name", "server_name", "tools", "resources", "prompts", "skipped")

    def __init__(
        self,
        registry_name: str,
        server_name: str,
        tools: int,
        resources: int,
        prompts: int,
        skipped: int,
    ) -> None:
        self.registry_name = registry_name
        self.server_name = server_name
        self.tools = tools
        self.resources = resources
        self.prompts = prompts
        self.skipped = skipped

    def __str__(self) -> str:
        base = (
            f"[registry:{self.registry_name}] Mounted onto '{self.server_name}': "
            f"{self.tools} tools, {self.resources} resources, {self.prompts} prompts"
        )
        if self.skipped:
            base += f" ({self.skipped} skipped due to name conflicts)"
        return base

    def __repr__(self) -> str:
        return (
            f"MountResult(tools={self.tools}, resources={self.resources}, "
            f"prompts={self.prompts}, skipped={self.skipped})"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Module-level default registry
# ─────────────────────────────────────────────────────────────────────────────

# Import and decorate directly in your tool modules:
#   from mcpruntime.server.mcpserver.registry import registry
#   @registry.tool()
#   def my_tool(...): ...
registry = MCPRuntimeRegistry("global")
