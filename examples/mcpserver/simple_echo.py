"""MCPServer Echo Server"""

from mcpruntime.server.mcpserver import MCPServer

# Create server
mcp = MCPServer("Echo Server")


@mcp.tool()
def echo(text: str) -> str:
    """Echo the input text"""
    return text
