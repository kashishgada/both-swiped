from fastapi import FastAPI

from app.routers import health

app = FastAPI(title="both-swiped")

app.include_router(health.router)
