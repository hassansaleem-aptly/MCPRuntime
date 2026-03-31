"""
MCPRuntime Hooks — Lifecycle hooks for MCPServer tools, resources, and prompts.

Hooks let you run code before/after any tool call without modifying the tool
itself. Perfect for logging, auth, caching, or audit trails.

Two install modes:
  - Eager (default): install() patches tools that are already registered.
  - Lazy: pass lazy=True to also catch tools registered AFTER HookManager is created.

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>

Usage:
    from mcpruntime.server.mcpserver import MCPServer
    from mcpruntime.server.mcpserver.hooks import HookManager

    server = MCPServer("my-server")
    hooks = HookManager(server)

    @hooks.before_tool()
    async def log_call(tool_name: str, arguments: dict) -> None:
        print(f"→ Calling {tool_name} with {arguments}")

    @hooks.after_tool()
    async def log_result(tool_name: str, result: Any, duration_ms: float) -> None:
        print(f"← {tool_name} returned in {duration_ms:.1f}ms")

    @hooks.on_error()
    async def log_error(tool_name: str, error: Exception) -> None:
        print(f"✗ {tool_name} raised {error}")

    # Only hook a specific tool:
    @hooks.before_tool(only=["query_db", "web_search"])
    async def sensitive_audit(tool_name: str, arguments: dict) -> None:
        print(f"SENSITIVE CALL: {tool_name}")
"""

from __future__ import annotations

import time
from collections.abc import Callable, Awaitable
from typing import Any

from mcpruntime.server.mcpserver.utilities.logging import get_logger

logger = get_logger("server.hooks")

# Type aliases for hook callables
BeforeHook = Callable[[str, dict[str, Any]], Awaitable[None]]
AfterHook = Callable[[str, Any, float], Awaitable[None]]
ErrorHook = Callable[[str, Exception], Awaitable[None]]


def _should_run(tool_name: str, only: list[str] | None) -> bool:
    """Return True if a hook should run for this tool name."""
    return only is None or tool_name in only


class HookManager:
    """Lifecycle hook manager for MCPServer.

    Attach before/after/error hooks to tool calls on a server.
    Hooks are called in the order they are registered.

    Args:
        server: The MCPServer instance to attach hooks to.
        lazy:   If True, re-installs hooks whenever a new tool is registered.
                Useful when tools are added after HookManager is constructed.
    """

    def __init__(self, server: Any, *, lazy: bool = False) -> None:
        self._server = server
        self._lazy = lazy
        # Each entry is (hook_fn, only_filter)
        self._before: list[tuple[BeforeHook, list[str] | None]] = []
        self._after: list[tuple[AfterHook, list[str] | None]] = []
        self._on_error: list[tuple[ErrorHook, list[str] | None]] = []
        self._patched: set[str] = set()  # track which tools we've already patched
        self._install()

    # ──────────────────────────────────────────────────────────────────────
    # Public decorator API
    # ──────────────────────────────────────────────────────────────────────

    def before_tool(
        self, *, only: list[str] | None = None
    ) -> Callable[[BeforeHook], BeforeHook]:
        """Register a hook to run before every tool call.

        Args:
            only: If provided, the hook only runs for the named tools.

        The hook receives (tool_name: str, arguments: dict).
        """
        def decorator(fn: BeforeHook) -> BeforeHook:
            self._before.append((fn, only))
            # If lazy mode, re-install so new tools also get this hook
            if self._lazy:
                self._install()
            return fn
        return decorator

    def after_tool(
        self, *, only: list[str] | None = None
    ) -> Callable[[AfterHook], AfterHook]:
        """Register a hook to run after every successful tool call.

        Args:
            only: If provided, the hook only runs for the named tools.

        The hook receives (tool_name: str, result: Any, duration_ms: float).
        """
        def decorator(fn: AfterHook) -> AfterHook:
            self._after.append((fn, only))
            if self._lazy:
                self._install()
            return fn
        return decorator

    def on_error(
        self, *, only: list[str] | None = None
    ) -> Callable[[ErrorHook], ErrorHook]:
        """Register a hook to run when a tool call raises an exception.

        Args:
            only: If provided, the hook only runs for the named tools.

        The hook receives (tool_name: str, error: Exception).
        """
        def decorator(fn: ErrorHook) -> ErrorHook:
            self._on_error.append((fn, only))
            if self._lazy:
                self._install()
            return fn
        return decorator

    def reinstall(self) -> None:
        """Manually re-install hooks onto all currently registered tools.

        Call this if you registered tools after constructing HookManager
        and did not use lazy=True.
        """
        self._install()

    # ──────────────────────────────────────────────────────────────────────
    # Internal install logic
    # ──────────────────────────────────────────────────────────────────────

    def _install(self) -> None:
        """Patch tool_manager to run hooks around every tool call.

        Only patches tools that have not been patched yet, so calling
        _install() multiple times is safe.
        """
        tool_manager = self._server._tool_manager
        for tool in tool_manager._tools.values():
            if tool.name in self._patched:
                continue  # already wrapped — skip to avoid double-wrapping

            original_run = tool.run
            _name = tool.name
            _hooks = self

            async def _hooked_run(
                arguments: dict[str, Any],
                context: Any,
                convert_result: bool = False,
                _orig=original_run,
                _n=_name,
            ) -> Any:
                # --- before hooks ---
                for hook_fn, only in _hooks._before:
                    if _should_run(_n, only):
                        await hook_fn(_n, arguments)

                start = time.perf_counter()
                try:
                    result = await _orig(arguments, context, convert_result)
                    elapsed_ms = (time.perf_counter() - start) * 1000

                    # --- after hooks ---
                    for hook_fn, only in _hooks._after:
                        if _should_run(_n, only):
                            await hook_fn(_n, result, elapsed_ms)

                    return result
                except Exception as exc:
                    # --- error hooks ---
                    for hook_fn, only in _hooks._on_error:
                        if _should_run(_n, only):
                            await hook_fn(_n, exc)
                    raise

            tool.run = _hooked_run  # type: ignore[method-assign]
            self._patched.add(_name)
            logger.debug(f"[hooks] Installed lifecycle hooks on tool: {_name}")
