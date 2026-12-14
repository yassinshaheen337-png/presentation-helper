from __future__ import annotations

import os
import tempfile
from pathlib import Path

TEST_ROOT = Path(tempfile.mkdtemp(prefix="aaiw-test-"))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{(TEST_ROOT / 'test.db').as_posix()}")
os.environ.setdefault("STORAGE_ROOT", str(TEST_ROOT / "storage"))
os.environ.setdefault("AI_PROVIDER", "none")
os.environ.setdefault("OCR_PROVIDER", "none")
os.environ.setdefault("ALLOW_REGISTRATION", "true")
os.environ.setdefault("ADMIN_EMAIL", "admin@example.edu")
os.environ.setdefault("ENVIRONMENT", "test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.database.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()


@pytest.fixture()
def db() -> Session:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


def register(client: TestClient, email: str, password: str = "correct-horse-battery", name: str = "Prof"):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": name, "locale": "en"},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture(autouse=True)
def _reset_limits():
    from app.api.deps import reset_rate_limits

    reset_rate_limits()
    yield


@pytest.fixture()
def professor(client: TestClient) -> dict:
    import uuid

    email = f"prof-{uuid.uuid4().hex[:8]}@example.edu"
    return register(client, email, name="Dr. Layla")
