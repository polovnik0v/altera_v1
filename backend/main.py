import os

from fastapi import FastAPI

from backend.db import SessionLocal, engine
from backend.models import Base
from backend.models import event, pattern, plan as plan_model, profile, task, user
from backend.models.user import User
from backend.routers import auth, tasks, plan, retro, onboarding


def create_app() -> FastAPI:
    app = FastAPI(title="Smart Planning", version="0.1.0")
    app.include_router(auth.router, prefix="/auth", tags=["auth"])
    app.include_router(tasks.router, prefix="/tasks", tags=["tasks"])
    app.include_router(plan.router, prefix="/plan", tags=["plan"])
    app.include_router(retro.router, prefix="/retro", tags=["retro"])
    app.include_router(onboarding.router, prefix="/onboarding", tags=["onboarding"])

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.on_event("startup")
    def startup():
        Base.metadata.create_all(bind=engine)
        if os.getenv("RESET_ONBOARDING_ON_START", "true").lower() == "true":
            with SessionLocal() as session:
                session.query(User).update({"onboarding_done": False})
                session.commit()

    return app


app = create_app()
