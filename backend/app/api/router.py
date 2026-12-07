from fastapi import FastAPI

from app.agent.router import router as agent_router
from app.auth.router import router as auth_router
from app.conversations.router import router as conversation_router
from app.planner.router import router as planner_router


def register_routers(app: FastAPI):
    app.include_router(agent_router)
    app.include_router(auth_router)
    app.include_router(conversation_router)
    app.include_router(planner_router)
