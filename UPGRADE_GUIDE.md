# MCPRuntime Upgrade Guide

This document explains the changes made when renaming and upgrading the project
from **NexBridge** to **MCPRuntime**.

---

## Package rename

| Before | After |
|---|---|
| `pip install nexbridge` | `pip install mcpruntime` |
| `from nexbridge.server.mcpserver import MCPServer` | `from mcpruntime.server.mcpserver import MCPServer` |
| `nexbridge dev server.py` | `mcpruntime dev server.py` |
| `nb dev server.py` | `mr dev server.py` |

**All internal logic, APIs, and protocol behaviour are identical.** This is a
package and import rename only. No server or client functionality was removed.

### One-line migration

```bash
# In your project, find and replace:
grep -r "nexbridge" . --include="*.py" -l | xargs sed -i 's/nexbridge/mcpruntime/g'

# Update pyproject.toml / requirements.txt:
sed -i 's/nexbridge/mcpruntime/g' pyproject.toml requirements.txt
```

---

## New features added in MCPRuntime 1.0

### `hooks.py` — named-tool filtering

`HookManager` now supports an `only` parameter to restrict a hook to specific tools:

```python
# Before — hook ran on all tools
@hooks.before_tool()
async def log(tool_name, arguments): ...

# After — hook only runs on sensitive tools
@hooks.before_tool(only=["query_db", "delete_record"])
async def audit_sensitive(tool_name, arguments): ...
```

Also added `lazy=True` mode for registering hooks before all tools exist:

```python
hooks = HookManager(server, lazy=True)
# hooks will auto-reinstall when new tools are added
```

### `middleware.py` — improved metrics and uptime formatting

`MetricsMiddleware.get_report()` now includes average duration per tool:

```
MCPRuntime Metrics Report
Uptime : 1h 23m 45s

Tool                             Calls   Errors   Avg ms
──────────────────────────────────────────────────────────
  get_weather                      142        0    82.3ms
  query_db                          87        2   124.7ms
```

`MetricsMiddleware.get_json()` is new — returns structured data for dashboards.

`RateLimitMiddleware.reset()` is new — clear history per client or per tool.

### `registry.py` — conflict detection and `MountResult`

`mount()` now returns a `MountResult` object:

```python
result = registry.mount(server)
print(result.tools, result.skipped)
```

Duplicate tool names are now detected and logged as warnings instead of
silently overwriting. Pass `allow_override=True` to restore the previous behaviour.

### New: `tool_cache.py`

TTL-based per-tool response caching. See `README.md` for full usage.

```python
cache = ToolCache(ttl_seconds=60)
cache.install(server, tools=["get_weather"])
```

### New: `connection_pool.py`

Async resource pool for tool dependencies (databases, HTTP clients, etc.).
Integrates with MCPServer's lifespan system. See `README.md` for full usage.

```python
db_pool: ConnectionPool[asyncpg.Connection] = ConnectionPool(
    factory=lambda: asyncpg.connect("postgresql://localhost/mydb"),
    max_size=10,
)
```

---

## Environment variable prefix

The settings prefix changed from `MCP_` to `MCP_` (unchanged). No action needed.

---

## CLI changes

The `info` command now also prints the count of tools registered on a running server.
The `list-tools` command output format is unchanged.
