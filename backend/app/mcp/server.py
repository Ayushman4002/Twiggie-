from fastmcp import FastMCP

from app.mcp.auth import SupabaseTokenVerifier
from app.mcp.tools import register_tools


mcp = FastMCP(
    name="Twiggy Commerce MCP",
    auth=SupabaseTokenVerifier()
)

register_tools(mcp)

mcp_app = mcp.http_app(
    path="/mcp",
    stateless_http=True
)