"""
MCPRuntime CLI — Command-line tools for development, running, and managing
MCP servers built with the MCPRuntime SDK.

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>
Repository: https://github.com/hassansaleem-aptly/mcpruntime

Commands:
    mcpruntime info       Show SDK info, environment, and author details
    mcpruntime version    Show version
    mcpruntime dev        Run a server in development mode with MCP Inspector
    mcpruntime run        Run a server directly
    mcpruntime install    Install a server into Claude Desktop config

Aliases:
    nb  →  mcpruntime   (short form, registered in pyproject.toml)
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import platform
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any

from mcpruntime.server import MCPServer
from mcpruntime.server import Server as LowLevelServer

try:
    import typer
except ImportError:  # pragma: no cover
    print("Error: typer is required. Install with 'pip install mcpruntime[cli]'")
    sys.exit(1)

try:
    from mcpruntime.cli import claude
    from mcpruntime.server.mcpserver.utilities.logging import get_logger
except ImportError:  # pragma: no cover
    print("Error: mcpruntime.server is not installed or not in PYTHONPATH")
    sys.exit(1)

try:
    import dotenv
except ImportError:  # pragma: no cover
    dotenv = None

logger = get_logger("cli")

app = typer.Typer(
    name="mcpruntime",
    help=(
        "MCPRuntime — Modern MCP SDK for n8n, AI agents & workflow automation.\n\n"
        "Built by Hassan Saleem · https://github.com/hassansaleem-aptly/mcpruntime"
    ),
    add_completion=True,
    no_args_is_help=True,
    rich_markup_mode="rich",
    pretty_exceptions_enable=True,
    pretty_exceptions_short=True,
)

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_npx_command() -> str | None:
    """Return the correct npx executable name for the current platform."""
    if sys.platform == "win32":
        for cmd in ["npx.cmd", "npx.exe", "npx"]:
            try:
                subprocess.run([cmd, "--version"], check=True, capture_output=True, shell=True)
                return cmd
            except (subprocess.CalledProcessError, FileNotFoundError):
                continue
        return None
    return "npx"


def _parse_env_var(env_var: str) -> tuple[str, str]:  # pragma: no cover
    """Parse an environment variable string in format KEY=VALUE."""
    if "=" not in env_var:
        logger.error(f"Invalid env var format: '{env_var}'. Expected KEY=VALUE.")
        sys.exit(1)
    key, value = env_var.split("=", 1)
    return key.strip(), value.strip()


def _build_uv_command(
    file_spec: str,
    with_editable: Path | None = None,
    with_packages: list[str] | None = None,
) -> list[str]:
    """Build the uv run command that launches a MCPRuntime server through mcpruntime run."""
    cmd = ["uv", "run", "--with", "mcpruntime"]

    if with_editable:
        cmd.extend(["--with-editable", str(with_editable)])

    if with_packages:
        for pkg in with_packages:
            if pkg:
                cmd.extend(["--with", pkg])

    cmd.extend(["mcpruntime", "run", file_spec])
    return cmd


def _parse_file_path(file_spec: str) -> tuple[Path, str | None]:
    """Parse a file path with optional object name (e.g. server.py:app)."""
    if ":" in file_spec:
        file_path_str, server_object = file_spec.rsplit(":", 1)
        return Path(file_path_str), server_object
    return Path(file_spec), None


def _import_server(file: Path, server_object: str | None = None) -> Any:  # pragma: no cover
    """Dynamically import an MCPServer or Server instance from a Python file."""
    if not file.exists():
        logger.error(f"File not found: {file}")
        sys.exit(1)

    spec = importlib.util.spec_from_file_location("_mcpruntime_server_module", file)
    if spec is None or spec.loader is None:
        logger.error(f"Cannot load module from: {file}")
        sys.exit(1)

    module = importlib.util.module_from_spec(spec)
    sys.modules["_mcpruntime_server_module"] = module

    try:
        spec.loader.exec_module(module)  # type: ignore[union-attr]
    except Exception as e:
        logger.error(f"Failed to load {file}: {e}")
        sys.exit(1)

    def _check(obj: Any, name: str) -> bool:
        return isinstance(obj, MCPServer | LowLevelServer)

    if server_object:
        obj = getattr(module, server_object, None)
        if obj is None:
            logger.error(f"Object '{server_object}' not found in {file}")
            sys.exit(1)
        if not _check(obj, server_object):
            logger.error(f"'{server_object}' is not a MCPRuntime MCPServer or Server instance")
            sys.exit(1)
        return obj

    # Auto-detect: look for MCPServer first, then Server
    for attr_name in dir(module):
        obj = getattr(module, attr_name)
        if isinstance(obj, MCPServer | LowLevelServer):
            return obj

    logger.error(
        f"No MCPServer or Server instance found in {file}.\n"
        "  Tip: Explicitly specify the object: mcpruntime run server.py:my_server"
    )
    sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# Commands
# ─────────────────────────────────────────────────────────────────────────────

@app.command()
def version() -> None:  # pragma: no cover
    """Show the MCPRuntime SDK version."""
    try:
        ver = importlib.metadata.version("mcpruntime")
    except importlib.metadata.PackageNotFoundError:
        ver = "unknown (not installed as a package)"

    typer.echo(f"MCPRuntime v{ver}")
    typer.echo(f"Author : Hassan Saleem · https://github.com/hassansaleem-aptly")
    typer.echo(f"Repo   : https://github.com/hassansaleem-aptly/mcpruntime")


@app.command()
def info() -> None:  # pragma: no cover
    """Show full SDK, environment, and author details."""
    try:
        ver = importlib.metadata.version("mcpruntime")
    except importlib.metadata.PackageNotFoundError:
        ver = "unknown"

    sep = "─" * 52
    typer.echo(sep)
    typer.echo("  MCPRuntime SDK")
    typer.echo(sep)
    typer.echo(f"  Version    : {ver}")
    typer.echo(f"  Python     : {sys.version.split()[0]}")
    typer.echo(f"  Platform   : {platform.system()} {platform.release()} ({platform.machine()})")
    typer.echo(f"  Author     : Hassan Saleem")
    typer.echo(f"  GitHub     : https://github.com/hassansaleem-aptly")
    typer.echo(f"  Repo       : https://github.com/hassansaleem-aptly/mcpruntime")
    typer.echo(f"  License    : MIT")
    typer.echo(f"  Use case   : n8n · AI agents · MCP automation")
    typer.echo(sep)
    typer.echo(f"  Commands   : mcpruntime dev | run | install | info | version")
    typer.echo(f"  Short form : nb dev | nb run | nb info")
    typer.echo(sep)


@app.command()
def dev(
    file_spec: str = typer.Argument(
        ...,
        help="Python file to run, optionally with object name: server.py or server.py:app",
    ),
    with_editable: Annotated[
        Path | None,
        typer.Option("--with-editable", "-e", help="Install this directory as editable before running"),
    ] = None,
    with_packages: Annotated[
        list[str],
        typer.Option("--with", "-w", help="Additional packages to install before running"),
    ] = [],
    env_vars: Annotated[
        list[str],
        typer.Option("--env", help="Environment variables to set (KEY=VALUE)"),
    ] = [],
    env_file: Annotated[
        Path | None,
        typer.Option("--env-file", help=".env file to load"),
    ] = None,
    inspector_version: Annotated[
        str,
        typer.Option("--inspector-version", help="MCP Inspector version to use"),
    ] = "latest",
    port: Annotated[
        int | None,
        typer.Option("--port", "-p", help="Port for the inspector UI"),
    ] = None,
) -> None:  # pragma: no cover
    """
    Run a MCPRuntime server in [bold]development mode[/bold] with live MCP Inspector.

    Examples:
      mcpruntime dev server.py
      mcpruntime dev server.py:my_server --with httpx
      nb dev server.py --env API_KEY=abc123
    """
    if env_file:
        if dotenv:
            dotenv.load_dotenv(env_file)
            logger.info(f"Loaded env file: {env_file}")
        else:
            logger.warning("python-dotenv is not installed; --env-file ignored")

    env = os.environ.copy()
    for ev in env_vars:
        k, v = _parse_env_var(ev)
        env[k] = v

    npx = _get_npx_command()
    if npx is None:
        logger.error("npx is not installed. Install Node.js from https://nodejs.org/")
        sys.exit(1)

    server_cmd = _build_uv_command(file_spec, with_editable, with_packages)

    inspector_pkg = (
        f"@hassansaleem-aptly/mcpruntime-inspector@{inspector_version}"
        if inspector_version != "latest"
        else "@hassansaleem-aptly/mcpruntime-inspector"
    )

    cmd = [npx, "--yes", inspector_pkg, *server_cmd]
    if port:
        cmd.extend(["--port", str(port)])

    typer.echo(f"[mcpruntime dev] Starting inspector for: {file_spec}")
    subprocess.run(cmd, env=env)


@app.command()
def run(
    file_spec: str = typer.Argument(
        ...,
        help="Python file to run, optionally with object name: server.py or server.py:my_server",
    ),
    transport: Annotated[
        str,
        typer.Option("--transport", "-t", help="Transport: stdio | sse | streamable-http"),
    ] = "stdio",
    host: Annotated[
        str,
        typer.Option("--host", help="Host for HTTP transports"),
    ] = "0.0.0.0",
    port: Annotated[
        int,
        typer.Option("--port", "-p", help="Port for HTTP transports"),
    ] = 8000,
    env_vars: Annotated[
        list[str],
        typer.Option("--env", help="Environment variables (KEY=VALUE)"),
    ] = [],
    env_file: Annotated[
        Path | None,
        typer.Option("--env-file", help=".env file to load"),
    ] = None,
    reload: Annotated[
        bool,
        typer.Option("--reload", help="Enable auto-reload on file changes (HTTP transports only)"),
    ] = False,
    log_level: Annotated[
        str,
        typer.Option("--log-level", help="Logging level: DEBUG | INFO | WARNING | ERROR"),
    ] = "INFO",
) -> None:  # pragma: no cover
    """
    Run a MCPRuntime server directly.

    Examples:
      mcpruntime run server.py
      mcpruntime run server.py --transport sse --port 9000
      nb run server.py:my_server --log-level DEBUG
    """
    if env_file:
        if dotenv:
            dotenv.load_dotenv(env_file)
        else:
            logger.warning("python-dotenv is not installed; --env-file ignored")

    for ev in env_vars:
        k, v = _parse_env_var(ev)
        os.environ[k] = v

    from mcpruntime.server.mcpserver.utilities.logging import configure_logging
    configure_logging(log_level.upper())  # type: ignore[arg-type]

    file, obj_name = _parse_file_path(file_spec)
    server = _import_server(file, obj_name)

    typer.echo(f"[mcpruntime run] Starting '{server.name}' via {transport} transport")

    if isinstance(server, MCPServer):
        server.run(transport=transport, host=host, port=port)  # type: ignore[arg-type]
    else:
        import anyio
        anyio.run(server.run_stdio_async)


@app.command()
def install(
    file_spec: str = typer.Argument(
        ...,
        help="Python file with server, optionally specifying object: server.py:my_server",
    ),
    server_name: Annotated[
        str | None,
        typer.Option("--name", "-n", help="Override the server name in Claude Desktop config"),
    ] = None,
    with_editable: Annotated[
        Path | None,
        typer.Option("--with-editable", "-e", help="Install this directory as editable"),
    ] = None,
    with_packages: Annotated[
        list[str],
        typer.Option("--with", "-w", help="Additional packages to install"),
    ] = [],
    env_vars: Annotated[
        list[str],
        typer.Option("--env", help="Environment variables (KEY=VALUE)"),
    ] = [],
) -> None:  # pragma: no cover
    """
    Install a MCPRuntime server into Claude Desktop's config.

    Examples:
      mcpruntime install server.py --name "My Agent"
      nb install server.py --with httpx --env API_KEY=abc
    """
    file, obj_name = _parse_file_path(file_spec)
    server = _import_server(file, obj_name)

    name = server_name or (server.name if isinstance(server, MCPServer) else file.stem)
    env = dict(_parse_env_var(ev) for ev in env_vars)

    cmd = _build_uv_command(file_spec, with_editable, with_packages)
    claude.update_claude_config(name, cmd, env)

    typer.echo(f"[mcpruntime install] '{name}' installed in Claude Desktop config.")


@app.command(name="list-tools")
def list_tools(
    file_spec: str = typer.Argument(..., help="Python file with server"),
) -> None:  # pragma: no cover
    """
    List all tools registered on a MCPRuntime server.

    Examples:
      mcpruntime list-tools server.py
      nb list-tools server.py:my_server
    """
    import asyncio

    file, obj_name = _parse_file_path(file_spec)
    server = _import_server(file, obj_name)

    if not isinstance(server, MCPServer):
        typer.echo("Only MCPServer instances support tool listing via CLI.")
        sys.exit(1)

    async def _list() -> None:
        tools = await server.list_tools()
        if not tools:
            typer.echo("No tools registered.")
            return
        typer.echo(f"\n{'Tool':<30} {'Description'}")
        typer.echo("─" * 70)
        for t in tools:
            desc = (t.description or "")[:38]
            typer.echo(f"  {t.name:<28} {desc}")
        typer.echo(f"\n{len(tools)} tool(s) registered.")

    asyncio.run(_list())
