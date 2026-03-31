"""Logging utilities for MCPServer.

Enhanced logging module maintained by Hassan Saleem
(https://github.com/hassansaleem-aptly).
"""

import logging
from typing import Literal

# Logger name prefix for all MCP loggers
_MCP_LOGGER_PREFIX = "mcpruntime"


def get_logger(name: str) -> logging.Logger:
    """Get a logger nested under MCP namespace.

    All loggers are namespaced under 'mcp.' for clean filtering.

    Args:
        name: The name of the logger (e.g. 'cli', 'server', 'client').

    Returns:
        A configured logger instance under the 'mcp.' namespace.
    """
    # Avoid double-prefixing if caller already includes 'mcp'
    if name.startswith(_MCP_LOGGER_PREFIX):
        return logging.getLogger(name)
    return logging.getLogger(f"{_MCP_LOGGER_PREFIX}.{name}")


def configure_logging(
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO",
    show_path: bool = False,
) -> None:
    """Configure logging for MCP with rich output when available.

    Args:
        level: The log level to use. Defaults to INFO.
        show_path: Whether to show the file path in log output. Defaults to False.
    """
    handlers: list[logging.Handler] = []
    try:
        from rich.console import Console
        from rich.logging import RichHandler

        handlers.append(
            RichHandler(
                console=Console(stderr=True),
                rich_tracebacks=True,
                show_path=show_path,
                markup=True,
            )
        )
    except ImportError:  # pragma: no cover
        pass

    if not handlers:  # pragma: no cover
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                datefmt="%H:%M:%S",
            )
        )
        handlers.append(handler)

    logging.basicConfig(level=level, format="%(message)s", handlers=handlers)
