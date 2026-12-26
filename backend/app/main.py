import asyncio
import os
from pathlib import Path
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import supabase

from app.routes.auth import router as auth_router
from app.routes.catalogue import router as catalogue_router
from app.routes.cart import router as cart_router
from app.routes.order import router as order_router

from app.services.order_simulator import order_simulator
from app.mcp.server import mcp_app
from app.routes.chat import router as chat_router
from app.routes.accounts import router as account_router


@asynccontextmanager
async def lifespan(app: FastAPI):

    async with mcp_app.lifespan(app):

        task = asyncio.create_task(order_simulator())

        try:
            yield

        finally:
            task.cancel()

            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(
    title="Twiggy Commerce API",
    lifespan=lifespan
)

origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip() and origin.strip() != "*"]
if origins:
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type", "Accept"])

app.include_router(chat_router)

app.include_router(auth_router)
app.include_router(catalogue_router)
app.include_router(cart_router)
app.include_router(order_router)
app.include_router(account_router)

frontend_dist = Path(os.environ["FRONTEND_DIST"]) if os.getenv("FRONTEND_DIST") else None
if frontend_dist and (frontend_dist / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="frontend-assets")

@app.get("/")
def home():
    if frontend_dist and (frontend_dist / "index.html").is_file():
        return FileResponse(frontend_dist / "index.html")
    return {"message": "Twiggy API running"}


@app.get("/health")
def health():
    supabase.table("restaurants").select("id").limit(1).execute()

    return {"database": "connected"}


app.mount("/", mcp_app)