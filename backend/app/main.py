from fastapi import FastAPI

from app.routers import catalog, health, sessions, users

app = FastAPI(title="both-swiped")

app.include_router(health.router)
app.include_router(sessions.router)
app.include_router(users.router)
app.include_router(catalog.router)
