import os
import shutil
import tempfile
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ["APP_ENV"] = "test"
os.environ["JWT_SECRET_KEY"] = "test_secret_key_for_tradekavach_unit_tests_32chars"

from app.core.config import settings  # noqa: E402
from app.core.database import Base, get_db  # noqa: E402
from app.core.rate_limit import rate_limiter  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_rate_limiter():
    """Reset in-memory rate-limiter buckets around each test without weakening production limits."""
    rate_limiter.reset()
    try:
        yield
    finally:
        rate_limiter.reset()


@pytest.fixture(autouse=True)
def isolated_upload_dir():
    """Redirect uploaded test files to a temporary folder cleaned after each test."""
    orig_dir = settings.upload_dir
    tmp_dir = tempfile.mkdtemp(prefix="tk_test_uploads_")
    settings.upload_dir = tmp_dir
    try:
        yield tmp_dir
    finally:
        settings.upload_dir = orig_dir
        shutil.rmtree(tmp_dir, ignore_errors=True)


@pytest.fixture()
def db_session():
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
        if os.path.exists(db_path):
            os.remove(db_path)


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
