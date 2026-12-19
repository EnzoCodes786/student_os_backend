from datetime import date, timedelta

from app.services.dsa_service import streaks


def d(n):
    return (date.today() - timedelta(days=n)).isoformat()


def test_streak_calculation():
    today = date(2026, 12, 19)
    days = {today - timedelta(days=i) for i in (0, 1, 2, 5, 6, 7, 8)}
    s = streaks(days, today)
    assert s["current_streak"] == 3 and s["longest_streak"] == 4 and s["active_days"] == 7
    # nothing today yet -> streak counted up to yesterday
    s = streaks({today - timedelta(days=1), today - timedelta(days=2)}, today)
    assert s["current_streak"] == 2
    assert streaks({today - timedelta(days=3)}, today)["current_streak"] == 0
    assert streaks(set(), today)["longest_streak"] == 0


def _problem(api, **kw):
    body = {"name": "Two Sum", "platform": "LeetCode", "topic": "Arrays", "difficulty": "easy",
            "solved_date": d(0), "time_taken_minutes": 10, **kw}
    r = api.post("/api/dsa/problems", json=body)
    assert r.status_code == 201, r.json
    return r.json["data"]


def test_problem_crud_and_validation(api):
    p = _problem(api)
    assert p["topic"] == "arrays" and p["revision_status"] == "pending"
    assert api.post("/api/dsa/problems", json={"name": "Two Sum", "platform": "LeetCode", "topic": "x",
                                               "difficulty": "easy", "solved_date": d(0)}).status_code == 409
    assert api.post("/api/dsa/problems", json={"name": "Y", "platform": "LC", "topic": "x",
                                               "difficulty": "insane", "solved_date": d(0)}).status_code == 422
    future = (date.today() + timedelta(days=2)).isoformat()
    assert api.post("/api/dsa/problems", json={"name": "Z", "platform": "LC", "topic": "x",
                                               "difficulty": "easy", "solved_date": future}).status_code == 422
    r = api.patch(f"/api/dsa/problems/{p['id']}", json={"difficulty": "medium", "notes": "hashmap"})
    assert r.json["data"]["difficulty"] == "medium"
    assert api.delete(f"/api/dsa/problems/{p['id']}").status_code == 200
    assert api.get(f"/api/dsa/problems/{p['id']}").status_code == 404


def test_stats_topics_difficulty_activity(api):
    _problem(api, name="A", topic="Dynamic Programming", difficulty="hard", solved_date=d(0), time_taken_minutes=60)
    _problem(api, name="B", topic="dynamic-programming", difficulty="medium", solved_date=d(1), time_taken_minutes=40)
    _problem(api, name="C", topic="Arrays", difficulty="easy", solved_date=d(2), time_taken_minutes=10)
    _problem(api, name="D", topic="Arrays", difficulty="easy", solved_date=d(10), time_taken_minutes=10)

    s = api.get("/api/dsa/stats").json["data"]
    assert s["total_solved"] == 4 and s["solved_last_7_days"] == 3
    assert s["current_streak"] == 3 and s["longest_streak"] == 3
    assert {x["difficulty"]: x["solved"] for x in s["by_difficulty"]} == {"easy": 2, "medium": 1, "hard": 1}
    assert s["avg_time_minutes"] == 30.0

    t = api.get("/api/dsa/stats/topics").json["data"]
    dp = next(x for x in t["topics"] if x["topic"] == "dynamic_programming")
    assert dp["solved"] == 2 and dp["hard"] == 1 and dp["avg_time_minutes"] == 50.0
    assert "graphs" in t["untouched_core_topics"]
    assert any(w["topic"] == "arrays" for w in t["weak_topics"])

    diff = api.get("/api/dsa/stats/difficulty").json["data"]
    assert next(x for x in diff if x["difficulty"] == "easy")["percentage"] == 50.0

    act = api.get("/api/dsa/stats/activity?days=7&weeks=4").json["data"]
    assert len(act["daily"]) == 7 and sum(x["solved"] for x in act["daily"]) == 3
    assert len(act["weekly"]) == 4 and sum(x["solved"] for x in act["weekly"]) >= 3

    lst = api.get("/api/dsa/problems?topic=arrays&sort=solved_date").json
    assert lst["meta"]["total"] == 2 and lst["data"][0]["name"] == "D"
    assert api.get("/api/dsa/problems?difficulty=hard").json["meta"]["total"] == 1
    assert api.get("/api/dsa/problems?sort=password").status_code == 400


def test_revisions(api):
    p = _problem(api, solved_date=d(5))
    due = api.get("/api/dsa/revisions/due").json["data"]
    assert [x["id"] for x in due] == [p["id"]]  # 3-day interval passed
    r = api.post(f"/api/dsa/problems/{p['id']}/revisions", json={"revised_on": d(0), "time_taken_minutes": 5})
    assert r.status_code == 201
    prob = r.json["data"]["problem"]
    assert prob["revision_count"] == 1 and prob["revision_status"] == "revised"
    assert prob["next_revision_due"] == (date.today() + timedelta(days=7)).isoformat()
    assert api.get("/api/dsa/revisions/due").json["data"] == []
    assert api.post(f"/api/dsa/problems/{p['id']}/revisions", json={"revised_on": d(10)}).status_code == 422
    r = api.post(f"/api/dsa/problems/{p['id']}/revisions", json={"mark_mastered": True})
    assert r.json["data"]["problem"]["revision_status"] == "mastered"
    hist = api.get(f"/api/dsa/problems/{p['id']}").json["data"]["revisions"]
    assert len(hist) == 2
    assert api.get("/api/dsa/stats").json["data"]["total_revisions"] == 2
