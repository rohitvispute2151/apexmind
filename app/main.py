from fastapi import FastAPI
from contextlib import asynccontextmanager
from app.db.session import engine

@asynccontextmanager
async def lifespan(app:FastAPI):
    async with engine.connect() as con:
        await con.execute(text("SELECT 1"))
    yield
    await engine.dispose()

def create_app()-> FastAPI:
    return FastAPI(title="Apexmind",lifespan=lifespan)

app = create_app()
