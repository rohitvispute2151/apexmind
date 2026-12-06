from fastapi import APIRouter

from app.api.routes.auth import auth
from app.api.routes.research import public_research, research

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(auth)
v1_router.include_router(public_research)
v1_router.include_router(research)
