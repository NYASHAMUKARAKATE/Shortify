from fastapi import APIRouter

from shortify.api.v1.links import router as links_router
from shortify.api.v1.users import router as users_router

api_router = APIRouter()
api_router.include_router(users_router)
api_router.include_router(links_router)
