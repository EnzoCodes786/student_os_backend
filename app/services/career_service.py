"""Internship, interview, project and skill analytics."""
from collections import Counter
from datetime import date, datetime, timedelta

from app.extensions import db
from app.models import (
    Internship, InternshipStatusChange, Interview, Milestone, Project, ProjectHistory, Skill,
    SkillProgressLog,
)
from app.models.career import INTERNSHIP_STATUSES, PROJECT_STATUSES, SKILL_CATEGORIES
from app.utils.helpers import pct, utcnow

# ---------------- Internships ----------------

def record_status_change(internship: Internship, old_status):
    db.session.add(InternshipStatusChange(internship_id=internship.id, from_status=old_status,
                                          to_status=internship.status, changed_at=utcnow()))


def internship_stats(user_id, today=None) -> dict:
    today = today or date.today()
    items = db.session.execute(db.select(Internship).filter_by(user_id=user_id)).scalars().all()
    by_status = {s: 0 for s in INTERNSHIP_STATUSES}
    by_status.update(Counter(i.status for i in items))
    applied = [i for i in items if i.status != "saved"]
    progressed = [i for i in applied if i.status in ("shortlisted", "interview", "selected")]
    stipends = [i.stipend for i in items if i.stipend]
    monthly = Counter(i.application_date.strftime("%Y-%m") for i in items if i.application_date)
    upcoming = sorted([i for i in items if i.deadline and today <= i.deadline <= today + timedelta(days=7)
                       and i.status == "saved"], key=lambda i: i.deadline)
    return {
        "total": len(items),
        "by_status": by_status,
        "by_type": dict(Counter(i.internship_type for i in items)),
        "applied": len(applied),
        "response_rate": pct(len(progressed) + by_status["rejected"], len(applied)),
        "shortlist_rate": pct(len(progressed), len(applied)),
        "interview_rate": pct(by_status["interview"] + by_status["selected"], len(applied)),
        "offer_rate": pct(by_status["selected"], len(applied)),
        "avg_stipend": round(sum(stipends) / len(stipends), 2) if stipends else None,
        "max_stipend": max(stipends) if stipends else None,
        "applications_per_month": dict(sorted(monthly.items())),
        "upcoming_deadlines": [{"id": i.id, "company": i.company, "role": i.role,
                                "deadline": i.deadline.isoformat(),
                                "days_left": (i.deadline - today).days} for i in upcoming],
        "missed_deadlines": sum(1 for i in items if i.status == "saved" and i.deadline and i.deadline < today),
        "top_companies": [c for c, _ in Counter(i.company for i in items).most_common(5)],
    }

# ---------------- Interviews ----------------

def interview_stats(user_id) -> dict:
    items = db.session.execute(db.select(Interview).filter_by(user_id=user_id)).scalars().all()
    now = utcnow()
    decided = [i for i in items if i.result in ("passed", "failed")]
    upcoming = sorted([i for i in items if i.interview_date >= now and i.result == "pending"],
                      key=lambda i: i.interview_date)
    return {
        "total": len(items),
        "by_result": dict(Counter(i.result for i in items)),
        "by_round_type": dict(Counter(i.round_type for i in items)),
        "pass_rate": pct(sum(1 for i in decided if i.result == "passed"), len(decided)),
        "upcoming": [{"id": i.id, "company": i.company, "position": i.position,
                      "round_name": i.round_name, "interview_date": i.interview_date.isoformat()}
                     for i in upcoming[:10]],
        "questions_logged": sum(len(i.questions_asked or []) for i in items),
        "companies": sorted({i.company for i in items}),
    }

# ---------------- Projects ----------------

def project_progress(project: Project) -> dict:
    total = len(project.milestones)
    done = sum(1 for m in project.milestones if m.is_completed)
    if project.status == "completed":
        percent = 100.0
    elif total:
        percent = round(done * 100.0 / total, 2)
    else:
        percent = float(project.manual_progress or 0)
    today = date.today()
    overdue = [m.id for m in project.milestones if not m.is_completed and m.due_date and m.due_date < today]
    return {"completion_percentage": percent, "milestones_total": total, "milestones_completed": done,
            "overdue_milestones": len(overdue),
            "source": "status" if project.status == "completed" else ("milestones" if total else "manual")}


def log_project(project: Project, action: str, details=None):
    db.session.add(ProjectHistory(project_id=project.id, action=action, details=details or {},
                                  created_at=utcnow()))


def diff_changes(obj, data: dict) -> dict:
    changes = {}
    for key, new in data.items():
        old = getattr(obj, key)
        if old != new:
            changes[key] = {"from": _jsonable(old), "to": _jsonable(new)}
    return changes


def _jsonable(v):
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def toggle_milestone(m: Milestone, completed: bool):
    if completed and not m.is_completed:
        m.completed_at = utcnow()
    elif not completed:
        m.completed_at = None
    m.is_completed = completed


def project_stats(user_id) -> dict:
    projects = db.session.execute(db.select(Project).filter_by(user_id=user_id)).scalars().all()
    by_status = {s: 0 for s in PROJECT_STATUSES}
    by_status.update(Counter(p.status for p in projects))
    progress = [project_progress(p)["completion_percentage"] for p in projects if p.status != "archived"]
    tech = Counter(t.lower() for p in projects for t in (p.tech_stack or []))
    return {
        "total": len(projects),
        "by_status": by_status,
        "average_completion": round(sum(progress) / len(progress), 2) if progress else None,
        "with_github": sum(1 for p in projects if p.github_url),
        "deployed": sum(1 for p in projects if p.deployment_url),
        "top_technologies": dict(tech.most_common(10)),
        "milestones_completed": sum(1 for p in projects for m in p.milestones if m.is_completed),
        "milestones_total": sum(len(p.milestones) for p in projects),
    }

# ---------------- Skills ----------------

ROLE_SKILL_TEMPLATES = {
    "backend": {"python": 4, "sql": 4, "rest_api": 4, "git": 3, "docker": 3, "linux": 3,
                "data_structures": 4, "system_design": 3, "postgresql": 3, "testing": 3},
    "frontend": {"javascript": 4, "typescript": 3, "react": 4, "html": 4, "css": 4, "git": 3,
                 "testing": 3, "rest_api": 3, "accessibility": 2},
    "fullstack": {"javascript": 4, "react": 3, "python": 3, "sql": 3, "rest_api": 4, "git": 3,
                  "docker": 3, "html": 3, "css": 3, "system_design": 2},
    "data_science": {"python": 4, "sql": 4, "statistics": 4, "pandas": 4, "numpy": 3,
                     "machine_learning": 3, "data_visualization": 3, "git": 2},
    "machine_learning": {"python": 4, "machine_learning": 4, "deep_learning": 3, "statistics": 4,
                         "linear_algebra": 3, "pytorch": 3, "sql": 3, "git": 3},
    "devops": {"linux": 4, "docker": 4, "kubernetes": 3, "ci_cd": 4, "aws": 3, "git": 4,
               "bash": 3, "terraform": 3, "networking": 3},
    "sde": {"data_structures": 4, "algorithms": 4, "oop": 4, "dbms": 3, "operating_systems": 3,
            "computer_networks": 3, "git": 3, "system_design": 2, "sql": 3},
}


def skill_key(name: str) -> str:
    return "_".join(name.strip().lower().replace("-", " ").replace("/", " ").split())


def skill_out_extra(skill: Skill) -> dict:
    hours = sum(l.hours_spent for l in skill.progress_logs)
    return {"gap": max(0, skill.target_proficiency - skill.proficiency),
            "total_hours": round(hours, 2), "log_count": len(skill.progress_logs),
            "last_practiced": max((l.log_date for l in skill.progress_logs), default=None)}


def skill_gaps(user_id, role=None) -> dict:
    skills = db.session.execute(db.select(Skill).filter_by(user_id=user_id)).scalars().all()
    by_key = {skill_key(s.name): s for s in skills}
    own_gaps = sorted(
        [{"skill_id": s.id, "name": s.name, "category": s.category, "proficiency": s.proficiency,
          "target": s.target_proficiency, "gap": s.target_proficiency - s.proficiency}
         for s in skills if s.target_proficiency > s.proficiency],
        key=lambda g: -g["gap"])
    result = {"target_gaps": own_gaps, "role": role, "role_readiness": None,
              "missing_for_role": [], "below_required_for_role": [],
              "available_roles": sorted(ROLE_SKILL_TEMPLATES)}
    if role:
        template = ROLE_SKILL_TEMPLATES[role]
        achieved = 0.0
        for key, required in template.items():
            s = by_key.get(key)
            if s is None:
                result["missing_for_role"].append({"skill": key, "required_level": required})
            else:
                achieved += min(s.proficiency, required) / required
                if s.proficiency < required:
                    result["below_required_for_role"].append(
                        {"skill": s.name, "current": s.proficiency, "required_level": required})
        result["role_readiness"] = round(achieved * 100 / len(template), 2)
    return result


def skill_stats(user_id) -> dict:
    skills = db.session.execute(db.select(Skill).filter_by(user_id=user_id)).scalars().all()
    logs = db.session.execute(db.select(SkillProgressLog).filter_by(user_id=user_id)).scalars().all()
    by_cat = {}
    for c in SKILL_CATEGORIES:
        items = [s for s in skills if s.category == c]
        if items:
            by_cat[c] = {"count": len(items),
                         "avg_proficiency": round(sum(s.proficiency for s in items) / len(items), 2)}
    month_ago = date.today() - timedelta(days=30)
    return {
        "total": len(skills),
        "avg_proficiency": round(sum(s.proficiency for s in skills) / len(skills), 2) if skills else None,
        "by_category": by_cat,
        "proficiency_distribution": {str(k): v for k, v in sorted(Counter(s.proficiency for s in skills).items())},
        "skills_at_target": sum(1 for s in skills if s.proficiency >= s.target_proficiency),
        "learning_hours_total": round(sum(l.hours_spent for l in logs), 2),
        "learning_hours_last_30_days": round(sum(l.hours_spent for l in logs if l.log_date >= month_ago), 2),
        "top_skills": [{"name": s.name, "proficiency": s.proficiency}
                       for s in sorted(skills, key=lambda s: -s.proficiency)[:5]],
    }
