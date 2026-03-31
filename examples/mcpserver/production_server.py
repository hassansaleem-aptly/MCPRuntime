"""
MCPRuntime — Production Server Example

Demonstrates all major MCPRuntime production features in a single server:
  - Tools with Pydantic structured outputs
  - Async tools with Context (logging + progress)
  - Lifecycle hooks (audit logging)
  - Rate limiting middleware
  - Metrics middleware
  - Health endpoints
  - Tool caching
  - Module registry composition
  - Connection pool (simulated)

Run this server:
    mcpruntime dev examples/production_server.py
    mcpruntime run examples/production_server.py --transport streamable-http --port 8000

Then connect with any MCP client, or check:
    curl http://localhost:8000/health
    curl http://localhost:8000/info
    curl http://localhost:8000/ready

Author: Hassan Saleem <https://github.com/hassansaleem-aptly>
"""

from __future__ import annotations

import asyncio
import json
import random
from contextlib import asynccontextmanager
from typing import Any

from pydantic import BaseModel, Field

from mcpruntime.server.mcpserver import (
    MCPServer,
    Context,
    HookManager,
    MetricsMiddleware,
    RateLimitMiddleware,
    RequestTimingMiddleware,
    install_health_routes,
)
from mcpruntime.server.mcpserver.registry import MCPRuntimeRegistry
from mcpruntime.server.mcpserver.tool_cache import ToolCache

# ─────────────────────────────────────────────────────────────────────────────
# Pydantic output models
# ─────────────────────────────────────────────────────────────────────────────

class WeatherResult(BaseModel):
    city: str
    temperature_c: float = Field(description="Temperature in Celsius")
    condition: str
    humidity_pct: float
    wind_kph: float


class StockQuote(BaseModel):
    symbol: str
    price: float
    change_pct: float
    volume: int
    currency: str = "USD"


class TranslationResult(BaseModel):
    original: str
    translated: str
    source_lang: str
    target_lang: str
    confidence: float


# ─────────────────────────────────────────────────────────────────────────────
# Tool module — weather (defined via a named registry)
# ─────────────────────────────────────────────────────────────────────────────

weather_reg = MCPRuntimeRegistry("weather")


@weather_reg.tool()
def get_weather(city: str) -> WeatherResult:
    """Get current weather conditions for a city.

    Returns structured data including temperature, humidity, and wind speed.
    Results are cached for 60 seconds to reduce external API calls.
    """
    # In production: call a real weather API here
    return WeatherResult(
        city=city,
        temperature_c=round(15.0 + random.uniform(-5, 15), 1),
        condition=random.choice(["sunny", "cloudy", "partly cloudy", "rainy"]),
        humidity_pct=round(random.uniform(40, 90), 1),
        wind_kph=round(random.uniform(5, 40), 1),
    )


@weather_reg.tool()
async def get_forecast(city: str, days: int, ctx: Context) -> list[dict[str, Any]]:
    """Fetch a multi-day weather forecast with progress reporting.

    Args:
        city: City name to get forecast for.
        days: Number of days ahead (1–7).
    """
    days = max(1, min(days, 7))
    await ctx.info(f"Fetching {days}-day forecast for {city}")
    forecast = []
    for i in range(days):
        await ctx.report_progress(i, days)
        await asyncio.sleep(0.05)  # simulate network latency
        forecast.append({
            "day": i + 1,
            "high_c": round(20.0 + random.uniform(-5, 10), 1),
            "low_c": round(10.0 + random.uniform(-5, 5), 1),
            "condition": random.choice(["sunny", "cloudy", "rainy"]),
        })
    await ctx.report_progress(days, days)
    return forecast


# ─────────────────────────────────────────────────────────────────────────────
# Tool module — finance (defined via a named registry)
# ─────────────────────────────────────────────────────────────────────────────

finance_reg = MCPRuntimeRegistry("finance")


@finance_reg.tool()
def get_stock_quote(symbol: str) -> StockQuote:
    """Get the latest stock quote for a ticker symbol.

    Args:
        symbol: Stock ticker symbol (e.g. AAPL, MSFT, GOOG).
    """
    # In production: call a real market data API here
    base_price = {"AAPL": 189.0, "MSFT": 415.0, "GOOG": 172.0}.get(
        symbol.upper(), 100.0
    )
    return StockQuote(
        symbol=symbol.upper(),
        price=round(base_price + random.uniform(-5, 5), 2),
        change_pct=round(random.uniform(-3, 3), 2),
        volume=random.randint(100_000, 10_000_000),
    )


@finance_reg.tool()
def convert_currency(amount: float, from_currency: str, to_currency: str) -> dict[str, Any]:
    """Convert an amount between currencies using live exchange rates.

    Args:
        amount:        Amount to convert.
        from_currency: Source currency code (e.g. USD, EUR, GBP).
        to_currency:   Target currency code.
    """
    # Simplified rates — in production use a real FX API
    rates_to_usd = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27, "PKR": 0.0036}
    from_rate = rates_to_usd.get(from_currency.upper(), 1.0)
    to_rate = rates_to_usd.get(to_currency.upper(), 1.0)
    converted = amount * (from_rate / to_rate)
    return {
        "from": {"amount": amount, "currency": from_currency.upper()},
        "to": {"amount": round(converted, 4), "currency": to_currency.upper()},
        "rate": round(from_rate / to_rate, 6),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Assemble the server
# ─────────────────────────────────────────────────────────────────────────────

server = MCPServer(
    "MCPRuntime Production Demo",
    instructions=(
        "A production-grade MCPRuntime server demonstrating hooks, middleware, "
        "health endpoints, caching, and modular registry composition."
    ),
)

# 1. Mount all tool registries
weather_reg.mount(server)
finance_reg.mount(server)

# 2. Install middleware (order matters — timing → rate limit → metrics)
RequestTimingMiddleware.install(server)

limiter = RateLimitMiddleware(max_calls=30, window_seconds=60)
limiter.install(server)

metrics = MetricsMiddleware()
metrics.install(server)

# 3. Cache expensive / slow tools
cache = ToolCache(ttl_seconds=60)
cache.install(server, tools=["get_weather", "get_stock_quote"])

# 4. Lifecycle hooks for audit logging
hooks = HookManager(server)

@hooks.before_tool()
async def audit_log(tool_name: str, arguments: dict[str, Any]) -> None:
    """Log every tool invocation for audit purposes."""
    # In production: write to your audit log / SIEM system
    print(f"[audit] CALL  {tool_name}  args={json.dumps(arguments)}")

@hooks.on_error()
async def error_alert(tool_name: str, error: Exception) -> None:
    """Alert on tool errors."""
    # In production: send to Sentry / PagerDuty / Slack
    print(f"[audit] ERROR {tool_name}  error={type(error).__name__}: {error}")

# 5. Expose metrics as an MCP resource
@server.resource("mcpruntime://metrics")
def metrics_resource() -> str:
    """Live call metrics for all tools."""
    return metrics.get_report()

@server.resource("mcpruntime://cache-stats")
def cache_stats_resource() -> str:
    """Tool response cache statistics."""
    return json.dumps(cache.stats(), indent=2)

# 6. Health endpoints (for HTTP transport)
install_health_routes(server)


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Default: stdio (works with Claude Desktop and MCP Inspector)
    # For HTTP:  mcpruntime run server.py --transport streamable-http --port 8000
    server.run()
