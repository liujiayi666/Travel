from fastapi import FastAPI

from app.auth.router import router as auth_router
from app.concierge.router import router as concierge_router
from app.conversations.router import router as conversation_router


def register_routers(app: FastAPI):
    app.include_router(auth_router)
    app.include_router(conversation_router)
    app.include_router(concierge_router)  # TODO: test
