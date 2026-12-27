import os
import tempfile

# Must be set before the app is imported. Tests use their own database and never call real models.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://civiclens:civiclens@localhost:5432/civiclens_test")
os.environ.update(JWT_SECRET="test-secret-" * 4, UPLOAD_DIR=tempfile.mkdtemp(), RATE_LIMIT_ENABLED="false",
                  IMAGE_PROVIDER="demo", TEXT_PROVIDER="demo", TRANSCRIPTION_PROVIDER="none",
                  SIMILARITY_PROVIDER="lexical", STORAGE_BACKEND="local", APP_ENV="test")

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import models
from app.core import Base, get_engine, hash_password, new_session
from app.main import app


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    yield


@pytest.fixture
def client():
    return TestClient(app)


def png(color=(200, 30, 30)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (64, 64), color).save(out, "PNG")
    return out.getvalue()


class World:
    def __init__(self, client):
        self.client = client
        with new_session() as db:
            roads, water = models.Department(name="Roads"), models.Department(name="Water")
            db.add_all([roads, water])
            db.flush()
            for email, role, dept in (("admin@x.com", "admin", None), ("roads@x.com", "officer", roads.id),
                                      ("water@x.com", "officer", water.id)):
                db.add(models.User(email=email, name=email.split("@")[0], role=role, department_id=dept,
                                   password_hash=hash_password("Passw0rd1")))
            db.commit()
            self.roads, self.water = roads.id, water.id

    def login(self, email):
        res = self.client.post("/api/auth/login", json={"email": email, "password": "Passw0rd1"})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def citizen(self, email="c@x.com"):
        res = self.client.post("/api/auth/register", json={"name": "Citizen", "email": email, "password": "Passw0rd1"})
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    def report(self, headers, **over):
        data = {"title": "Deep pothole on Main Road", "description": "Large deep pothole, a rider fell",
                "latitude": 11.0183, "longitude": 76.9668, **over}
        return self.client.post("/api/reports", data=data, headers=headers,
                                files=[("images", ("a.png", png(), "image/png"))])


@pytest.fixture
def world(client):
    return World(client)
