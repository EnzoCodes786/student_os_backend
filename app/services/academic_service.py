"""Academic calculations: grades, SGPA, CGPA, performance and history.

Grading uses the common 10-point scale (UGC / most Indian universities):
    >=90 O(10)  >=80 A+(9)  >=70 A(8)  >=60 B+(7)  >=50 B(6)  >=45 C(5)  >=40 P(4)  else F(0)
SGPA = sum(credits_i * gp_i) / sum(credits_i) over graded subjects of a semester.
CGPA = credit-weighted mean grade point across all graded subjects of all semesters.
Zero-credit subjects (audit courses) are shown but never affect SGPA/CGPA.
"""
from app.extensions import db
from app.models import Semester, Subject
from app.utils.errors import APIError

GRADE_SCALE = [(90, "O", 10), (80, "A+", 9), (70, "A", 8), (60, "B+", 7),
               (50, "B", 6), (45, "C", 5), (40, "P", 4), (0, "F", 0)]
GP_TO_LETTER = {gp: letter for _, letter, gp in GRADE_SCALE}
WEAK_GRADE_POINT = 6  # grades below B (C, P, F) mark a weak subject


def grade_for_percentage(percentage: float):
    for threshold, letter, gp in GRADE_SCALE:
        if percentage >= threshold:
            return letter, gp
    return "F", 0


def letter_for_gp(gp: float):
    # For official grade points that don't match the scale exactly, use the nearest lower grade.
    for _, letter, scale_gp in GRADE_SCALE:
        if gp >= scale_gp:
            return letter
    return "F"


def internal_from_assessments(subject: Subject):
    graded = [a for a in subject.assessments if a.marks_obtained is not None]
    if not graded:
        return None
    obtained = sum(a.marks_obtained for a in graded)
    maximum = sum(a.max_marks for a in graded)
    if maximum <= 0:
        return None
    return round(obtained / maximum * subject.internal_max, 2)


def validate_subject_marks(subject: Subject):
    if subject.internal_marks is not None and subject.internal_marks > subject.internal_max:
        raise APIError("internal_marks cannot exceed internal_max", 422, "VALIDATION_ERROR",
                       {"internal_marks": ["Exceeds internal_max"]})
    if subject.external_marks is not None and subject.external_marks > subject.external_max:
        raise APIError("external_marks cannot exceed external_max", 422, "VALIDATION_ERROR",
                       {"external_marks": ["Exceeds external_max"]})
    if subject.internal_max + subject.external_max <= 0:
        raise APIError("internal_max + external_max must be greater than 0", 422, "VALIDATION_ERROR")


def evaluate_subject(subject: Subject) -> dict:
    internal = subject.internal_marks
    internal_source = "entered"
    if internal is None:
        internal = internal_from_assessments(subject)
        internal_source = "assessments" if internal is not None else None

    total_max = subject.internal_max + subject.external_max
    result = {
        "internal_marks": internal,
        "internal_source": internal_source,
        "internal_percentage": round(internal / subject.internal_max * 100, 2)
        if internal is not None and subject.internal_max else None,
        "external_marks": subject.external_marks,
        "total_marks": None,
        "total_max": total_max,
        "percentage": None,
        "grade": None,
        "grade_point": None,
        "grade_source": None,
        "status": "pending",
        "credits": subject.credits,
    }
    if subject.external_marks is not None or (subject.external_max == 0 and internal is not None):
        total = (internal or 0) + (subject.external_marks or 0)
        percentage = round(total / total_max * 100, 2) if total_max else 0
        letter, gp = grade_for_percentage(percentage)
        result.update(total_marks=round(total, 2), percentage=percentage, grade=letter,
                      grade_point=gp, grade_source="computed")
    if subject.grade_point is not None:  # official grade overrides computed
        result.update(grade_point=subject.grade_point, grade=letter_for_gp(subject.grade_point),
                      grade_source="official")
    if result["grade_point"] is not None:
        result["status"] = "passed" if result["grade_point"] > 0 else "failed"
    return result


def _weighted(evaluations):
    graded = [e for e in evaluations if e["grade_point"] is not None and e["credits"] > 0]
    credits = sum(e["credits"] for e in graded)
    points = sum(e["credits"] * e["grade_point"] for e in graded)
    return points, credits, graded


def semester_result(semester: Semester) -> dict:
    subjects = []
    for s in semester.subjects:
        subjects.append({"id": s.id, "name": s.name, "code": s.code, **evaluate_subject(s)})
    points, credits, graded = _weighted(subjects)
    pct_values = [e["percentage"] for e in subjects if e["percentage"] is not None]
    return {
        "semester_id": semester.id,
        "number": semester.number,
        "name": semester.name,
        "sgpa": round(points / credits, 2) if credits else None,
        "total_credits": sum(s.credits for s in semester.subjects),
        "graded_credits": credits,
        "credits_earned": sum(e["credits"] for e in graded if e["grade_point"] > 0),
        "grade_points_total": round(points, 2),
        "average_percentage": round(sum(pct_values) / len(pct_values), 2) if pct_values else None,
        "subjects_total": len(subjects),
        "subjects_graded": len([e for e in subjects if e["grade_point"] is not None]),
        "backlogs": len([e for e in subjects if e["status"] == "failed"]),
        "is_complete": bool(subjects) and all(e["grade_point"] is not None for e in subjects),
        "subjects": subjects,
    }


def user_semesters(user_id):
    return db.session.execute(
        db.select(Semester).filter_by(user_id=user_id).order_by(Semester.number)
    ).scalars().all()


def cgpa_summary(user_id) -> dict:
    results = [semester_result(s) for s in user_semesters(user_id)]
    total_points = sum(r["grade_points_total"] for r in results)
    total_credits = sum(r["graded_credits"] for r in results)
    return {
        "cgpa": round(total_points / total_credits, 2) if total_credits else None,
        "total_graded_credits": total_credits,
        "credits_earned": sum(r["credits_earned"] for r in results),
        "semesters_counted": len([r for r in results if r["sgpa"] is not None]),
        "active_backlogs": sum(r["backlogs"] for r in results),
        "percentage_equivalent": round(total_points / total_credits * 9.5, 2) if total_credits else None,
        "semesters": [{"semester_id": r["semester_id"], "number": r["number"], "sgpa": r["sgpa"],
                       "graded_credits": r["graded_credits"]} for r in results],
    }


def semester_performance(user_id) -> list:
    """Semester-wise SGPA with change vs previous semester and running CGPA."""
    out, prev, cum_points, cum_credits = [], None, 0.0, 0.0
    for sem in user_semesters(user_id):
        r = semester_result(sem)
        cum_points += r["grade_points_total"]
        cum_credits += r["graded_credits"]
        change = round(r["sgpa"] - prev, 2) if r["sgpa"] is not None and prev is not None else None
        out.append({
            "semester_id": r["semester_id"], "number": r["number"], "name": r["name"],
            "sgpa": r["sgpa"], "sgpa_change": change,
            "trend": None if change is None else ("up" if change > 0 else "down" if change < 0 else "stable"),
            "cumulative_cgpa": round(cum_points / cum_credits, 2) if cum_credits else None,
            "average_percentage": r["average_percentage"], "credits_earned": r["credits_earned"],
            "backlogs": r["backlogs"], "is_complete": r["is_complete"],
        })
        if r["sgpa"] is not None:
            prev = r["sgpa"]
    return out


def subject_performance(user_id) -> dict:
    rows = []
    for sem in user_semesters(user_id):
        for s in sem.subjects:
            e = evaluate_subject(s)
            rows.append({"id": s.id, "name": s.name, "code": s.code, "semester_number": sem.number,
                         "credits": s.credits, "percentage": e["percentage"],
                         "internal_percentage": e["internal_percentage"], "grade": e["grade"],
                         "grade_point": e["grade_point"], "status": e["status"]})
    graded = [r for r in rows if r["grade_point"] is not None]
    by_score = sorted(graded, key=lambda r: (r["grade_point"], r["percentage"] or 0))
    weak = [r for r in rows
            if (r["grade_point"] is not None and r["grade_point"] < WEAK_GRADE_POINT)
            or (r["grade_point"] is None and r["internal_percentage"] is not None
                and r["internal_percentage"] < 50)]
    distribution = {}
    for r in graded:
        distribution[r["grade"]] = distribution.get(r["grade"], 0) + 1
    return {
        "subjects": rows,
        "strongest": list(reversed(by_score[-3:])),
        "weakest": by_score[:3],
        "weak_subjects": weak,
        "grade_distribution": distribution,
    }


def academic_history(user_id) -> dict:
    return {
        "summary": cgpa_summary(user_id),
        "semesters": [semester_result(s) for s in user_semesters(user_id)],
    }


def required_sgpa(user_id, target_cgpa: float, upcoming_credits: float) -> dict:
    summary = cgpa_summary(user_id)
    points = sum(s["sgpa"] * s["graded_credits"] for s in summary["semesters"] if s["sgpa"] is not None)
    credits = summary["total_graded_credits"]
    needed = (target_cgpa * (credits + upcoming_credits) - points) / upcoming_credits
    return {
        "current_cgpa": summary["cgpa"],
        "target_cgpa": target_cgpa,
        "upcoming_credits": upcoming_credits,
        "required_sgpa": round(needed, 2),
        "achievable": needed <= 10,
        "already_secured": needed <= 0,
    }
