import itertools

import pytest

from app import create_app
from app.extensions import db

_counter = itertools.count()


@pytest.fixture()
def app():
    app = create_app("testing")  # in-memory SQLite, separate from the dev database
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def register(client, **overrides):
    n = next(_counter)
    payload = {"email": f"user{n}@example.com", "username": f"user{n}",
               "password": "Passw0rd123", "full_name": f"User {n}"}
    payload.update(overrides)
    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == 201, resp.json
    return resp.json["data"]


class Api:
    """Small helper bound to one user's auth header."""

    def __init__(self, client, token):
        self.client = client
        self.headers = {"Authorization": f"Bearer {token}"}

    def __getattr__(self, method):
        def call(url, **kw):
            return getattr(self.client, method)(url, headers=self.headers, **kw)
        return call


@pytest.fixture()
def api(client):
    return Api(client, register(client)["access_token"])


@pytest.fixture()
def other_api(client):
    return Api(client, register(client)["access_token"])


@pytest.fixture()
def semester_subject(api):
    sem = api.post("/api/academics/semesters", json={"number": 1, "is_current": True}).json["data"]
    subj = api.post(f"/api/academics/semesters/{sem['id']}/subjects",
                    json={"name": "Data Structures", "credits": 4}).json["data"]
    return sem, subj
