from typing import Any

from fastapi import FastAPI

from shortify.api.router import api_router

app = FastAPI(
    title="Shortify",
    description="Enterprise URL Shortener & Analytics Platform",
    version="0.1.0",
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
async def health_check() -> Any:
    """Health check endpoint."""
    return {"status": "ok"}
