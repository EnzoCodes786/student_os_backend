import json

import pytest

from app.ai import client as ai_client

AI_POST_ENDPOINTS = ["/api/ai/career", "/api/ai/dsa", "/api/ai/academic", "/api/ai/attendance",
                     "/api/ai/project", "/api/ai/productivity"]


def test_status_without_key(api):
    data = api.get("/api/ai/status").json["data"]
    assert data["configured"] is False and "GEMINI_API_KEY" in data["message"]


@pytest.mark.parametrize("url", AI_POST_ENDPOINTS)
def test_ai_endpoints_without_key(api, url):
    r = api.post(url)
    assert r.status_code == 503
    assert r.json["code"] == "AI_NOT_CONFIGURED" and "GEMINI_API_KEY" in r.json["message"]


def test_chat_without_key_saves_nothing(api):
    r = api.post("/api/ai/chat", json={"message": "How is my CGPA?"})
    assert r.status_code == 503 and r.json["code"] == "AI_NOT_CONFIGURED"
    assert api.get("/api/ai/chat/history").json["data"] == []
    assert api.post("/api/ai/chat", json={"message": ""}).status_code == 422


@pytest.fixture()
def fake_gemini(app, monkeypatch):
    """Pretend a key is set and capture what would be sent to Gemini."""
    app.config["GEMINI_API_KEY"] = "test-key"
    calls = []
    monkeypatch.setattr(ai_client, "_client", lambda: object())

    def fake_generate(prompt, system, history=None, json_output=False, **kw):
        calls.append({"prompt": prompt, "system": system, "history": history, "json": json_output})
        return json.dumps({"summary": "ok", "weak_topics": []}) if json_output else "Your CGPA is 9.0."

    monkeypatch.setattr(ai_client, "generate", fake_generate)
    return calls


def test_ai_feature_with_mocked_gemini(api, other_api, fake_gemini):
    api.post("/api/dsa/problems", json={"name": "MySecretProblem", "platform": "LC", "topic": "graphs",
                                        "difficulty": "hard", "solved_date": "2026-01-01"})
    other_api.post("/api/dsa/problems", json={"name": "OtherUsersProblem", "platform": "LC",
                                              "topic": "dp", "difficulty": "easy", "solved_date": "2026-01-01"})
    r = api.post("/api/ai/dsa")
    assert r.status_code == 200
    data = r.json["data"]
    assert data["analysis"] == {"summary": "ok", "weak_topics": []}
    assert data["metrics"]["overview"]["total_solved"] == 1  # Python-computed metrics returned
    prompt = fake_gemini[0]["prompt"]
    assert "MySecretProblem" in prompt and "OtherUsersProblem" not in prompt
    assert "@example.com" not in prompt  # no PII sent
    assert fake_gemini[0]["json"] is True


def test_project_review_scoped(api, other_api, fake_gemini):
    pid = other_api.post("/api/projects", json={"title": "NotMine"}).json["data"]["id"]
    assert api.post("/api/ai/project", json={"project_id": pid}).status_code == 404
    mine = api.post("/api/projects", json={"title": "Mine", "description": "A todo app"}).json["data"]["id"]
    assert api.post("/api/ai/project", json={"project_id": mine}).status_code == 200
    assert api.post("/api/ai/project", json={"description": "An app that tracks habits with AI"}).status_code == 200


def test_chat_with_mocked_gemini(api, fake_gemini):
    api.post("/api/academics/semesters", json={"number": 1})
    r = api.post("/api/ai/chat", json={"message": "How is my CGPA?"})
    assert r.status_code == 200 and r.json["data"]["reply"] == "Your CGPA is 9.0."
    assert "academics" in r.json["data"]["context_used"]
    api.post("/api/ai/chat", json={"message": "And my attendance?"})
    assert fake_gemini[1]["history"][0] == {"role": "user", "content": "How is my CGPA?"}
    hist = api.get("/api/ai/chat/history").json["data"]
    assert [m["role"] for m in hist] == ["user", "model", "user", "model"]
    assert api.delete("/api/ai/chat/history").status_code == 200
    assert api.get("/api/ai/chat/history").json["data"] == []


def test_ai_rate_limit_error_mapping(api, app, monkeypatch):
    app.config["GEMINI_API_KEY"] = "test-key"
    monkeypatch.setattr(ai_client, "_client", lambda: object())

    def limited(*a, **kw):
        raise ai_client.AIRateLimited("The AI service rate limit was reached.")

    monkeypatch.setattr(ai_client, "generate", limited)
    r = api.post("/api/ai/career")
    assert r.status_code == 429 and r.json["code"] == "AI_RATE_LIMITED"


def test_parse_json_handles_fences():
    assert ai_client.parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert ai_client.parse_json("plain text") == {"text": "plain text"}
