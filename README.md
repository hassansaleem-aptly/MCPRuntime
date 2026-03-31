# MCPRuntime

<div align="center">

**Production-grade Python runtime for the Model Context Protocol**

[![PyPI](https://img.shields.io/pypi/v/mcpruntime.svg)](https://pypi.org/project/mcpruntime/)
[![Python](https://img.shields.io/pypi/pyversions/mcpruntime.svg)](https://python.org)
[![MIT License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Author](https://img.shields.io/badge/author-Hassan%20Saleem-blue.svg)](https://github.com/hassansaleem-aptly)

*Built and maintained by [Hassan Saleem](https://github.com/hassansaleem-aptly)*

</div>

---

## What is MCPRuntime?

**MCPRuntime** is a production-grade Python SDK for building, deploying, and managing
[Model Context Protocol (MCP)](https://modelcontextprotocol.io) servers — the open standard
that connects AI agents (Claude, GPT-4, and others) to real-world tools and data.

You write Python functions. MCPRuntime exposes them to any MCP-compatible AI client in seconds,
with production-level features already built in: lifecycle hooks, rate limiting, live metrics,
health endpoints, and a modular registry system.

**Who is this for?**

- **AI engineers** building tool-augmented LLM agents
- **Backend developers** integrating Python services with n8n, Claude Desktop, or custom AI clients
- **Platform teams** needing an observable, production-ready MCP runtime for microservice stacks

---

## Features

| Feature | Description |
|---|---|
| 🔧 **Decorator-first API** | Register tools, resources, and prompts with a single `@server.tool()` call |
| 🪝 **Lifecycle Hooks** | Run code before/after every tool call — no boilerplate in your business logic |
| 🚦 **Rate Limiting** | Per-client, per-tool sliding-window rate limiting out of the box |
| 📊 **Live Metrics** | Call counters, error rates, and uptime — queryable as an MCP resource |
| ❤️ **Health Endpoints** | `/health`, `/ready`, `/info` — drop-in for Kubernetes probes and load balancers |
| 🗂️ **Module Registry** | Split tools across files; compose them onto one server at startup |
| 🔐 **OAuth 2.0 Auth** | Built-in Bearer token authentication and full OAuth 2.0 server support |
| 📡 **Multi-transport** | stdio, SSE, Streamable HTTP, WebSocket — switch with one argument |
| 🧩 **Structured Outputs** | Return typed Pydantic models; clients receive validated, schema-enforced JSON |
| 🔄 **Async-first** | Built on `anyio`; everything is non-blocking by default |
| ✅ **Type-safe** | Full `pyright` strict support; `py.typed` marker included |

---

## Installation

```bash
pip install mcpruntime
# or with uv (recommended)
uv add mcpruntime

# With CLI tools
pip install "mcpruntime[cli]"

# With WebSocket support
pip install "mcpruntime[cli,ws]"
```

---

## Quick Start

```python
# server.py
from mcpruntime.server.mcpserver import MCPServer

server = MCPServer("my-agent", instructions="A helpful automation agent")

@server.tool()
def add(a: int, b: int) -> int:
    """Add two numbers together."""
    return a + b

@server.tool()
def greet(name: str, formal: bool = False) -> str:
    """Generate a greeting."""
    return f"Good day, {name}." if formal else f"Hey {name}!"

@server.resource("mcpruntime://config")
def get_config() -> str:
    """Return current server configuration."""
    return '{"version": "1.0", "env": "production"}'

if __name__ == "__main__":
    server.run()
```

```bash
mcpruntime dev server.py       # Launch with MCP Inspector
mcpruntime run server.py       # Run via stdio
mcpruntime list-tools server.py
```

---

## Production Features

### Lifecycle Hooks

Run code before/after every tool call — no changes to your tool functions:

```python
from mcpruntime.server.mcpserver import MCPServer, HookManager

server = MCPServer("my-agent")
hooks = HookManager(server)

@hooks.before_tool()
async def audit(tool_name: str, arguments: dict) -> None:
    print(f"→ {tool_name}({arguments})")

@hooks.after_tool()
async def log_result(tool_name: str, result, duration_ms: float) -> None:
    print(f"← {tool_name} returned in {duration_ms:.1f}ms")

@hooks.on_error()
async def alert(tool_name: str, error: Exception) -> None:
    print(f"✗ {tool_name} raised: {error}")
```

### Rate Limiting

Protect your tools from abuse with per-client, per-tool rate limits:

```python
from mcpruntime.server.mcpserver import MCPServer, RateLimitMiddleware

server = MCPServer("my-agent")
limiter = RateLimitMiddleware(max_calls=10, window_seconds=60)
limiter.install(server)
```

### Live Metrics

Track call counts and error rates; expose them as an MCP resource:

```python
from mcpruntime.server.mcpserver import MCPServer, MetricsMiddleware

server = MCPServer("my-agent")
metrics = MetricsMiddleware()
metrics.install(server)

@server.resource("mcpruntime://metrics")
def show_metrics() -> str:
    return metrics.get_report()
```

The report looks like:

```
MCPRuntime Metrics Report
Uptime : 3842s

Tool                             Calls   Errors
──────────────────────────────────────────────
  add                              142        0
  greet                             87        2
  query_db                          31        1
```

### Health Endpoints

Add `/health`, `/ready`, and `/info` to any HTTP server with one call:

```python
from mcpruntime.server.mcpserver import MCPServer
from mcpruntime.server.mcpserver.health import install_health_routes

server = MCPServer("my-agent")
install_health_routes(server)
server.run(transport="streamable-http", port=8000)
```

```
GET /health  →  {"status": "ok", "uptime_seconds": 42.1, "sdk": "mcpruntime"}
GET /ready   →  {"status": "ready"}
GET /info    →  {"sdk": "mcpruntime", "version": "1.0.0", "server_name": "my-agent"}
```

### Module Registry

Split tools across files, compose them at startup:

```python
# tools/search.py
from mcpruntime.server.mcpserver.registry import registry

@registry.tool()
def web_search(query: str) -> str:
    """Search the web."""
    ...

# tools/database.py
from mcpruntime.server.mcpserver.registry import registry

@registry.tool()
def query_db(sql: str) -> str:
    """Run a read-only SQL query."""
    ...

# server.py
from mcpruntime.server.mcpserver import MCPServer
from mcpruntime.server.mcpserver.registry import registry
import tools.search, tools.database

server = MCPServer("my-agent")
registry.mount(server)   # registers all tools from both modules
server.run()
```

### Structured Outputs

Return Pydantic models — clients receive validated, schema-enforced JSON:

```python
from pydantic import BaseModel

class WeatherResult(BaseModel):
    city: str
    temperature_c: float
    condition: str

@server.tool()
def get_weather(city: str) -> WeatherResult:
    """Get current weather for a city."""
    return WeatherResult(city=city, temperature_c=22.5, condition="sunny")
```

### Context — Logging and Progress

```python
from mcpruntime.server.mcpserver import MCPServer, Context

server = MCPServer("my-agent")

@server.tool()
async def process_data(path: str, ctx: Context) -> str:
    await ctx.info(f"Processing: {path}")
    await ctx.report_progress(0, 100)
    # ... work ...
    await ctx.report_progress(100, 100)
    return "done"
```

---

## Transports

```python
# stdio (default — Claude Desktop, MCP clients)
server.run()

# Streamable HTTP (n8n, web clients, microservices)
server.run(transport="streamable-http", host="0.0.0.0", port=8000)

# SSE (legacy HTTP transport)
server.run(transport="sse", port=8000)
```

---

## CLI Reference

MCPRuntime ships two CLI aliases: `mcpruntime` (full) and `mr` (short form).

| Command | Description |
|---|---|
| `mcpruntime info` | Show SDK version, Python, platform info |
| `mcpruntime version` | Show version string |
| `mcpruntime dev server.py` | Run with MCP Inspector |
| `mcpruntime run server.py` | Run directly (stdio / sse / streamable-http) |
| `mcpruntime install server.py` | Install into Claude Desktop config |
| `mcpruntime list-tools server.py` | Print all registered tools |

```bash
# Run on HTTP with custom port
mcpruntime run server.py --transport streamable-http --port 9000

# Dev mode with extra packages
mcpruntime dev server.py --with httpx --with pandas

# Set env vars inline
mcpruntime run server.py --env API_KEY=abc --env DEBUG=1

# Load a .env file
mcpruntime run server.py --env-file .env.production

# Specify which object to use
mcpruntime run server.py:my_server
```

---

## n8n Integration

1. Install MCPRuntime: `pip install "mcpruntime[cli]"`
2. Write your server: `server.py`
3. Run it: `mcpruntime run server.py --transport streamable-http --port 8000`
4. In n8n, add an **MCP Client** node pointing to `http://your-server:8000/mcp`

Your Python tools are now callable from any n8n workflow.

---

## Real-World Use Cases

- **AI Agent Tooling** — Give Claude or GPT-4 access to your internal APIs, databases, or file systems
- **n8n Automation** — Expose Python logic as HTTP-callable tools in n8n workflows
- **Internal Developer Platforms** — Build a shared tool registry your whole team's AI agents can call
- **Microservice Sidecars** — Add an MCP-compatible tool layer to any existing Python service

---

## Requirements

- Python 3.10+
- Works on Linux, macOS, Windows

---

## Project Structure

```
src/mcpruntime/
├── server/
│   ├── mcpserver/
│   │   ├── server.py        # MCPServer — main high-level API
│   │   ├── hooks.py         # Lifecycle hook manager
│   │   ├── middleware.py    # Rate limiting, timing, metrics
│   │   ├── health.py        # Health check HTTP routes
│   │   ├── registry.py      # Modular tool registry
│   │   ├── tools/           # Tool registration + management
│   │   ├── resources/       # Resource registration + templates
│   │   ├── prompts/         # Prompt registration
│   │   ├── auth/            # OAuth 2.0 authentication
│   │   └── utilities/       # Logging, type helpers
│   ├── lowlevel/            # Low-level MCP protocol server
│   └── auth/                # Bearer token + OAuth middleware
├── client/                  # MCP client implementation
├── shared/                  # Protocol types, session, transport
├── types/                   # MCP type definitions (JSON-RPC, etc.)
├── cli/                     # typer-based CLI
└── os/                      # Platform utilities (POSIX / Win32)
```

---

## Author

**Hassan Saleem**
GitHub: [@hassansaleem-aptly](https://github.com/hassansaleem-aptly)
Repository: [hassansaleem-aptly/mcpruntime](https://github.com/hassansaleem-aptly/mcpruntime)

---

## License

MIT License — Copyright (c) 2026 Hassan Saleem
