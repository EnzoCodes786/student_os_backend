"""Projects, skills, interviews, goals, productivity, notifications and dashboard."""
from datetime import date, datetime, timedelta


def _d(n):
    return (date.today() + timedelta(days=n)).isoformat()


def test_projects_milestones_history(api):
    r = api.post("/api/projects", json={"title": "Portfolio", "tech_stack": ["React", "Flask"],
                                        "github_url": "https://github.com/me/p"})
    assert r.status_code == 201
    p = r.json["data"]
    assert p["progress"]["completion_percentage"] == 0 and p["status"] == "planning"
    assert api.post("/api/projects", json={"title": "Portfolio"}).status_code == 409
    assert api.post("/api/projects", json={"title": "Dup", "tech_stack": ["a", "A"]}).status_code == 422
    ms = [api.post(f"/api/projects/{p['id']}/milestones", json={"title": f"M{i}"}).json["data"]["milestone"]
          for i in range(4)]
    r = api.patch(f"/api/projects/milestones/{ms[0]['id']}", json={"is_completed": True})
    assert r.json["data"]["progress"]["completion_percentage"] == 25.0
    assert r.json["data"]["milestone"]["completed_at"] is not None
    api.patch(f"/api/projects/milestones/{ms[1]['id']}", json={"is_completed": True})
    r = api.delete(f"/api/projects/milestones/{ms[3]['id']}")
    assert r.json["data"]["progress"]["completion_percentage"] == round(2 / 3 * 100, 2)
    r = api.patch(f"/api/projects/{p['id']}", json={"status": "completed", "deployment_url": "https://p.dev"})
    assert r.json["data"]["progress"]["completion_percentage"] == 100.0
    actions = [h["action"] for h in api.get(f"/api/projects/{p['id']}/history").json["data"]]
    assert actions[0] == "status_changed" and "created" in actions and "milestone_completed" in actions
    stats = api.get("/api/projects/stats").json["data"]
    assert stats["total"] == 1 and stats["deployed"] == 1 and stats["top_technologies"]["react"] == 1
    assert api.get("/api/projects?tech=flask").json["meta"]["total"] == 1
    assert api.get("/api/projects?tech=django").json["meta"]["total"] == 0


def test_project_manual_progress(api):
    p = api.post("/api/projects", json={"title": "Solo", "manual_progress": 40}).json["data"]
    assert p["progress"]["completion_percentage"] == 40 and p["progress"]["source"] == "manual"
    assert api.patch(f"/api/projects/{p['id']}", json={"manual_progress": 140}).status_code == 422


def test_skills_progress_and_gaps(api):
    s = api.post("/api/skills", json={"name": "Python", "category": "language", "proficiency": 2,
                                      "target_proficiency": 4}).json["data"]
    api.post("/api/skills", json={"name": "Docker", "category": "devops", "proficiency": 3, "target_proficiency": 3})
    assert api.post("/api/skills", json={"name": "python"}).status_code == 409
    assert api.post("/api/skills", json={"name": "Go", "proficiency": 6}).status_code == 422
    r = api.post(f"/api/skills/{s['id']}/progress", json={"log_date": _d(0), "hours_spent": 3, "proficiency_after": 3})
    assert r.status_code == 201 and r.json["data"]["skill"]["proficiency"] == 3
    assert r.json["data"]["skill"]["total_hours"] == 3
    gaps = api.get("/api/skills/gaps?role=backend").json["data"]
    assert gaps["target_gaps"][0]["name"] == "Python" and gaps["target_gaps"][0]["gap"] == 1
    missing = {m["skill"] for m in gaps["missing_for_role"]}
    assert "sql" in missing and "python" not in missing and "docker" not in missing
    assert 0 < gaps["role_readiness"] < 100
    assert api.get("/api/skills/gaps?role=astronaut").status_code == 400
    stats = api.get("/api/skills/stats").json["data"]
    assert stats["total"] == 2 and stats["skills_at_target"] == 1 and stats["learning_hours_total"] == 3


def test_interviews(api):
    i = api.post("/api/internships", json={"company": "Acme", "role": "SDE", "status": "applied"}).json["data"]
    when = (datetime.utcnow() + timedelta(days=1)).replace(microsecond=0).isoformat()
    r = api.post("/api/interviews", json={"internship_id": i["id"], "company": "Acme", "position": "SDE",
                                          "interview_date": when, "round_name": "Technical 1",
                                          "questions_asked": ["Reverse a linked list"]})
    assert r.status_code == 201
    iv = r.json["data"]
    assert api.get(f"/api/internships/{i['id']}").json["data"]["status"] == "interview"
    r = api.post(f"/api/interviews/{iv['id']}/questions", json={"questions": ["LRU cache"]})
    assert r.json["data"]["questions_asked"] == ["Reverse a linked list", "LRU cache"]
    r = api.patch(f"/api/interviews/{iv['id']}", json={"result": "passed", "feedback": "Good DS knowledge"})
    assert r.json["data"]["result"] == "passed"
    assert api.patch(f"/api/interviews/{iv['id']}", json={"result": "maybe"}).status_code == 422
    stats = api.get("/api/interviews/stats").json["data"]
    assert stats["total"] == 1 and stats["pass_rate"] == 100.0 and stats["questions_logged"] == 2
    assert api.get("/api/interviews?company=acm").json["meta"]["total"] == 1


def test_goals(api):
    g = api.post("/api/goals", json={"title": "Read", "goal_type": "daily", "target_date": _d(0)}).json["data"]
    assert g["status"] == "pending" and g["is_overdue"] is False
    r = api.patch(f"/api/goals/{g['id']}/progress", json={"progress": 50})
    assert r.json["data"]["status"] == "in_progress"
    r = api.patch(f"/api/goals/{g['id']}/progress", json={"progress": 100})
    assert r.json["data"]["status"] == "completed" and r.json["data"]["completed_at"]
    old = api.post("/api/goals", json={"title": "Old", "goal_type": "weekly", "target_date": _d(-3)}).json["data"]
    assert old["is_overdue"] is True
    api.post("/api/goals", json={"title": "Quit", "goal_type": "long_term", "status": "abandoned"})
    lt = api.post("/api/goals", json={"title": "Job", "goal_type": "long_term"}).json["data"]
    api.post(f"/api/goals/{lt['id']}/complete")
    assert api.post("/api/goals", json={"title": "X", "goal_type": "monthly"}).status_code == 422
    stats = api.get("/api/goals/stats").json["data"]
    # 4 goals, 1 abandoned excluded -> 2 of 3 completed
    assert stats["overall"]["completion_percentage"] == round(2 / 3 * 100, 2)
    assert stats["overall"]["overdue"] == 1
    assert stats["by_type"]["daily"]["completion_percentage"] == 100.0
    assert stats["by_type"]["long_term"]["abandoned"] == 1
    assert api.get("/api/goals?overdue=true").json["meta"]["total"] == 1


def test_productivity(api):
    for n, mins, t in ((0, 120, "study"), (0, 60, "coding"), (1, 90, "study"), (10, 60, "study")):
        r = api.post("/api/productivity/activities", json={"activity_date": _d(-n), "activity_type": t,
                                                           "title": "Session", "duration_minutes": mins,
                                                           "focus_rating": 4})
        assert r.status_code == 201
    assert api.post("/api/productivity/activities", json={"activity_date": _d(0), "activity_type": "study",
                                                          "title": "x", "duration_minutes": 0}).status_code == 422
    s = api.get("/api/productivity/stats?days=7").json["data"]
    assert s["total_hours"] == 4.5 and s["active_days"] == 2 and s["current_activity_streak"] == 2
    assert s["hours_by_type"] == {"study": 3.5, "coding": 1.0}
    assert s["previous_period_hours"] == 1.0 and s["change_vs_previous_percentage"] == 350.0
    h = api.get("/api/productivity/study-hours?days=7&study_only=true").json["data"]
    assert h["total_hours"] == 3.5 and len(h["series"]) == 7 and h["series"][-1]["hours"] == 2.0


def test_notifications(api, semester_subject):
    _, subj = semester_subject
    api.post("/api/internships", json={"company": "Acme", "role": "Intern", "deadline": _d(1)})
    api.post("/api/internships", json={"company": "Late", "role": "Intern", "deadline": _d(10)})
    api.post("/api/interviews", json={"company": "Acme", "position": "SDE", "round_name": "HR",
                                      "interview_date": (datetime.utcnow() + timedelta(hours=20)).isoformat()})
    api.post("/api/goals", json={"title": "Finish", "goal_type": "weekly", "target_date": _d(-1)})
    api.post(f"/api/academics/subjects/{subj['id']}/assessments",
             json={"name": "Quiz", "assessment_type": "quiz", "max_marks": 10, "assessment_date": _d(2)})
    for i, st in enumerate(("absent", "absent", "present")):
        api.post("/api/attendance/records", json={"subject_id": subj["id"], "date": _d(-i), "status": st})

    r = api.post("/api/notifications/generate").json["data"]
    types = sorted(n["notification_type"] for n in r["notifications"])
    assert types == ["academic", "attendance", "goal", "internship_deadline", "interview"]
    assert api.post("/api/notifications/generate").json["data"]["created"] == 0  # deduplicated

    lst = api.get("/api/notifications").json
    assert lst["meta"]["unread_count"] == 5
    nid = lst["data"][0]["id"]
    assert api.patch(f"/api/notifications/{nid}/read").json["data"]["is_read"] is True
    assert api.get("/api/notifications/unread-count").json["data"]["unread_count"] == 4
    assert api.get("/api/notifications?unread=true").json["meta"]["total"] == 4
    api.patch(f"/api/notifications/{nid}/unread")
    assert api.post("/api/notifications/read-all").json["data"]["updated"] == 5
    assert api.delete("/api/notifications/read").json["data"]["deleted"] == 5
    r = api.post("/api/notifications", json={"title": "Pay fees", "message": "Due Friday"})
    assert r.status_code == 201 and r.json["data"]["notification_type"] == "system"


def test_dashboard(api, semester_subject):
    sem, subj = semester_subject
    api.patch(f"/api/academics/subjects/{subj['id']}", json={"internal_marks": 35, "external_marks": 50})
    api.post("/api/attendance/records", json={"subject_id": subj["id"], "date": _d(0), "status": "present"})
    api.post("/api/dsa/problems", json={"name": "P", "platform": "LC", "topic": "graphs",
                                        "difficulty": "medium", "solved_date": _d(0)})
    api.post("/api/goals", json={"title": "G", "goal_type": "daily", "status": "completed"})
    d = api.get("/api/dashboard").json["data"]
    assert d["academics"]["cgpa"] == 9.0 and d["academics"]["latest_sgpa"] == 9.0
    assert d["attendance"]["overall_percentage"] == 100.0
    assert d["dsa"]["total_solved"] == 1 and d["dsa"]["current_streak"] == 1
    assert d["goals"]["completion_percentage"] == 100.0
    full = api.get("/api/dashboard/analytics").json["data"]
    assert set(full) >= {"academics", "attendance", "dsa", "internships", "projects", "skills",
                         "productivity", "goals", "interviews"}
