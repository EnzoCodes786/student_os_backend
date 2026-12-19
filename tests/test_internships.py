from datetime import date, timedelta


def _d(n):
    return (date.today() + timedelta(days=n)).isoformat()


def _create(api, **kw):
    r = api.post("/api/internships", json={"company": "Acme", "role": "Backend Intern", **kw})
    assert r.status_code == 201, r.json
    return r.json["data"]


def test_crud_and_status_history(api):
    i = _create(api, stipend=20000, internship_type="remote", application_url="https://acme.com/jobs/1")
    assert i["status"] == "saved" and len(i["status_history"]) == 1
    r = api.patch(f"/api/internships/{i['id']}/status", json={"status": "applied"})
    assert r.status_code == 200 and r.json["data"]["application_date"] == date.today().isoformat()
    api.patch(f"/api/internships/{i['id']}", json={"status": "shortlisted", "notes": "Call next week"})
    hist = api.get(f"/api/internships/{i['id']}").json["data"]["status_history"]
    assert [h["to"] for h in hist] == ["saved", "applied", "shortlisted"]
    assert api.patch(f"/api/internships/{i['id']}/status", json={"status": "ghosted"}).status_code == 422
    assert api.post("/api/internships", json={"company": "X"}).status_code == 422
    assert api.post("/api/internships", json={"company": "X", "role": "Y", "stipend": -5}).status_code == 422
    assert api.delete(f"/api/internships/{i['id']}").status_code == 200
    assert api.get(f"/api/internships/{i['id']}").status_code == 404


def test_filter_sort_paginate(api):
    _create(api, company="Google", stipend=100000, status="applied", deadline=_d(5))
    _create(api, company="Microsoft", stipend=80000, status="interview", internship_type="hybrid")
    _create(api, company="StartupX", stipend=10000, status="rejected", notes="python role")
    _create(api, company="Amazon", status="saved", deadline=_d(1))

    r = api.get("/api/internships?status=applied,interview").json
    assert {x["company"] for x in r["data"]} == {"Google", "Microsoft"}
    r = api.get("/api/internships?sort=-stipend").json["data"]
    assert [x["company"] for x in r][:3] == ["Google", "Microsoft", "StartupX"]
    assert api.get("/api/internships?min_stipend=50000").json["meta"]["total"] == 2
    assert api.get("/api/internships?q=python").json["data"][0]["company"] == "StartupX"
    assert api.get("/api/internships?type=hybrid").json["meta"]["total"] == 1
    assert api.get(f"/api/internships?deadline_before={_d(2)}").json["meta"]["total"] == 1
    page = api.get("/api/internships?per_page=3&page=2&sort=company").json
    assert page["meta"]["pages"] == 2 and len(page["data"]) == 1 and page["data"][0]["company"] == "StartupX"
    assert api.get("/api/internships?status=bogus").status_code == 400
    assert api.get("/api/internships?per_page=1000").status_code == 400


def test_stats(api):
    _create(api, company="A", status="applied", stipend=10000)
    _create(api, company="B", status="interview", stipend=30000)
    _create(api, company="C", status="selected")
    _create(api, company="D", status="rejected")
    _create(api, company="E", status="saved", deadline=_d(2))
    _create(api, company="F", status="saved", deadline=_d(-3))
    s = api.get("/api/internships/stats").json["data"]
    assert s["total"] == 6 and s["applied"] == 4
    assert s["by_status"]["saved"] == 2 and s["by_status"]["shortlisted"] == 0
    assert s["offer_rate"] == 25.0 and s["interview_rate"] == 50.0 and s["response_rate"] == 75.0
    assert s["avg_stipend"] == 20000 and s["max_stipend"] == 30000
    assert [u["company"] for u in s["upcoming_deadlines"]] == ["E"] and s["missed_deadlines"] == 1
