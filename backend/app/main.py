from fastapi import FastAPI

from app.routers import health, sessions

app = FastAPI(title="both-swiped")

app.include_router(health.router)
app.include_router(sessions.router)
