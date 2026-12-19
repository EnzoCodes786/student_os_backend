"""Users must never be able to read, modify, delete or attach to another user's records."""
from datetime import date


def test_cross_user_access_is_404(api, other_api, semester_subject):
    sem, subj = semester_subject
    today = date.today().isoformat()
    owned = {
        "semester": f"/api/academics/semesters/{sem['id']}",
        "subject": f"/api/academics/subjects/{subj['id']}",
        "assessment": "/api/academics/assessments/%d" % api.post(
            f"/api/academics/subjects/{subj['id']}/assessments", json={"name": "Q", "max_marks": 10}).json["data"]["id"],
        "attendance": "/api/attendance/records/%d" % api.post(
            "/api/attendance/records", json={"subject_id": subj["id"], "date": today, "status": "present"}).json["data"]["id"],
        "dsa": "/api/dsa/problems/%d" % api.post("/api/dsa/problems", json={
            "name": "P", "platform": "LC", "topic": "arrays", "difficulty": "easy", "solved_date": today}).json["data"]["id"],
        "internship": "/api/internships/%d" % api.post("/api/internships", json={"company": "A", "role": "B"}).json["data"]["id"],
        "project": "/api/projects/%d" % api.post("/api/projects", json={"title": "T"}).json["data"]["id"],
        "skill": "/api/skills/%d" % api.post("/api/skills", json={"name": "Go"}).json["data"]["id"],
        "goal": "/api/goals/%d" % api.post("/api/goals", json={"title": "G", "goal_type": "daily"}).json["data"]["id"],
        "interview": "/api/interviews/%d" % api.post("/api/interviews", json={
            "company": "A", "position": "B", "round_name": "R", "interview_date": "2026-12-30T10:00:00"}).json["data"]["id"],
        "activity": "/api/productivity/activities/%d" % api.post("/api/productivity/activities", json={
            "activity_date": today, "activity_type": "study", "title": "S", "duration_minutes": 30}).json["data"]["id"],
        "notification": "/api/notifications/%d" % api.post("/api/notifications", json={
            "title": "T", "message": "M"}).json["data"]["id"],
    }
    for name, url in owned.items():
        if name != "notification":
            assert other_api.get(url).status_code == 404, name
        assert other_api.patch(url, json={}).status_code in (404, 405), name
        assert other_api.delete(url).status_code == 404, name
        if name != "notification":
            assert api.get(url).status_code == 200, name  # owner still has it
    assert other_api.patch(owned["notification"] + "/read").status_code == 404


def test_cannot_attach_to_other_users_parents(api, other_api, semester_subject):
    sem, subj = semester_subject
    today = date.today().isoformat()
    assert other_api.post(f"/api/academics/semesters/{sem['id']}/subjects",
                          json={"name": "X", "credits": 3}).status_code == 404
    assert other_api.post(f"/api/academics/subjects/{subj['id']}/assessments",
                          json={"name": "Q", "max_marks": 10}).status_code == 404
    assert other_api.post("/api/attendance/records", json={
        "subject_id": subj["id"], "date": today, "status": "present"}).status_code == 404
    assert other_api.post("/api/attendance/records/bulk", json={
        "date": today, "entries": [{"subject_id": subj["id"], "status": "present"}]}).status_code == 404
    assert other_api.post("/api/productivity/activities", json={
        "activity_date": today, "activity_type": "study", "title": "S", "duration_minutes": 30,
        "subject_id": subj["id"]}).status_code == 404
    proj = api.post("/api/projects", json={"title": "Mine"}).json["data"]
    assert other_api.post(f"/api/projects/{proj['id']}/milestones", json={"title": "M"}).status_code == 404
    intern = api.post("/api/internships", json={"company": "A", "role": "B"}).json["data"]
    assert other_api.post("/api/interviews", json={
        "internship_id": intern["id"], "company": "A", "position": "B", "round_name": "R",
        "interview_date": "2026-12-30T10:00:00"}).status_code == 404


def test_lists_and_stats_are_scoped(api, other_api, semester_subject):
    api.post("/api/internships", json={"company": "A", "role": "B"})
    api.post("/api/dsa/problems", json={"name": "P", "platform": "LC", "topic": "arrays",
                                        "difficulty": "easy", "solved_date": date.today().isoformat()})
    assert other_api.get("/api/internships").json["meta"]["total"] == 0
    assert other_api.get("/api/dsa/stats").json["data"]["total_solved"] == 0
    assert other_api.get("/api/academics/semesters").json["data"] == []
    assert other_api.get("/api/attendance/summary").json["data"]["subjects"] == []
    assert other_api.get("/api/dashboard").json["data"]["internships"]["total"] == 0
    # same unique values are allowed across users
    assert other_api.post("/api/academics/semesters", json={"number": 1}).status_code == 201
