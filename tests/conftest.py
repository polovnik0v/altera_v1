import os

# Must be set before any backend imports so module-level code uses test values.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["RESET_ONBOARDING_ON_START"] = "false"
os.environ["LLM_PROVIDER"] = "stub"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

import backend.db as db_module
from backend.models import Base
from backend.db import get_db
from backend.main import create_app


@pytest.fixture()
def setup(monkeypatch):
    """
    Yields (client, session) sharing the same in-memory SQLite database.

    StaticPool ensures every engine.connect() returns the same underlying
    connection, so all sessions — both the app's and the test's — see the
    same in-memory DB.  Each test gets a fresh, isolated database because
    the engine is created anew inside this fixture.
    """
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)

    # Redirect the module-level engine so the startup create_all is a no-op
    # (tables already exist) on the right DB.
    monkeypatch.setattr(db_module, "engine", engine)

    SessionFactory = sessionmaker(
        bind=engine, autocommit=False, autoflush=False
    )

    def override_get_db():
        s = SessionFactory()
        try:
            yield s
        finally:
            s.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    db = SessionFactory()
    with TestClient(app) as client:
        yield client, db

    db.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
