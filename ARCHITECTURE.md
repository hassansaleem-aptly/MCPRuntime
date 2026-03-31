# MCPRuntime — Architecture Guide

This document explains how MCPRuntime is structured, how its layers relate to each
other, and where to find the code for each concern.

---

## Layer Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Your Application                            │
│  server.py, tools/, resources/                                      │
└────────────────────────────┬────────────────────────────────────────┘
                             │ uses
┌────────────────────────────▼────────────────────────────────────────┐
│                     MCPServer (high-level API)                      │
│  @server.tool()  @server.resource()  @server.prompt()              │
│  src/mcpruntime/server/mcpserver/server.py                          │
├─────────────────────────────────────────────────────────────────────┤
│                  Production Feature Layer                           │
│  hooks.py          — before/after/error lifecycle hooks             │
│  middleware.py     — timing, rate limiting, metrics                 │
│  health.py         — /health /ready /info HTTP endpoints            │
│  registry.py       — modular tool composition across files          │
│  tool_cache.py     — TTL-based per-tool response caching            │
│  connection_pool.py — typed async resource pools (DB, HTTP, etc.)  │
├─────────────────────────────────────────────────────────────────────┤
│                  Low-Level MCP Protocol Layer                       │
│  src/mcpruntime/server/lowlevel/server.py                           │
│  src/mcpruntime/shared/session.py                                   │
│  src/mcpruntime/types/jsonrpc.py                                    │
├─────────────────────────────────────────────────────────────────────┤
│                  Transport Layer                                     │
│  stdio.py           — Claude Desktop, MCP Inspector                 │
│  streamable_http.py — n8n, web clients, microservices               │
│  sse.py             — legacy HTTP + SSE                             │
│  websocket.py       — WebSocket transport                           │
├─────────────────────────────────────────────────────────────────────┤
│                  Auth Layer                                         │
│  server/auth/       — OAuth 2.0 server + Bearer token middleware    │
│  client/auth/       — OAuth 2.0 client + client credentials flow    │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Directory Structure

```
src/mcpruntime/
├── __init__.py                  # Version, author, public API surface
├── server/
│   ├── mcpserver/
│   │   ├── server.py            # MCPServer class — decorator API, transport glue
│   │   ├── context.py           # Context object passed to async tools
│   │   ├── hooks.py             # HookManager — lifecycle hook registration
│   │   ├── middleware.py        # Timing, rate limiting, metrics middleware
│   │   ├── health.py            # Health check HTTP route helpers
│   │   ├── registry.py          # MCPRuntimeRegistry — modular composition
│   │   ├── tool_cache.py        # ToolCache — TTL response caching
│   │   ├── connection_pool.py   # ConnectionPool — async resource pooling
│   │   ├── exceptions.py        # MCPServerError hierarchy
│   │   ├── tools/
│   │   │   ├── base.py          # Tool data class
│   │   │   └── tool_manager.py  # Tool registration + dispatch
│   │   ├── resources/
│   │   │   ├── base.py          # Resource base class
│   │   │   ├── resource_manager.py
│   │   │   └── templates.py     # URI template resources
│   │   ├── prompts/
│   │   │   ├── base.py
│   │   │   └── manager.py
│   │   └── utilities/
│   │       ├── func_metadata.py  # Introspect Python functions → MCP schemas
│   │       ├── logging.py
│   │       └── types.py          # Image, Audio content helpers
│   ├── lowlevel/
│   │   └── server.py             # JSON-RPC dispatch, capability negotiation
│   ├── auth/
│   │   ├── handlers/             # /authorize, /token, /register, /revoke
│   │   ├── middleware/           # Bearer auth, client auth, auth context
│   │   ├── provider.py           # OAuthAuthorizationServerProvider ABC
│   │   └── settings.py           # AuthSettings (env-configurable)
│   ├── stdio.py                  # stdio transport
│   ├── sse.py                    # SSE transport
│   ├── streamable_http.py        # Streamable HTTP transport
│   ├── websocket.py              # WebSocket transport
│   └── models.py                 # Server-side MCP message models
├── client/
│   ├── client.py                 # High-level Client class
│   ├── session.py                # ClientSession (JSON-RPC over transport)
│   ├── session_group.py          # Multi-server session management
│   ├── auth/
│   │   ├── oauth2.py             # OAuth 2.0 client implementation
│   │   └── extensions/
│   │       └── client_credentials.py  # Machine-to-machine auth
│   └── experimental/
│       └── tasks.py              # Long-running async task client support
├── shared/
│   ├── session.py                # Base JSON-RPC session (client + server)
│   ├── message.py                # MCP message serialization
│   ├── exceptions.py             # MCPError base + protocol errors
│   ├── auth.py                   # Shared OAuth types
│   └── experimental/
│       └── tasks/                # Long-running task protocol (experimental)
├── types/
│   ├── _types.py                 # All MCP protocol types (Pydantic models)
│   └── jsonrpc.py                # JSON-RPC 2.0 envelope types
├── cli/
│   ├── cli.py                    # typer CLI — dev, run, install, list-tools
│   └── claude.py                 # Claude Desktop config integration
└── os/
    ├── posix/utilities.py        # POSIX-specific subprocess helpers
    └── win32/utilities.py        # Windows-specific subprocess helpers
```

---

## Data Flow — Tool Invocation

```
MCP Client
  │
  │  JSON-RPC:  {"method": "tools/call", "params": {"name": "get_weather", ...}}
  ▼
Transport Layer (stdio / streamable-http / sse / websocket)
  │
  ▼
LowLevelServer.handle_message()
  │
  ▼
MCPServer._call_tool()
  │
  ├── Auth middleware check (if OAuth enabled)
  │
  ├── ToolCache.check(tool_name, arguments)  ← return early on cache hit
  │
  ├── RateLimitMiddleware._check(client_id, tool_name)
  │
  ├── HookManager: run before_tool hooks
  │
  ├── Tool.run(arguments, context)           ← your Python function
  │
  ├── HookManager: run after_tool hooks
  │
  ├── MetricsMiddleware: increment counters
  │
  └── RequestTimingMiddleware: log duration
  │
  ▼
Transport Layer: write JSON-RPC response
  │
  ▼
MCP Client receives result
```

---

## Key Design Decisions

**Why monkey-patch tool.run() instead of wrapping at the MCPServer level?**

Patching at the `Tool.run()` level means hooks/middleware compose cleanly
with each other and with the tool manager's argument validation. It also
means the feature works the same way regardless of which transport is used.
The trade-off is that tools must be registered before installing middleware
and hooks — document this requirement clearly.

**Why in-memory rate limiting / caching instead of Redis?**

Redis adds an operational dependency. For single-instance deployments
(the common case for MCP servers) in-memory is faster, simpler, and has
zero setup cost. If you need distributed rate limiting across instances,
replace `RateLimitMiddleware._history` with a Redis-backed store — the
public API stays the same.

**Why a module-level `registry` singleton?**

The global `registry` instance allows tool modules to be written as plain
Python files with decorator syntax, with no imports of the server object.
This keeps tool modules portable and testable in isolation.

---

## Adding a New Feature

The pattern for all production features is the same:

1. Create `src/mcpruntime/server/mcpserver/<feature>.py`
2. Write a class or function with a clean public API and docstring
3. Export it from `src/mcpruntime/server/mcpserver/__init__.py`
4. Add usage examples to `examples/`
5. Add tests under `tests/server/mcpserver/`
6. Document it in `README.md`
