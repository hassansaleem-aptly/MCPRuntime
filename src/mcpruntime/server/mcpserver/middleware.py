"""
MCPRuntime Middleware — Cross-cutting middleware for MCPServer tool calls.

Provides three drop-in middleware classes. Install any combination of them
before calling server.run(); they compose cleanly.

  - RequestTimingMiddleware : logs wall-clock duration for every tool call
  - RateLimitMiddleware     : per-(client, tool) sliding-window rate limiter
  - MetricsMiddleware       : call counters + error rates; exposes get_report()

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>

Quick start:
    from mcpruntime.server.mcpserver import (
        MCPServer,
        RequestTimingMiddleware,
        RateLimitMiddleware,
        MetricsMiddleware,
    )

    server = MCPServer("my-agent")
    RequestTimingMiddleware.install(server)

    limiter = RateLimitMiddleware(max_calls=20, window_seconds=60)
    limiter.install(server)

    metrics = MetricsMiddleware()
    metrics.install(server)

    @server.resource("mcpruntime://metrics")
    def show_metrics() -> str:
        return metrics.get_report()
"""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Any

from mcpruntime.server.mcpserver.utilities.logging import get_logger

logger = get_logger("server.middleware")


# ─────────────────────────────────────────────────────────────────────────────
# Request Timing Middleware
# ─────────────────────────────────────────────────────────────────────────────

class RequestTimingMiddleware:
    """Wraps tool functions to log wall-clock execution duration.

    Uses perf_counter for high-resolution timing. Results are written to the
    DEBUG log so they do not appear in production by default.

    Usage:
        server = MCPServer("my-server")
        RequestTimingMiddleware.install(server)
    """

    @classmethod
    def install(cls, server: Any) -> None:
        """Patch all registered tools on *server* to log their timing.

        Args:
            server: An MCPServer instance whose tools will be wrapped.
        """
        tool_manager = server._tool_manager
        patched = 0

        for tool in tool_manager._tools.values():
            original_run = tool.run

            async def _timed_run(
                arguments: dict[str, Any],
                context: Any,
                convert_result: bool = False,
                _orig=original_run,
                _name=tool.name,
            ) -> Any:
                start = time.perf_counter()
                try:
                    return await _orig(arguments, context, convert_result)
                finally:
                    elapsed_ms = (time.perf_counter() - start) * 1000
                    logger.debug(f"[timing] {_name} completed in {elapsed_ms:.1f}ms")

            tool.run = _timed_run  # type: ignore[method-assign]
            patched += 1

        logger.info(f"[timing] RequestTimingMiddleware installed on {patched} tool(s)")


# ─────────────────────────────────────────────────────────────────────────────
# Rate Limiting Middleware
# ─────────────────────────────────────────────────────────────────────────────

class RateLimitMiddleware:
    """Per-client, per-tool sliding-window rate limiter.

    Tracks call timestamps per (client_id, tool_name). When a client exceeds
    max_calls within window_seconds, a RuntimeError is raised. MCPServer
    converts RuntimeError to an isError=True tool result automatically, so the
    AI client receives a clean error message instead of a crash.

    The client_id is read from the MCP request context. Falls back to
    "anonymous" if no client identity is available (e.g. stdio transport).

    Args:
        max_calls:       Max calls allowed per (client, tool) in the window.
        window_seconds:  Rolling time window in seconds.

    Usage:
        limiter = RateLimitMiddleware(max_calls=10, window_seconds=60)
        limiter.install(server)
    """

    def __init__(self, max_calls: int = 20, window_seconds: float = 60.0) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        # { (client_id, tool_name): [call_timestamp, ...] }
        self._history: dict[tuple[str, str], list[float]] = defaultdict(list)

    def _check(self, client_id: str, tool_name: str) -> None:
        """Enforce the rate limit; raise RuntimeError if exceeded."""
        key = (client_id, tool_name)
        now = time.monotonic()
        cutoff = now - self.window_seconds

        # Prune timestamps that fall outside the current window
        self._history[key] = [t for t in self._history[key] if t >= cutoff]

        if len(self._history[key]) >= self.max_calls:
            raise RuntimeError(
                f"Rate limit exceeded for tool '{tool_name}': "
                f"max {self.max_calls} calls per {self.window_seconds:.0f}s. "
                f"Please wait before retrying."
            )

        self._history[key].append(now)

    def install(self, server: Any) -> None:
        """Patch all registered tools on *server* with rate-limit enforcement.

        Args:
            server: An MCPServer instance whose tools will be wrapped.
        """
        tool_manager = server._tool_manager
        patched = 0

        for tool in tool_manager._tools.values():
            original_run = tool.run

            async def _limited_run(
                arguments: dict[str, Any],
                context: Any,
                convert_result: bool = False,
                _orig=original_run,
                _name=tool.name,
                _self=self,
            ) -> Any:
                # Resolve a client identifier from the request context
                client_id = _resolve_client_id(context)
                _self._check(client_id, _name)
                return await _orig(arguments, context, convert_result)

            tool.run = _limited_run  # type: ignore[method-assign]
            patched += 1

        logger.info(
            f"[ratelimit] RateLimitMiddleware installed on {patched} tool(s) "
            f"({self.max_calls} calls / {self.window_seconds:.0f}s)"
        )

    def reset(self, client_id: str | None = None, tool_name: str | None = None) -> None:
        """Clear rate-limit history.

        Args:
            client_id: If provided, only clear history for this client.
            tool_name: If also provided, only clear this (client, tool) pair.
        """
        if client_id and tool_name:
            self._history.pop((client_id, tool_name), None)
        elif client_id:
            keys_to_remove = [k for k in self._history if k[0] == client_id]
            for k in keys_to_remove:
                del self._history[k]
        else:
            self._history.clear()


# ─────────────────────────────────────────────────────────────────────────────
# Metrics Middleware
# ─────────────────────────────────────────────────────────────────────────────

class MetricsMiddleware:
    """Lightweight call-counter middleware.

    Tracks total calls, error counts, and total duration per tool.
    Exposes get_report() for wiring into an MCP resource endpoint, and
    get_json() for programmatic access or exporting to external systems.

    Usage:
        metrics = MetricsMiddleware()
        metrics.install(server)

        @server.resource("mcpruntime://metrics")
        def metrics_resource() -> str:
            return metrics.get_report()
    """

    def __init__(self) -> None:
        self._calls: dict[str, int] = defaultdict(int)
        self._errors: dict[str, int] = defaultdict(int)
        self._total_ms: dict[str, float] = defaultdict(float)
        self._started_at: float = time.time()

    def install(self, server: Any) -> None:
        """Patch all registered tools on *server* to collect metrics.

        Args:
            server: An MCPServer instance whose tools will be wrapped.
        """
        tool_manager = server._tool_manager
        patched = 0

        for tool in tool_manager._tools.values():
            original_run = tool.run

            async def _tracked_run(
                arguments: dict[str, Any],
                context: Any,
                convert_result: bool = False,
                _orig=original_run,
                _name=tool.name,
                _self=self,
            ) -> Any:
                _self._calls[_name] += 1
                start = time.perf_counter()
                try:
                    result = await _orig(arguments, context, convert_result)
                    return result
                except Exception:
                    _self._errors[_name] += 1
                    raise
                finally:
                    _self._total_ms[_name] += (time.perf_counter() - start) * 1000

            tool.run = _tracked_run  # type: ignore[method-assign]
            patched += 1

        logger.info(f"[metrics] MetricsMiddleware installed on {patched} tool(s)")

    def get_report(self) -> str:
        """Return a human-readable plain-text metrics report."""
        uptime = time.time() - self._started_at
        lines = [
            "MCPRuntime Metrics Report",
            f"Uptime : {_format_uptime(uptime)}",
            "",
            f"{'Tool':<30} {'Calls':>8} {'Errors':>8} {'Avg ms':>9}",
            "─" * 58,
        ]
        all_tools = sorted(set(list(self._calls) + list(self._errors)))
        if not all_tools:
            lines.append("  (no tool calls recorded yet)")
        for name in all_tools:
            calls = self._calls[name]
            errors = self._errors[name]
            avg_ms = (self._total_ms[name] / calls) if calls else 0.0
            lines.append(f"  {name:<28} {calls:>8} {errors:>8} {avg_ms:>8.1f}ms")
        return "\n".join(lines)

    def get_json(self) -> dict[str, Any]:
        """Return metrics as a dict — suitable for JSON export or dashboards."""
        uptime = time.time() - self._started_at
        all_tools = sorted(set(list(self._calls) + list(self._errors)))
        tools_data = {}
        for name in all_tools:
            calls = self._calls[name]
            avg_ms = (self._total_ms[name] / calls) if calls else 0.0
            tools_data[name] = {
                "calls": calls,
                "errors": self._errors[name],
                "avg_duration_ms": round(avg_ms, 2),
            }
        return {
            "uptime_seconds": round(uptime, 1),
            "tools": tools_data,
        }

    def reset(self) -> None:
        """Clear all collected metrics and reset the uptime clock."""
        self._calls.clear()
        self._errors.clear()
        self._total_ms.clear()
        self._started_at = time.time()


# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────

def _resolve_client_id(context: Any) -> str:
    """Extract a client identifier from the MCP request context.

    Tries several attribute paths used by different transport layers.
    Falls back to "anonymous" if none are available (e.g. stdio transport).
    """
    for path in (
        ("_request_context", "client_id"),
        ("client_id",),
        ("meta", "client_id"),
    ):
        obj = context
        for attr in path:
            obj = getattr(obj, attr, None)
            if obj is None:
                break
        if obj is not None:
            return str(obj)
    return "anonymous"


def _format_uptime(seconds: float) -> str:
    """Convert raw seconds into a human-readable uptime string."""
    seconds = int(seconds)
    days, remainder = divmod(seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    if days:
        return f"{days}d {hours}h {minutes}m"
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"
