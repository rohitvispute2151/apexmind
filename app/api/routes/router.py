from fastapi import APIRouter

from app.api.routes.research import research

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(research)