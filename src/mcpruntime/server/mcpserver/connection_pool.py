"""
MCPRuntime Connection Pool — Reusable async resource pool for tool dependencies.

Many tools need shared, expensive resources: database connections, HTTP sessions,
ML model handles, API clients. Without pooling, every tool invocation either
creates a new connection (slow and wasteful) or accesses a global (fragile and
untestable).

MCPRuntime's ConnectionPool gives you a typed, lifecycle-managed pool that
integrates directly with MCPServer's lifespan system.

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>

Usage — database connection pool:
    import asyncpg
    from contextlib import asynccontextmanager
    from mcpruntime.server.mcpserver import MCPServer, Context
    from mcpruntime.server.mcpserver.connection_pool import ConnectionPool

    # Define the pool at module level
    db_pool: ConnectionPool[asyncpg.Connection] = ConnectionPool(
        factory=lambda: asyncpg.connect("postgresql://localhost/mydb"),
        max_size=10,
        name="postgres",
    )

    @asynccontextmanager
    async def lifespan(server: MCPServer):
        async with db_pool:          # opens connections at startup
            yield
        # connections are closed on exit

    server = MCPServer("my-agent", lifespan=lifespan)

    @server.tool()
    async def get_user(user_id: int, ctx: Context) -> dict:
        async with db_pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM users WHERE id = $1", user_id)
            return dict(row)

Usage — HTTP client pool:
    import httpx
    from mcpruntime.server.mcpserver.connection_pool import ConnectionPool

    http_pool: ConnectionPool[httpx.AsyncClient] = ConnectionPool(
        factory=lambda: httpx.AsyncClient(timeout=10.0),
        max_size=5,
        name="http",
    )
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Callable, Generic, TypeVar

from mcpruntime.server.mcpserver.utilities.logging import get_logger

logger = get_logger("server.connection_pool")

T = TypeVar("T")


class PoolExhaustedError(RuntimeError):
    """Raised when all connections are in use and the pool cannot grow."""


class ConnectionPool(Generic[T]):
    """A simple async connection pool for tool dependencies.

    Manages a fixed number of reusable async resources. Compatible with
    MCPServer's lifespan context manager for clean startup and shutdown.

    Type parameter T is the resource type (e.g. asyncpg.Connection, httpx.AsyncClient).

    Args:
        factory:    Async or sync callable that creates one resource instance.
        max_size:   Maximum number of resources to keep in the pool.
        name:       Label for this pool (used in log output and error messages).
        timeout:    Seconds to wait for an available resource before raising
                    PoolExhaustedError. Default is 30.0 seconds.
    """

    def __init__(
        self,
        factory: Callable[[], Any],
        max_size: int = 5,
        name: str = "pool",
        timeout: float = 30.0,
    ) -> None:
        self._factory = factory
        self._max_size = max_size
        self.name = name
        self._timeout = timeout

        # Available (idle) resources
        self._available: asyncio.Queue[T] = asyncio.Queue()
        # How many resources have been created (idle + in-use)
        self._created: int = 0
        self._lock: asyncio.Lock = asyncio.Lock()
        self._open: bool = False

    async def open(self) -> None:
        """Create all pool resources upfront.

        Called automatically when used as an async context manager.
        """
        async with self._lock:
            if self._open:
                return
            logger.info(f"[pool:{self.name}] Opening pool (max_size={self._max_size})")
            for _ in range(self._max_size):
                resource = await self._create_one()
                await self._available.put(resource)
            self._open = True
            logger.info(f"[pool:{self.name}] Ready — {self._max_size} resource(s) created")

    async def close(self) -> None:
        """Close all idle resources.

        Resources currently checked out will be closed when returned to the pool.
        """
        logger.info(f"[pool:{self.name}] Closing pool")
        closed = 0
        while not self._available.empty():
            try:
                resource = self._available.get_nowait()
                await self._close_one(resource)
                closed += 1
            except asyncio.QueueEmpty:
                break
        self._open = False
        self._created = 0
        logger.info(f"[pool:{self.name}] Closed {closed} resource(s)")

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[T]:
        """Check out a resource from the pool.

        Waits up to self._timeout seconds for an available resource.
        Always returns the resource to the pool on exit, even if an error occurs.

        Usage:
            async with pool.acquire() as conn:
                result = await conn.execute(...)
        """
        if not self._open:
            raise RuntimeError(
                f"ConnectionPool '{self.name}' is not open. "
                "Use 'async with pool:' or call pool.open() first."
            )
        try:
            resource = await asyncio.wait_for(
                self._available.get(), timeout=self._timeout
            )
        except asyncio.TimeoutError:
            raise PoolExhaustedError(
                f"ConnectionPool '{self.name}' is exhausted: no resource available "
                f"within {self._timeout:.0f}s. Consider increasing max_size."
            )
        try:
            yield resource
        finally:
            # Always return the resource, regardless of exceptions in the caller
            await self._available.put(resource)

    @property
    def available(self) -> int:
        """Number of resources currently idle in the pool."""
        return self._available.qsize()

    @property
    def in_use(self) -> int:
        """Number of resources currently checked out."""
        return self._created - self._available.qsize()

    def stats(self) -> dict[str, Any]:
        """Return pool statistics as a dict."""
        return {
            "name": self.name,
            "max_size": self._max_size,
            "created": self._created,
            "available": self.available,
            "in_use": self.in_use,
            "open": self._open,
        }

    # ──────────────────────────────────────────────────────────────────────
    # Async context manager support (for lifespan integration)
    # ──────────────────────────────────────────────────────────────────────

    async def __aenter__(self) -> "ConnectionPool[T]":
        await self.open()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    # ──────────────────────────────────────────────────────────────────────
    # Internal helpers
    # ──────────────────────────────────────────────────────────────────────

    async def _create_one(self) -> T:
        """Create a single resource via the factory callable."""
        result = self._factory()
        # Support both async and sync factories
        if asyncio.iscoroutine(result):
            resource: T = await result
        else:
            resource = result  # type: ignore[assignment]
        self._created += 1
        logger.debug(f"[pool:{self.name}] Created resource #{self._created}")
        return resource

    async def _close_one(self, resource: T) -> None:
        """Close a single resource, trying common async/sync close patterns."""
        for method_name in ("aclose", "close", "disconnect", "dispose"):
            method = getattr(resource, method_name, None)
            if method is not None:
                result = method()
                if asyncio.iscoroutine(result):
                    await result
                return
        logger.debug(f"[pool:{self.name}] Resource has no close() method — skipping")

    def __repr__(self) -> str:
        return (
            f"ConnectionPool(name={self.name!r}, max_size={self._max_size}, "
            f"available={self.available}, in_use={self.in_use}, open={self._open})"
        )
