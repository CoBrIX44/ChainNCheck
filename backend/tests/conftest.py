import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.db import Base, get_db
from app.main import create_app


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield Session
    engine.dispose()


@pytest.fixture
def client(db_session):
    app = create_app()

    def _get_db():
        db = db_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    return TestClient(app)


def register(client: TestClient, email: str, role: str = "reviewer", password: str = "s3cret-pass"):
    return client.post(
        "/auth/register",
        json={"email": email, "name": email.split("@")[0], "password": password, "role": role},
    )


@pytest.fixture(scope="session")
def golden(tmp_path_factory):
    """Golden DPR (clean + defected, digital) built once per test session into a temp dir."""
    import eval.golden.build as b
    from eval.golden.truth import build_truth

    out = tmp_path_factory.mktemp("golden")
    orig = b.OUT
    b.OUT = out
    try:
        truth = build_truth()
        b.build_variant("clean", truth, [])
        b.build_variant("defected", truth, b.load_defects())
    finally:
        b.OUT = orig
    return out
