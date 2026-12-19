"""AI feature layer: gather computed metrics -> prompt Gemini -> structured advice."""
import json

from flask import current_app

from app.ai import client, context, prompts
from app.extensions import db
from app.models import AIChatMessage, Project, User
from app.utils.helpers import get_owned_or_404

CHAT_HISTORY_LIMIT = 10
MAX_CONTEXT_CHARS = 30000


def _dumps(data) -> str:
    text = json.dumps(data, default=str, separators=(",", ":"))
    return text[:MAX_CONTEXT_CHARS]


def _run(feature: str, data: dict, extra: str = "") -> dict:
    client._client()  # fail fast (503) before doing any work if not configured
    raw = client.generate(prompts.feature_prompt(feature, _dumps(data), extra), prompts.BASE_SYSTEM,
                          json_output=True)
    return {"feature": feature, "model": current_app.config["GEMINI_MODEL"],
            "analysis": client.parse_json(raw), "metrics": data}


def career(user: User, target_role: str = None):
    data = {"profile": context.profile(user), **context.career(user.id)}
    extra = f"The student is targeting the role: {target_role}." if target_role else ""
    return _run("career", data, extra)


def dsa(user: User):
    return _run("dsa", {"profile": context.profile(user), **context.dsa(user.id)})


def academic(user: User):
    return _run("academic", {"profile": context.profile(user), **context.academic(user.id)})


def attendance(user: User):
    return _run("attendance", {"profile": context.profile(user), **context.attendance(user.id)})


def project(user: User, project_id: int = None, description: str = None):
    if project_id:
        p = get_owned_or_404(Project, project_id, user.id)
        data = {"profile": context.profile(user), "project": context.single_project(p)}
        extra = "Focus your review on this single project."
    elif description:
        data = {"profile": context.profile(user), "draft_project_idea": description[:4000],
                "skills": context.skills(user.id)["skills"]}
        extra = "The student is describing a project idea; evaluate and improve it."
    else:
        data = {"profile": context.profile(user), **context.projects(user.id)}
        extra = "Review the whole project portfolio."
    return _run("project", data, extra)


def productivity(user: User):
    return _run("productivity", {"profile": context.profile(user), **context.productivity(user.id)})


def chat(user: User, message: str) -> dict:
    client._client()  # 503 if not configured, before saving anything
    data, sections = context.chat_context(user, message)
    history = db.session.execute(
        db.select(AIChatMessage).filter_by(user_id=user.id)
        .order_by(AIChatMessage.id.desc()).limit(CHAT_HISTORY_LIMIT)
    ).scalars().all()
    history = [{"role": m.role, "content": m.content} for m in reversed(history)]
    reply = client.generate(prompts.chat_prompt(message, _dumps(data)), prompts.CHAT_SYSTEM,
                            history=history, temperature=0.7)
    db.session.add_all([AIChatMessage(user_id=user.id, role="user", content=message),
                        AIChatMessage(user_id=user.id, role="model", content=reply)])
    db.session.commit()
    return {"reply": reply, "context_used": sections, "model": current_app.config["GEMINI_MODEL"]}
