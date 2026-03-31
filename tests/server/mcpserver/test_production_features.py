"""
MCPRuntime — Test suite for production features.

Tests for:
  - HookManager (lifecycle hooks)
  - RateLimitMiddleware
  - MetricsMiddleware
  - RequestTimingMiddleware
  - MCPRuntimeRegistry
  - ToolCache
  - ConnectionPool
  - Health route helpers

Run with:
    pytest tests/server/mcpserver/test_production_features.py -v

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>
"""

from __future__ import annotations

import asyncio
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# Helpers — lightweight fakes that stand in for MCPServer internals
# ─────────────────────────────────────────────────────────────────────────────

def _make_fake_tool(name: str, return_value: Any = "ok") -> MagicMock:
    """Create a fake Tool object with a working async run() method."""
    tool = MagicMock()
    tool.name = name
    tool.run = AsyncMock(return_value=return_value)
    return tool


def _make_fake_server(*tool_names: str) -> MagicMock:
    """Create a fake MCPServer with the given tools pre-registered."""
    server = MagicMock()
    server.name = "test-server"
    tools = {name: _make_fake_tool(name) for name in tool_names}
    server._tool_manager = MagicMock()
    server._tool_manager._tools = tools
    return server


# ─────────────────────────────────────────────────────────────────────────────
# HookManager tests
# ─────────────────────────────────────────────────────────────────────────────

class TestHookManager:
    """Tests for the lifecycle hook system."""

    def _make_manager(self, *tool_names: str):
        from mcpruntime.server.mcpserver.hooks import HookManager
        server = _make_fake_server(*tool_names)
        hooks = HookManager(server)
        return hooks, server

    @pytest.mark.asyncio
    async def test_before_hook_is_called(self):
        hooks, server = self._make_manager("add")
        calls = []

        @hooks.before_tool()
        async def before(tool_name: str, arguments: dict) -> None:
            calls.append(("before", tool_name, arguments))

        tool = server._tool_manager._tools["add"]
        await tool.run({"a": 1, "b": 2}, None)

        assert len(calls) == 1
        assert calls[0] == ("before", "add", {"a": 1, "b": 2})

    @pytest.mark.asyncio
    async def test_after_hook_receives_result_and_duration(self):
        hooks, server = self._make_manager("greet")
        received = {}

        @hooks.after_tool()
        async def after(tool_name: str, result: Any, duration_ms: float) -> None:
            received["tool"] = tool_name
            received["result"] = result
            received["duration_ms"] = duration_ms

        tool = server._tool_manager._tools["greet"]
        await tool.run({"name": "Alice"}, None)

        assert received["tool"] == "greet"
        assert received["result"] == "ok"  # matches _make_fake_tool default
        assert received["duration_ms"] >= 0

    @pytest.mark.asyncio
    async def test_error_hook_called_on_exception(self):
        hooks, server = self._make_manager("fail_tool")
        tool = server._tool_manager._tools["fail_tool"]
        tool.run = AsyncMock(side_effect=ValueError("boom"))

        error_calls = []

        @hooks.on_error()
        async def on_err(tool_name: str, error: Exception) -> None:
            error_calls.append((tool_name, type(error).__name__))

        with pytest.raises(ValueError, match="boom"):
            await tool.run({}, None)

        assert error_calls == [("fail_tool", "ValueError")]

    @pytest.mark.asyncio
    async def test_only_filter_skips_unmatched_tools(self):
        hooks, server = self._make_manager("safe_tool", "sensitive_tool")
        called_for = []

        @hooks.before_tool(only=["sensitive_tool"])
        async def audit(tool_name: str, arguments: dict) -> None:
            called_for.append(tool_name)

        await server._tool_manager._tools["safe_tool"].run({}, None)
        await server._tool_manager._tools["sensitive_tool"].run({}, None)

        assert called_for == ["sensitive_tool"]

    @pytest.mark.asyncio
    async def test_multiple_hooks_run_in_order(self):
        hooks, server = self._make_manager("tool_a")
        order = []

        @hooks.before_tool()
        async def first(tool_name, args): order.append("first")

        @hooks.before_tool()
        async def second(tool_name, args): order.append("second")

        await server._tool_manager._tools["tool_a"].run({}, None)
        assert order == ["first", "second"]


# ─────────────────────────────────────────────────────────────────────────────
# RateLimitMiddleware tests
# ─────────────────────────────────────────────────────────────────────────────

class TestRateLimitMiddleware:
    """Tests for the sliding-window rate limiter."""

    def _make_limiter(self, max_calls=3, window=60.0):
        from mcpruntime.server.mcpserver.middleware import RateLimitMiddleware
        return RateLimitMiddleware(max_calls=max_calls, window_seconds=window)

    def test_allows_calls_within_limit(self):
        limiter = self._make_limiter(max_calls=3)
        # Should not raise for first 3 calls
        for _ in range(3):
            limiter._check("client-1", "my_tool")

    def test_raises_on_limit_exceeded(self):
        limiter = self._make_limiter(max_calls=2)
        limiter._check("client-1", "my_tool")
        limiter._check("client-1", "my_tool")
        with pytest.raises(RuntimeError, match="Rate limit exceeded"):
            limiter._check("client-1", "my_tool")

    def test_different_clients_are_isolated(self):
        limiter = self._make_limiter(max_calls=1)
        limiter._check("client-1", "tool")
        # client-2 should still have its own fresh window
        limiter._check("client-2", "tool")

    def test_different_tools_are_isolated(self):
        limiter = self._make_limiter(max_calls=1)
        limiter._check("client-1", "tool_a")
        # tool_b should be independent
        limiter._check("client-1", "tool_b")

    def test_reset_clears_history(self):
        limiter = self._make_limiter(max_calls=1)
        limiter._check("client-1", "tool")
        limiter.reset(client_id="client-1")
        # Should allow calls again after reset
        limiter._check("client-1", "tool")

    def test_window_expiry_allows_new_calls(self):
        """Old timestamps outside the window don't count against the limit."""
        limiter = self._make_limiter(max_calls=2, window=1.0)
        limiter._check("client-1", "tool")
        limiter._check("client-1", "tool")
        # Expire the window by backdating timestamps
        key = ("client-1", "tool")
        limiter._history[key] = [t - 2.0 for t in limiter._history[key]]
        # Should allow again now that window has expired
        limiter._check("client-1", "tool")


# ─────────────────────────────────────────────────────────────────────────────
# MetricsMiddleware tests
# ─────────────────────────────────────────────────────────────────────────────

class TestMetricsMiddleware:
    """Tests for the call-counter metrics system."""

    def _install_on_server(self, *tool_names):
        from mcpruntime.server.mcpserver.middleware import MetricsMiddleware
        server = _make_fake_server(*tool_names)
        metrics = MetricsMiddleware()
        metrics.install(server)
        return metrics, server

    @pytest.mark.asyncio
    async def test_call_count_increments(self):
        metrics, server = self._install_on_server("counter_tool")
        tool = server._tool_manager._tools["counter_tool"]
        await tool.run({}, None)
        await tool.run({}, None)
        assert metrics._calls["counter_tool"] == 2

    @pytest.mark.asyncio
    async def test_error_count_increments_on_exception(self):
        metrics, server = self._install_on_server("bad_tool")
        tool = server._tool_manager._tools["bad_tool"]
        tool.run = AsyncMock(side_effect=RuntimeError("oops"))
        metrics.install(server)

        with pytest.raises(RuntimeError):
            await tool.run({}, None)

        assert metrics._errors["bad_tool"] >= 1

    def test_get_report_returns_string(self):
        from mcpruntime.server.mcpserver.middleware import MetricsMiddleware
        metrics = MetricsMiddleware()
        report = metrics.get_report()
        assert "MCPRuntime Metrics Report" in report
        assert "Uptime" in report

    def test_get_json_returns_dict(self):
        from mcpruntime.server.mcpserver.middleware import MetricsMiddleware
        metrics = MetricsMiddleware()
        data = metrics.get_json()
        assert "uptime_seconds" in data
        assert "tools" in data
        assert isinstance(data["tools"], dict)

    def test_reset_clears_all_counters(self):
        from mcpruntime.server.mcpserver.middleware import MetricsMiddleware
        metrics = MetricsMiddleware()
        metrics._calls["tool_a"] = 10
        metrics._errors["tool_a"] = 2
        metrics.reset()
        assert metrics._calls == {}
        assert metrics._errors == {}


# ─────────────────────────────────────────────────────────────────────────────
# MCPRuntimeRegistry tests
# ─────────────────────────────────────────────────────────────────────────────

class TestMCPRuntimeRegistry:
    """Tests for the modular tool registry."""

    def test_tool_decorator_queues_blueprint(self):
        from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry
        reg = MCPRuntimeRegistry("test")

        @reg.tool()
        def my_tool(x: int) -> int:
            return x

        assert len(reg._tools) == 1
        assert reg._tools[0].fn.__name__ == "my_tool"

    def test_resource_decorator_queues_blueprint(self):
        from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry
        reg = MCPRuntimeRegistry("test")

        @reg.resource("mcpruntime://test")
        def my_resource() -> str:
            return "data"

        assert len(reg._resources) == 1
        assert reg._resources[0].uri == "mcpruntime://test"

    def test_mount_calls_add_tool_for_each_blueprint(self):
        from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry
        reg = MCPRuntimeRegistry("test")

        @reg.tool()
        def tool_a(): pass

        @reg.tool()
        def tool_b(): pass

        server = MagicMock()
        server.name = "test-server"
        server._tool_manager = MagicMock()
        server._tool_manager._tools = {}
        server.add_tool = MagicMock()
        server.resource = MagicMock(return_value=lambda fn: fn)
        server.prompt = MagicMock(return_value=lambda fn: fn)

        result = reg.mount(server)

        assert server.add_tool.call_count == 2
        assert result.tools == 2

    def test_mount_result_has_correct_counts(self):
        from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry
        reg = MCPRuntimeRegistry("test")

        @reg.tool()
        def t(): pass

        @reg.resource("mcpruntime://r")
        def r(): pass

        server = MagicMock()
        server.name = "srv"
        server._tool_manager = MagicMock()
        server._tool_manager._tools = {}
        server.add_tool = MagicMock()
        server.resource = MagicMock(return_value=lambda fn: fn)
        server.prompt = MagicMock(return_value=lambda fn: fn)

        result = reg.mount(server)
        assert result.tools == 1
        assert result.resources == 1
        assert result.prompts == 0
        assert result.skipped == 0

    def test_list_tools_returns_names(self):
        from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry
        reg = MCPRuntimeRegistry("test")

        @reg.tool()
        def alpha(): pass

        @reg.tool()
        def beta(): pass

        assert reg.list_tools() == ["alpha", "beta"]

    def test_clear_removes_all_blueprints(self):
        from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry
        reg = MCPRuntimeRegistry("test")

        @reg.tool()
        def t(): pass

        reg.clear()
        assert len(reg) == 0


# ─────────────────────────────────────────────────────────────────────────────
# ToolCache tests
# ─────────────────────────────────────────────────────────────────────────────

class TestToolCache:
    """Tests for TTL-based tool response caching."""

    def _install_cache(self, ttl=60.0, tool_names=("cached_tool",)):
        from mcpruntime.server.mcpserver.tool_cache import ToolCache
        server = _make_fake_server(*tool_names)
        cache = ToolCache(ttl_seconds=ttl)
        cache.install(server, tools=list(tool_names))
        return cache, server

    @pytest.mark.asyncio
    async def test_second_call_hits_cache(self):
        cache, server = self._install_cache()
        tool = server._tool_manager._tools["cached_tool"]

        await tool.run({"x": 1}, None)
        await tool.run({"x": 1}, None)

        # Original run() should only have been called once
        # (the AsyncMock behind the wrapping)
        assert cache._total_hits == 1
        assert cache._total_misses == 1

    @pytest.mark.asyncio
    async def test_different_arguments_are_separate_cache_entries(self):
        cache, server = self._install_cache()
        tool = server._tool_manager._tools["cached_tool"]

        await tool.run({"x": 1}, None)
        await tool.run({"x": 2}, None)  # different args → new entry

        assert cache._total_misses == 2
        assert cache._total_hits == 0

    @pytest.mark.asyncio
    async def test_expired_entry_triggers_new_call(self):
        cache, server = self._install_cache(ttl=0.05)
        tool = server._tool_manager._tools["cached_tool"]

        await tool.run({"x": 1}, None)
        await asyncio.sleep(0.1)  # let TTL expire
        await tool.run({"x": 1}, None)

        assert cache._total_misses == 2

    def test_clear_removes_all_entries(self):
        from mcpruntime.server.mcpserver.tool_cache import ToolCache
        cache = ToolCache()
        cache._store["some_key"] = MagicMock()
        cache.clear()
        assert len(cache._store) == 0

    def test_clear_by_tool_name(self):
        from mcpruntime.server.mcpserver.tool_cache import ToolCache
        cache = ToolCache()
        cache._store["tool_a:abc123"] = MagicMock()
        cache._store["tool_b:def456"] = MagicMock()
        cache.clear(tool_name="tool_a")
        assert "tool_a:abc123" not in cache._store
        assert "tool_b:def456" in cache._store

    def test_stats_returns_expected_keys(self):
        from mcpruntime.server.mcpserver.tool_cache import ToolCache
        cache = ToolCache()
        stats = cache.stats()
        for key in ("total_entries", "active_entries", "total_hits", "total_misses", "hit_rate_pct"):
            assert key in stats


# ─────────────────────────────────────────────────────────────────────────────
# ConnectionPool tests
# ─────────────────────────────────────────────────────────────────────────────

class TestConnectionPool:
    """Tests for the async connection pool."""

    def _make_pool(self, max_size=2, timeout=1.0):
        from mcpruntime.server.mcpserver.connection_pool import ConnectionPool
        counter = {"n": 0}

        def factory():
            counter["n"] += 1
            resource = MagicMock()
            resource.close = MagicMock()
            return resource

        pool = ConnectionPool(factory=factory, max_size=max_size, name="test", timeout=timeout)
        return pool

    @pytest.mark.asyncio
    async def test_open_creates_resources(self):
        pool = self._make_pool(max_size=3)
        await pool.open()
        assert pool._created == 3
        assert pool.available == 3
        await pool.close()

    @pytest.mark.asyncio
    async def test_acquire_returns_resource(self):
        pool = self._make_pool(max_size=2)
        await pool.open()
        async with pool.acquire() as resource:
            assert resource is not None
            assert pool.in_use == 1
        # Resource returned after context exit
        assert pool.in_use == 0
        await pool.close()

    @pytest.mark.asyncio
    async def test_resource_always_returned_on_exception(self):
        pool = self._make_pool(max_size=1)
        await pool.open()
        try:
            async with pool.acquire():
                raise ValueError("tool failed")
        except ValueError:
            pass
        # Resource must be back in the pool
        assert pool.available == 1
        await pool.close()

    @pytest.mark.asyncio
    async def test_exhausted_pool_raises(self):
        from mcpruntime.server.mcpserver.connection_pool import PoolExhaustedError
        pool = self._make_pool(max_size=1, timeout=0.05)
        await pool.open()

        async with pool.acquire():
            # Pool is now empty — second acquire should time out
            with pytest.raises(PoolExhaustedError):
                async with pool.acquire():
                    pass

        await pool.close()

    @pytest.mark.asyncio
    async def test_context_manager_opens_and_closes(self):
        pool = self._make_pool(max_size=2)
        async with pool as p:
            assert p._open is True
        assert p._open is False

    @pytest.mark.asyncio
    async def test_raises_if_not_open(self):
        pool = self._make_pool()
        with pytest.raises(RuntimeError, match="not open"):
            async with pool.acquire():
                pass

    def test_stats_returns_expected_structure(self):
        pool = self._make_pool(max_size=4)
        stats = pool.stats()
        assert stats["name"] == "test"
        assert stats["max_size"] == 4
        assert stats["open"] is False


# ─────────────────────────────────────────────────────────────────────────────
# Uptime formatting helper tests
# ─────────────────────────────────────────────────────────────────────────────

class TestUptimeFormatting:
    """Tests for the internal uptime formatter."""

    def test_seconds_only(self):
        from mcpruntime.server.mcpserver.middleware import _format_uptime
        assert _format_uptime(45) == "45s"

    def test_minutes_and_seconds(self):
        from mcpruntime.server.mcpserver.middleware import _format_uptime
        assert _format_uptime(125) == "2m 5s"

    def test_hours_minutes_seconds(self):
        from mcpruntime.server.mcpserver.middleware import _format_uptime
        assert _format_uptime(3665) == "1h 1m 5s"

    def test_days(self):
        from mcpruntime.server.mcpserver.middleware import _format_uptime
        assert _format_uptime(86400 + 3600 + 60) == "1d 1h 1m"


# ─────────────────────────────────────────────────────────────────────────────
# Cache key generation tests
# ─────────────────────────────────────────────────────────────────────────────

class TestCacheKey:
    """Tests for the cache key generation utility."""

    def test_same_args_produce_same_key(self):
        from mcpruntime.server.mcpserver.tool_cache import _make_cache_key
        k1 = _make_cache_key("tool", {"a": 1, "b": 2})
        k2 = _make_cache_key("tool", {"b": 2, "a": 1})  # different order
        assert k1 == k2

    def test_different_tool_names_produce_different_keys(self):
        from mcpruntime.server.mcpserver.tool_cache import _make_cache_key
        k1 = _make_cache_key("tool_a", {"x": 1})
        k2 = _make_cache_key("tool_b", {"x": 1})
        assert k1 != k2

    def test_different_args_produce_different_keys(self):
        from mcpruntime.server.mcpserver.tool_cache import _make_cache_key
        k1 = _make_cache_key("tool", {"x": 1})
        k2 = _make_cache_key("tool", {"x": 2})
        assert k1 != k2

    def test_key_contains_tool_name_prefix(self):
        from mcpruntime.server.mcpserver.tool_cache import _make_cache_key
        key = _make_cache_key("my_tool", {})
        assert key.startswith("my_tool:")
