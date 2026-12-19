import pytest

from app.services.academic_service import grade_for_percentage


@pytest.mark.parametrize("pct,letter,gp", [
    (100, "O", 10), (90, "O", 10), (89.99, "A+", 9), (80, "A+", 9), (70, "A", 8), (60, "B+", 7),
    (50, "B", 6), (45, "C", 5), (40, "P", 4), (39.99, "F", 0), (0, "F", 0),
])
def test_grade_boundaries(pct, letter, gp):
    assert grade_for_percentage(pct) == (letter, gp)


def _sem(api, number, **kw):
    r = api.post("/api/academics/semesters", json={"number": number, **kw})
    assert r.status_code == 201, r.json
    return r.json["data"]["id"]


def _subj(api, sem_id, **kw):
    r = api.post(f"/api/academics/semesters/{sem_id}/subjects", json=kw)
    assert r.status_code == 201, r.json
    return r.json["data"]


def test_sgpa_and_cgpa(api):
    s1 = _sem(api, 1)
    _subj(api, s1, name="Maths", credits=4, internal_marks=36, external_marks=56)   # 92% -> O 10
    _subj(api, s1, name="Physics", credits=3, internal_marks=30, external_marks=42)  # 72% -> A 8
    _subj(api, s1, name="Lab", credits=1, internal_marks=20, external_marks=35)      # 55% -> B 6
    _subj(api, s1, name="Audit", credits=0, internal_marks=30, external_marks=30)    # ignored in SGPA
    r = api.get(f"/api/academics/semesters/{s1}/result").json["data"]
    # (4*10 + 3*8 + 1*6) / 8 = 70/8 = 8.75
    assert r["sgpa"] == 8.75
    assert r["graded_credits"] == 8 and r["credits_earned"] == 8 and r["backlogs"] == 0

    s2 = _sem(api, 2)
    _subj(api, s2, name="Algorithms", credits=4, internal_marks=25, external_marks=40)  # 65% -> B+ 7
    _subj(api, s2, name="Chemistry", credits=2, internal_marks=10, external_marks=20)   # 30% -> F 0
    r2 = api.get(f"/api/academics/semesters/{s2}/result").json["data"]
    assert r2["sgpa"] == round(28 / 6, 2) and r2["backlogs"] == 1 and r2["credits_earned"] == 4

    cg = api.get("/api/academics/cgpa").json["data"]
    # (70 + 28) / (8 + 6) = 7.0
    assert cg["cgpa"] == 7.0 and cg["active_backlogs"] == 1 and cg["total_graded_credits"] == 14

    perf = api.get("/api/academics/performance/semesters").json["data"]
    assert perf[1]["sgpa_change"] == round(round(28 / 6, 2) - 8.75, 2) and perf[1]["trend"] == "down"
    assert perf[1]["cumulative_cgpa"] == 7.0

    subj = api.get("/api/academics/performance/subjects").json["data"]
    assert {s["name"] for s in subj["weak_subjects"]} == {"Chemistry"}
    assert subj["strongest"][0]["name"] == "Maths"

    target = api.get("/api/academics/cgpa/target?target=7.5&upcoming_credits=14").json["data"]
    # (7.5*28 - 98) / 14 = 8.0
    assert target["required_sgpa"] == 8.0 and target["achievable"]

    hist = api.get("/api/academics/history").json["data"]
    assert len(hist["semesters"]) == 2 and hist["summary"]["cgpa"] == 7.0


def test_pending_subjects_and_official_grade(api):
    s = _sem(api, 1)
    _subj(api, s, name="Pending", credits=4, internal_marks=30)  # no external yet
    official = _subj(api, s, name="Relative", credits=2, internal_marks=10, external_marks=10, grade_point=9)
    assert official["evaluation"]["grade_point"] == 9 and official["evaluation"]["grade_source"] == "official"
    r = api.get(f"/api/academics/semesters/{s}/result").json["data"]
    assert r["sgpa"] == 9.0 and r["is_complete"] is False and r["subjects_graded"] == 1
    assert api.get(f"/api/academics/semesters/{_sem(api, 2)}/result").json["data"]["sgpa"] is None


def test_internal_marks_from_assessments(api):
    s = _sem(api, 1)
    subj = _subj(api, s, name="OS", credits=3, internal_max=40, external_max=60)
    api.post(f"/api/academics/subjects/{subj['id']}/assessments",
             json={"name": "Quiz 1", "assessment_type": "quiz", "marks_obtained": 8, "max_marks": 10})
    api.post(f"/api/academics/subjects/{subj['id']}/assessments",
             json={"name": "Mid", "assessment_type": "midterm", "marks_obtained": 22, "max_marks": 30})
    api.post(f"/api/academics/subjects/{subj['id']}/assessments",
             json={"name": "Upcoming", "max_marks": 10})  # ungraded ignored
    detail = api.get(f"/api/academics/subjects/{subj['id']}").json["data"]
    # (8+22)/(10+30) * 40 = 30
    assert detail["evaluation"]["internal_marks"] == 30
    assert detail["evaluation"]["internal_source"] == "assessments"
    assert len(detail["assessments"]) == 3
    api.patch(f"/api/academics/subjects/{subj['id']}", json={"external_marks": 51})
    ev = api.get(f"/api/academics/subjects/{subj['id']}").json["data"]["evaluation"]
    assert ev["percentage"] == 81.0 and ev["grade"] == "A+"


def test_marks_validation(api):
    s = _sem(api, 1)
    r = api.post(f"/api/academics/semesters/{s}/subjects",
                 json={"name": "X", "credits": 3, "internal_marks": 50, "internal_max": 40})
    assert r.status_code == 422
    r = api.post(f"/api/academics/semesters/{s}/subjects", json={"name": "Y", "credits": 3, "external_marks": 70})
    assert r.status_code == 422  # default external_max 60
    r = api.post(f"/api/academics/semesters/{s}/subjects", json={"name": "Z", "credits": -1})
    assert r.status_code == 422
    subj = _subj(api, s, name="Ok", credits=3)
    assert api.patch(f"/api/academics/subjects/{subj['id']}", json={"external_marks": 61}).status_code == 422
    r = api.post(f"/api/academics/subjects/{subj['id']}/assessments",
                 json={"name": "Q", "marks_obtained": 11, "max_marks": 10})
    assert r.status_code == 422


def test_semester_rules(api):
    _sem(api, 1, is_current=True)
    s2 = _sem(api, 2, is_current=True)
    assert api.post("/api/academics/semesters", json={"number": 1}).status_code == 409
    sems = api.get("/api/academics/semesters").json["data"]
    assert [s["is_current"] for s in sems] == [False, True]
    r = api.patch(f"/api/academics/semesters/{s2}", json={"start_date": "2026-08-01", "end_date": "2026-01-01"})
    assert r.status_code == 422
    assert api.delete(f"/api/academics/semesters/{s2}").status_code == 200
    assert api.get(f"/api/academics/semesters/{s2}").status_code == 404
