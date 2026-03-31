"""
MCPRuntime Tool Cache — Per-tool response caching for MCPServer.

Many AI agent tools fetch data that does not change frequently: weather reports,
exchange rates, database lookups, static config, external API calls. Without
caching, every LLM invocation triggers a fresh network or compute call, adding
latency and cost.

MCPRuntime's ToolCache wraps individual tool functions with a TTL-based
in-memory cache. Results are keyed by (tool_name, sorted_arguments) so the
same inputs always hit the same cache entry.

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>

Usage:
    from mcpruntime.server.mcpserver import MCPServer
    from mcpruntime.server.mcpserver.tool_cache import ToolCache

    server = MCPServer("my-agent")
    cache = ToolCache(ttl_seconds=60)

    # Cache a specific tool
    cache.install(server, tools=["get_weather", "exchange_rate"])

    # Or cache all tools
    cache.install(server)

    # Inspect the cache
    print(cache.stats())

    # Clear the cache (e.g. when data is known to have changed)
    cache.clear()
    cache.clear(tool_name="get_weather")
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from mcpruntime.server.mcpserver.utilities.logging import get_logger

logger = get_logger("server.tool_cache")


class _CacheEntry:
    """A single cached result with its expiry timestamp."""
    __slots__ = ("value", "expires_at", "hits")

    def __init__(self, value: Any, expires_at: float) -> None:
        self.value = value
        self.expires_at = expires_at
        self.hits: int = 0

    def is_expired(self) -> bool:
        return time.monotonic() > self.expires_at


class ToolCache:
    """TTL-based in-memory cache for MCPServer tool responses.

    Works by patching the tool's run() method to check a cache keyed on the
    call arguments. Expired entries are lazily evicted on access.

    Args:
        ttl_seconds:  How long to keep each cache entry. Default: 60 seconds.
        max_entries:  Maximum cache entries before the oldest are evicted.
                      Default: 1000. Set to 0 for unlimited.

    Usage:
        cache = ToolCache(ttl_seconds=300)
        cache.install(server, tools=["get_weather"])
    """

    def __init__(self, ttl_seconds: float = 60.0, max_entries: int = 1000) -> None:
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        # { cache_key: _CacheEntry }
        self._store: dict[str, _CacheEntry] = {}
        self._total_hits: int = 0
        self._total_misses: int = 0

    def install(
        self, server: Any, *, tools: list[str] | None = None
    ) -> None:
        """Wrap tool(s) on *server* with caching.

        Args:
            server: An MCPServer instance.
            tools:  If provided, only wrap these tool names. Otherwise wrap all.
        """
        tool_manager = server._tool_manager
        patched = 0

        for tool in tool_manager._tools.values():
            if tools is not None and tool.name not in tools:
                continue

            original_run = tool.run

            async def _cached_run(
                arguments: dict[str, Any],
                context: Any,
                convert_result: bool = False,
                _orig=original_run,
                _name=tool.name,
                _self=self,
            ) -> Any:
                cache_key = _make_cache_key(_name, arguments)
                entry = _self._store.get(cache_key)

                if entry is not None and not entry.is_expired():
                    # Cache hit — return stored result
                    entry.hits += 1
                    _self._total_hits += 1
                    logger.debug(f"[cache] HIT  {_name} (key={cache_key[:12]}…)")
                    return entry.value

                # Cache miss — call the real tool
                _self._total_misses += 1
                logger.debug(f"[cache] MISS {_name} (key={cache_key[:12]}…)")
                result = await _orig(arguments, context, convert_result)

                # Store the result
                expires_at = time.monotonic() + _self._ttl
                _self._store[cache_key] = _CacheEntry(result, expires_at)
                _self._maybe_evict()
                return result

            tool.run = _cached_run  # type: ignore[method-assign]
            patched += 1
            logger.info(
                f"[cache] Installed cache on tool '{tool.name}' "
                f"(TTL={self._ttl:.0f}s)"
            )

        logger.info(f"[cache] ToolCache installed on {patched} tool(s)")

    def clear(self, *, tool_name: str | None = None) -> int:
        """Evict cache entries.

        Args:
            tool_name: If provided, only evict entries for this tool.
                       Otherwise clear the entire cache.

        Returns:
            Number of entries removed.
        """
        if tool_name is not None:
            prefix = f"{tool_name}:"
            keys = [k for k in self._store if k.startswith(prefix)]
        else:
            keys = list(self._store.keys())

        for k in keys:
            del self._store[k]
        logger.info(f"[cache] Cleared {len(keys)} entr(ies)")
        return len(keys)

    def stats(self) -> dict[str, Any]:
        """Return cache statistics as a dict."""
        now = time.monotonic()
        active = sum(1 for e in self._store.values() if not e.is_expired())
        expired = len(self._store) - active
        hit_rate = (
            self._total_hits / (self._total_hits + self._total_misses)
            if (self._total_hits + self._total_misses) > 0
            else 0.0
        )
        return {
            "total_entries": len(self._store),
            "active_entries": active,
            "expired_entries": expired,
            "total_hits": self._total_hits,
            "total_misses": self._total_misses,
            "hit_rate_pct": round(hit_rate * 100, 1),
            "ttl_seconds": self._ttl,
            "max_entries": self._max_entries,
        }

    def _maybe_evict(self) -> None:
        """Evict expired entries; if still over max_entries, drop oldest."""
        # First pass: remove expired entries (lazy eviction)
        expired_keys = [
            k for k, e in self._store.items() if e.is_expired()
        ]
        for k in expired_keys:
            del self._store[k]

        # Second pass: if still over capacity, evict oldest entries
        if self._max_entries and len(self._store) > self._max_entries:
            # Sort by expiry ascending (oldest first)
            sorted_keys = sorted(
                self._store.keys(),
                key=lambda k: self._store[k].expires_at,
            )
            evict_count = len(self._store) - self._max_entries
            for k in sorted_keys[:evict_count]:
                del self._store[k]
            logger.debug(f"[cache] Evicted {evict_count} entr(ies) due to capacity limit")


def _make_cache_key(tool_name: str, arguments: dict[str, Any]) -> str:
    """Create a stable, collision-resistant cache key.

    Arguments are sorted before hashing so that argument order does not
    affect cache behaviour.
    """
    try:
        payload = json.dumps(
            {"tool": tool_name, "args": arguments},
            sort_keys=True,
            default=str,  # fall back to str() for non-JSON-serialisable types
        )
    except (TypeError, ValueError):
        # Absolute fallback: use repr (less stable across runs but always works)
        payload = f"{tool_name}:{sorted(arguments.items())!r}"
    return f"{tool_name}:{hashlib.sha256(payload.encode()).hexdigest()}"
