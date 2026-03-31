# Installation

## Requirements

- Python 3.10 or higher
- Works on Linux, macOS, Windows

## Install

```bash
# Minimal install
pip install mcpruntime

# With uv (recommended)
uv add mcpruntime

# With CLI tools (mcpruntime dev / run / install)
pip install "mcpruntime[cli]"

# With WebSocket transport support
pip install "mcpruntime[cli,ws]"

# All extras
pip install "mcpruntime[cli,ws,rich]"
```

## Verify

```bash
mcpruntime info
```

## CLI aliases

MCPRuntime ships two CLI commands:

| Command | Description |
|---|---|
| `mcpruntime` | Full CLI name |
| `mr` | Short alias |

Both are identical. Use whichever you prefer.
