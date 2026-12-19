from app.models.academic import Assessment, Semester, Subject  # noqa: F401
from app.models.attendance import AttendanceRecord  # noqa: F401
from app.models.career import (  # noqa: F401
    Internship, InternshipStatusChange, Interview, Milestone, Project, ProjectHistory, Skill,
    SkillProgressLog,
)
from app.models.dsa import DSAProblem, DSARevision  # noqa: F401
from app.models.productivity import ActivityLog, AIChatMessage, Goal, Notification  # noqa: F401
from app.models.user import TokenBlocklist, User  # noqa: F401
