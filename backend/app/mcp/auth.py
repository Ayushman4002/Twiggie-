import asyncio
from fastapi import HTTPException
from fastmcp.server.auth import TokenVerifier, AccessToken
from fastmcp.server.dependencies import get_access_token
from fastmcp.exceptions import ToolError

from app.services.auth_service import verify_token


class SupabaseTokenVerifier(TokenVerifier):

    async def verify_token(
        self, token: str
    ) -> AccessToken | None:

        try:
            user_id = await asyncio.to_thread(
                verify_token, token
            )

            return AccessToken(
                token=token,
                client_id=str(user_id),
                scopes=[],
                claims={"sub": str(user_id)}
            )

        except HTTPException:
            return None

        except Exception:
            return None


def get_mcp_user():

    token = get_access_token()

    if token is None:
        raise ToolError("Authentication required")

    return token.claims["sub"]