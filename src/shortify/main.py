from typing import Any

from fastapi import FastAPI

from shortify.api.redirects import router as redirects_router
from shortify.api.router import api_router

app = FastAPI(
    title="Shortify",
    description="Enterprise URL Shortener & Analytics Platform",
    version="0.1.0",
)

app.include_router(api_router, prefix="/api/v1")
app.include_router(redirects_router)


@app.get("/health", tags=["Health"])
async def health_check() -> Any:
    """Health check endpoint."""
    return {"status": "ok"}
