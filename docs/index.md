# MCPRuntime

**Production-grade Python runtime for the Model Context Protocol.**

MCPRuntime is a Python SDK for building, deploying, and managing
[Model Context Protocol (MCP)](https://modelcontextprotocol.io) servers.
Write Python functions — MCPRuntime exposes them to any MCP-compatible AI client
with production features already built in.

## Quick Start

```bash
pip install mcpruntime
# or
uv add mcpruntime
```

```python
from mcpruntime.server.mcpserver import MCPServer

server = MCPServer("my-agent")

@server.tool()
def greet(name: str) -> str:
    """Say hello."""
    return f"Hello, {name}!"

server.run()
```

```bash
mcpruntime dev server.py
```

## Features

- **Decorator-first API** — register tools, resources, prompts in one line
- **Lifecycle Hooks** — before/after/error hooks across all tool calls
- **Rate Limiting** — per-client, per-tool sliding-window rate limiting
- **Live Metrics** — call counters, error rates, avg duration
- **Health Endpoints** — `/health`, `/ready`, `/info` for Kubernetes / n8n
- **Module Registry** — split tools across files, compose at startup
- **Tool Cache** — TTL-based per-tool response caching
- **Connection Pool** — async resource pools for databases and HTTP clients
- **OAuth 2.0** — built-in bearer token and full OAuth server support
- **Multi-transport** — stdio, SSE, Streamable HTTP, WebSocket

## Author

Built and maintained by [Hassan Saleem](https://github.com/hassansaleem-aptly).
