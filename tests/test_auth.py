from tests.conftest import Api, register


def test_register_and_login(client):
    data = register(client, email="Alice@Example.com", username="alice")
    assert data["user"]["email"] == "alice@example.com"
    assert "password" not in data["user"] and "password_hash" not in data["user"]
    assert data["access_token"] and data["refresh_token"]

    for login in ("alice@example.com", "ALICE", "alice"):
        resp = client.post("/api/auth/login", json={"login": login, "password": "Passw0rd123"})
        assert resp.status_code == 200, login
        assert resp.json["success"] is True


def test_duplicate_registration_rejected(client):
    register(client, email="dup@example.com", username="dupuser")
    r = client.post("/api/auth/register", json={"email": "DUP@example.com", "username": "other",
                                                "password": "Passw0rd123", "full_name": "X"})
    assert r.status_code == 409 and r.json["code"] == "DUPLICATE_USER"
    r = client.post("/api/auth/register", json={"email": "new@example.com", "username": "DupUser",
                                                "password": "Passw0rd123", "full_name": "X"})
    assert r.status_code == 409


def test_registration_validation(client):
    r = client.post("/api/auth/register", json={"email": "bad", "username": "a!",
                                                "password": "short", "full_name": ""})
    assert r.status_code == 422
    assert {"email", "username", "password", "full_name"} <= set(r.json["errors"])
    r = client.post("/api/auth/register", json={"email": "a@b.com", "username": "abc",
                                                "password": "Passw0rd123", "full_name": "A",
                                                "is_admin": True})
    assert r.status_code == 422 and "is_admin" in r.json["errors"]
    r = client.post("/api/auth/register", data="not json", content_type="application/json")
    assert r.status_code == 400


def test_invalid_credentials(client):
    register(client, username="bob", email="bob@example.com")
    r = client.post("/api/auth/login", json={"login": "bob", "password": "wrongpass1"})
    assert r.status_code == 401 and r.json["code"] == "INVALID_CREDENTIALS"
    r = client.post("/api/auth/login", json={"login": "nobody", "password": "wrongpass1"})
    assert r.status_code == 401 and r.json["message"] == "Invalid credentials"


def test_protected_routes_require_auth(client):
    for url in ("/api/auth/me", "/api/academics/semesters", "/api/attendance/summary", "/api/dsa/stats",
                "/api/internships", "/api/projects", "/api/skills", "/api/goals", "/api/interviews",
                "/api/notifications", "/api/dashboard", "/api/ai/status", "/api/productivity/stats"):
        r = client.get(url)
        assert r.status_code == 401, url
        assert r.json["code"] == "AUTH_REQUIRED"
    r = client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.token"})
    assert r.status_code == 401 and r.json["code"] == "TOKEN_INVALID"


def test_me_and_update_profile(api):
    r = api.get("/api/auth/me")
    assert r.status_code == 200
    r = api.patch("/api/auth/me", json={"college": "IIT", "current_semester": 5,
                                        "github_url": "https://github.com/me"})
    assert r.status_code == 200 and r.json["data"]["college"] == "IIT"
    assert api.patch("/api/auth/me", json={"email": "x@y.com"}).status_code == 422  # immutable
    assert api.patch("/api/auth/me", json={"current_semester": 99}).status_code == 422


def test_logout_revokes_token(client):
    data = register(client)
    a = Api(client, data["access_token"])
    r = a.post("/api/auth/logout", json={"refresh_token": data["refresh_token"]})
    assert r.status_code == 200
    r = a.get("/api/auth/me")
    assert r.status_code == 401 and r.json["code"] == "TOKEN_REVOKED"
    r = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {data['refresh_token']}"})
    assert r.status_code == 401


def test_refresh_rotates_token(client):
    data = register(client)
    hdr = {"Authorization": f"Bearer {data['refresh_token']}"}
    r = client.post("/api/auth/refresh", headers=hdr)
    assert r.status_code == 200
    new_access = r.json["data"]["access_token"]
    assert Api(client, new_access).get("/api/auth/me").status_code == 200
    # old refresh token was revoked on use
    assert client.post("/api/auth/refresh", headers=hdr).status_code == 401
    # access token cannot be used as refresh token
    r = client.post("/api/auth/refresh", headers={"Authorization": f"Bearer {new_access}"})
    assert r.status_code == 401 and r.json["success"] is False


def test_change_password(client):
    data = register(client, username="carol", email="carol@example.com")
    a = Api(client, data["access_token"])
    r = a.post("/api/auth/change-password", json={"current_password": "wrong", "new_password": "NewPassw0rd"})
    assert r.status_code == 400
    r = a.post("/api/auth/change-password", json={"current_password": "Passw0rd123", "new_password": "weak"})
    assert r.status_code == 422
    r = a.post("/api/auth/change-password",
               json={"current_password": "Passw0rd123", "new_password": "NewPassw0rd"})
    assert r.status_code == 200
    assert a.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"login": "carol", "password": "Passw0rd123"}).status_code == 401
    assert client.post("/api/auth/login", json={"login": "carol", "password": "NewPassw0rd"}).status_code == 200


def test_delete_account_cascades(client, app):
    from app.extensions import db
    from app.models import Semester

    data = register(client)
    a = Api(client, data["access_token"])
    a.post("/api/academics/semesters", json={"number": 1})
    assert a.delete("/api/auth/me").status_code == 200
    assert db.session.execute(db.select(db.func.count(Semester.id))).scalar() == 0


def test_health_and_openapi(client):
    assert client.get("/api/health").json["data"]["database"] == "ok"
    spec = client.get("/api/openapi.json").json
    assert spec["openapi"].startswith("3.") and "/api/auth/login" in spec["paths"]
    assert "requestBody" in spec["paths"]["/api/auth/register"]["post"]
    assert client.get("/api/docs").status_code == 200
