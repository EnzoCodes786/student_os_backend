from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from app.extensions import db
from app.models import Assessment, Semester, Subject
from app.schemas.academic import AssessmentSchema, SemesterSchema, SubjectSchema
from app.services import academic_service as svc
from app.utils.errors import APIError
from app.utils.helpers import apply_updates, current_user_id, float_arg, get_owned_or_404, load
from app.utils.openapi import doc
from app.utils.responses import created, success

bp = Blueprint("academics", __name__, url_prefix="/api/academics")
bp.before_request(jwt_required()(lambda: None))

semester_schema = SemesterSchema()
subject_schema = SubjectSchema()
assessment_schema = AssessmentSchema()


def _subject_out(subject):
    return {**subject_schema.dump(subject), "evaluation": svc.evaluate_subject(subject)}


def _set_current(semester):
    if semester.is_current:
        db.session.execute(
            db.update(Semester).where(Semester.user_id == semester.user_id,
                                      Semester.id != semester.id).values(is_current=False))


# ---------- Semesters ----------
@bp.get("/semesters")
def list_semesters():
    """List semesters with SGPA."""
    sems = svc.user_semesters(current_user_id())
    return success([{**semester_schema.dump(s), "sgpa": svc.semester_result(s)["sgpa"],
                     "subject_count": len(s.subjects)} for s in sems])


@bp.post("/semesters")
@doc(body=SemesterSchema)
def create_semester():
    """Create a semester."""
    data = load(semester_schema)
    sem = Semester(user_id=current_user_id(), **data)
    db.session.add(sem)
    db.session.flush()
    _set_current(sem)
    db.session.commit()
    return created(semester_schema.dump(sem))


@bp.get("/semesters/<int:semester_id>")
def get_semester(semester_id):
    """Get a semester with its subjects and evaluations."""
    sem = get_owned_or_404(Semester, semester_id)
    return success({**semester_schema.dump(sem), "subjects": [_subject_out(s) for s in sem.subjects]})


@bp.patch("/semesters/<int:semester_id>")
@doc(body=SemesterSchema)
def update_semester(semester_id):
    """Update a semester."""
    sem = get_owned_or_404(Semester, semester_id)
    apply_updates(sem, load(semester_schema, partial=True))
    if sem.start_date and sem.end_date and sem.end_date < sem.start_date:
        raise APIError("end_date must be on or after start_date", 422, "VALIDATION_ERROR")
    _set_current(sem)
    db.session.commit()
    return success(semester_schema.dump(sem), "Semester updated")


@bp.delete("/semesters/<int:semester_id>")
def delete_semester(semester_id):
    """Delete a semester and all its subjects, assessments and attendance."""
    db.session.delete(get_owned_or_404(Semester, semester_id))
    db.session.commit()
    return success(None, "Semester deleted")


@bp.get("/semesters/<int:semester_id>/result")
def semester_result(semester_id):
    """Semester result: per-subject grades, SGPA, credits, backlogs."""
    return success(svc.semester_result(get_owned_or_404(Semester, semester_id)))


# ---------- Subjects ----------
@bp.get("/subjects")
@doc(query={"semester_id": "Filter by semester"})
def list_subjects():
    """List all subjects (optionally by semester)."""
    stmt = db.select(Subject).filter_by(user_id=current_user_id()).order_by(Subject.semester_id, Subject.id)
    if request.args.get("semester_id"):
        stmt = stmt.filter_by(semester_id=request.args.get("semester_id", type=int))
    return success([_subject_out(s) for s in db.session.execute(stmt).scalars()])


@bp.post("/semesters/<int:semester_id>/subjects")
@doc(body=SubjectSchema)
def create_subject(semester_id):
    """Add a subject to a semester."""
    sem = get_owned_or_404(Semester, semester_id)
    subject = Subject(user_id=sem.user_id, semester_id=sem.id, **load(subject_schema))
    subject.internal_max = subject.internal_max if subject.internal_max is not None else 40
    subject.external_max = subject.external_max if subject.external_max is not None else 60
    svc.validate_subject_marks(subject)
    db.session.add(subject)
    db.session.commit()
    return created(_subject_out(subject))


@bp.get("/subjects/<int:subject_id>")
def get_subject(subject_id):
    """Get a subject with assessments and evaluation."""
    s = get_owned_or_404(Subject, subject_id)
    return success({**_subject_out(s), "assessments": assessment_schema.dump(s.assessments, many=True)})


@bp.patch("/subjects/<int:subject_id>")
@doc(body=SubjectSchema)
def update_subject(subject_id):
    """Update subject details or marks."""
    s = get_owned_or_404(Subject, subject_id)
    apply_updates(s, load(subject_schema, partial=True))
    svc.validate_subject_marks(s)
    db.session.commit()
    return success(_subject_out(s), "Subject updated")


@bp.delete("/subjects/<int:subject_id>")
def delete_subject(subject_id):
    """Delete a subject."""
    db.session.delete(get_owned_or_404(Subject, subject_id))
    db.session.commit()
    return success(None, "Subject deleted")


# ---------- Internal assessments ----------
@bp.get("/subjects/<int:subject_id>/assessments")
def list_assessments(subject_id):
    """List internal assessments of a subject."""
    s = get_owned_or_404(Subject, subject_id)
    return success(assessment_schema.dump(s.assessments, many=True))


@bp.post("/subjects/<int:subject_id>/assessments")
@doc(body=AssessmentSchema)
def create_assessment(subject_id):
    """Add an internal assessment (quiz, midterm, assignment ...)."""
    s = get_owned_or_404(Subject, subject_id)
    a = Assessment(user_id=s.user_id, subject_id=s.id, **load(assessment_schema))
    db.session.add(a)
    db.session.commit()
    return created(assessment_schema.dump(a))


@bp.get("/assessments/<int:assessment_id>")
def get_assessment(assessment_id):
    """Get an assessment."""
    return success(assessment_schema.dump(get_owned_or_404(Assessment, assessment_id)))


@bp.patch("/assessments/<int:assessment_id>")
@doc(body=AssessmentSchema)
def update_assessment(assessment_id):
    """Update an assessment."""
    a = get_owned_or_404(Assessment, assessment_id)
    apply_updates(a, load(assessment_schema, partial=True))
    if a.marks_obtained is not None and a.marks_obtained > a.max_marks:
        raise APIError("marks_obtained cannot exceed max_marks", 422, "VALIDATION_ERROR")
    db.session.commit()
    return success(assessment_schema.dump(a), "Assessment updated")


@bp.delete("/assessments/<int:assessment_id>")
def delete_assessment(assessment_id):
    """Delete an assessment."""
    db.session.delete(get_owned_or_404(Assessment, assessment_id))
    db.session.commit()
    return success(None, "Assessment deleted")


# ---------- Analytics ----------
@bp.get("/cgpa")
def cgpa():
    """CGPA summary across all semesters."""
    return success(svc.cgpa_summary(current_user_id()))


@bp.get("/cgpa/target")
@doc(query={"target": "Target CGPA (0-10)", "upcoming_credits": "Credits in remaining semester(s)"})
def cgpa_target():
    """SGPA required in upcoming credits to reach a target CGPA."""
    target = float_arg("target", None, 0, 10)
    credits = float_arg("upcoming_credits", None, 0.5, 500)
    if target is None or credits is None:
        raise APIError("Query parameters 'target' and 'upcoming_credits' are required", 400, "INVALID_QUERY")
    return success(svc.required_sgpa(current_user_id(), target, credits))


@bp.get("/performance/semesters")
def performance_semesters():
    """Semester-wise performance and SGPA trend."""
    return success(svc.semester_performance(current_user_id()))


@bp.get("/performance/subjects")
def performance_subjects():
    """Subject-wise performance, strongest/weakest subjects and grade distribution."""
    return success(svc.subject_performance(current_user_id()))


@bp.get("/history")
def history():
    """Complete academic history."""
    return success(svc.academic_history(current_user_id()))
