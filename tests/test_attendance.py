import pytest

from app.services.attendance_service import classes_can_skip, classes_needed


@pytest.mark.parametrize("present,conducted,target,expected", [
    (0, 0, 75, 0),      # nothing conducted yet
    (3, 4, 75, 0),      # exactly at target
    (1, 2, 75, 2),      # 3/4
    (6, 10, 75, 6),     # 12/16 = 75
    (0, 4, 75, 12),     # 12/16
    (5, 10, 100, None),  # impossible
    (10, 10, 100, 0),
    (7, 10, 0, 0),
])
def test_classes_needed(present, conducted, target, expected):
    assert classes_needed(present, conducted, target) == expected


def test_classes_needed_reaches_target():
    for p in range(0, 30):
        for c in range(p, 30):
            for t in (60, 65, 75, 80, 85, 90):
                x = classes_needed(p, c, t)
                if c and p / c * 100 < t:
                    assert (p + x) / (c + x) * 100 >= t - 1e-9
                    assert x == 0 or (p + x - 1) / (c + x - 1) * 100 < t


@pytest.mark.parametrize("present,conducted,target,expected", [
    (9, 10, 75, 2),   # 9/12 = 75
    (3, 4, 75, 0),
    (0, 0, 75, 0),
    (1, 2, 75, 0),
])
def test_classes_can_skip(present, conducted, target, expected):
    assert classes_can_skip(present, conducted, target) == expected


def test_cancelled_and_zero_conducted(api, semester_subject):
    _, subj = semester_subject
    s = api.get(f"/api/attendance/subjects/{subj['id']}").json["data"]
    assert s["conducted"] == 0 and s["percentage"] is None and s["status"] == "no_data"

    api.post("/api/attendance/records", json={"subject_id": subj["id"], "date": "2026-11-02", "status": "cancelled"})
    s = api.get(f"/api/attendance/subjects/{subj['id']}").json["data"]
    assert s["cancelled"] == 1 and s["conducted"] == 0 and s["percentage"] is None

    for i, st in enumerate(["present", "present", "absent", "present"]):
        r = api.post("/api/attendance/records",
                     json={"subject_id": subj["id"], "date": f"2026-11-0{3 + i}", "status": st})
        assert r.status_code == 201
    s = api.get(f"/api/attendance/subjects/{subj['id']}").json["data"]
    assert (s["present"], s["absent"], s["cancelled"], s["conducted"]) == (3, 1, 1, 4)
    assert s["percentage"] == 75.0 and s["status"] == "safe"
    s = api.get(f"/api/attendance/subjects/{subj['id']}?target=90").json["data"]
    assert s["classes_needed_for_target"] == 6  # 9/10


def test_duplicate_and_update(api, semester_subject):
    _, subj = semester_subject
    body = {"subject_id": subj["id"], "date": "2026-11-02", "status": "present"}
    rec = api.post("/api/attendance/records", json=body).json["data"]
    assert api.post("/api/attendance/records", json=body).status_code == 409
    assert api.post("/api/attendance/records", json={**body, "period": 2}).status_code == 201
    assert api.post("/api/attendance/records", json={**body, "status": "late"}).status_code == 422
    r = api.patch(f"/api/attendance/records/{rec['id']}", json={"status": "cancelled"})
    assert r.status_code == 200 and r.json["data"]["status"] == "cancelled"
    assert api.patch(f"/api/attendance/records/{rec['id']}", json={"period": 2}).status_code == 409


def test_bulk_summary_trends_analytics(api, semester_subject):
    sem, subj = semester_subject
    subj2 = api.post(f"/api/academics/semesters/{sem['id']}/subjects", json={"name": "DBMS", "credits": 3}).json["data"]
    days = ["2026-11-02", "2026-11-03", "2026-11-09", "2026-11-10"]
    for d in days:
        r = api.post("/api/attendance/records/bulk", json={"date": d, "entries": [
            {"subject_id": subj["id"], "status": "present"},
            {"subject_id": subj2["id"], "status": "absent" if d != "2026-11-10" else "present"}]})
        assert r.status_code == 200
    # bulk upsert updates instead of duplicating
    api.post("/api/attendance/records/bulk", json={"date": days[0], "entries": [
        {"subject_id": subj2["id"], "status": "present"}]})
    summary = api.get("/api/attendance/summary").json["data"]
    assert summary["overall"]["conducted"] == 8 and summary["overall"]["present"] == 6
    assert summary["overall"]["percentage"] == 75.0
    by_name = {s["subject_name"]: s for s in summary["subjects"]}
    assert by_name["DBMS"]["percentage"] == 50.0 and by_name["DBMS"]["classes_needed_for_target"] == 4
    assert [s["subject_name"] for s in summary["below_target"]] == ["DBMS"]

    trends = api.get("/api/attendance/trends?period=week").json["data"]["series"]
    assert [t["period"] for t in trends] == ["2026-11-02", "2026-11-09"]
    assert trends[0]["percentage"] == 75.0 and trends[1]["cumulative_percentage"] == 75.0

    a = api.get("/api/attendance/analytics").json["data"]
    assert a["worst_subject"]["subject_name"] == "DBMS" and a["best_subject"]["subject_name"] == "Data Structures"
    assert api.get("/api/attendance/records?subject_id=%d&status=present" % subj["id"]).json["meta"]["total"] == 4
    assert api.get("/api/attendance/trends?period=year").status_code == 400
