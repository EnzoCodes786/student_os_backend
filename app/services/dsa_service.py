"""DSA practice statistics: topics, difficulty, activity, streaks and revision scheduling."""
from collections import Counter, defaultdict
from datetime import date, timedelta

from app.extensions import db
from app.models import DSAProblem, DSARevision
from app.models.dsa import DIFFICULTIES
from app.utils.helpers import pct

CORE_TOPICS = ("arrays", "strings", "hashing", "two_pointers", "sliding_window", "binary_search",
               "linked_list", "stack", "queue", "recursion", "backtracking", "trees",
               "binary_search_tree", "heap", "graphs", "dynamic_programming", "greedy",
               "bit_manipulation", "trie", "math")
# Spaced-repetition intervals (days) indexed by number of completed revisions.
REVISION_INTERVALS = (3, 7, 14, 30, 60)


def normalize_topic(topic: str) -> str:
    return "_".join(topic.strip().lower().replace("-", " ").split())


def _problems(user_id):
    return db.session.execute(db.select(DSAProblem).filter_by(user_id=user_id)).scalars().all()


def _revisions(user_id):
    return db.session.execute(db.select(DSARevision).filter_by(user_id=user_id)).scalars().all()


def activity_dates(user_id) -> set:
    dates = {p.solved_date for p in _problems(user_id)}
    dates |= {r.revised_on for r in _revisions(user_id)}
    return dates


def streaks(dates: set, today: date = None) -> dict:
    today = today or date.today()
    if not dates:
        return {"current_streak": 0, "longest_streak": 0, "last_active": None, "active_days": 0}
    ordered = sorted(dates)
    longest = run = 1
    for prev, cur in zip(ordered, ordered[1:]):
        run = run + 1 if (cur - prev).days == 1 else 1
        longest = max(longest, run)
    # Current streak counts back from today, or from yesterday if nothing logged yet today.
    anchor = today if today in dates else today - timedelta(days=1)
    current = 0
    while anchor in dates:
        current += 1
        anchor -= timedelta(days=1)
    return {"current_streak": current, "longest_streak": longest,
            "last_active": ordered[-1].isoformat(), "active_days": len(ordered)}


def next_revision_due(problem: DSAProblem):
    if problem.revision_status in ("mastered", "not_required"):
        return None
    idx = min(problem.revision_count, len(REVISION_INTERVALS) - 1)
    base = problem.last_revised_on or problem.solved_date
    return base + timedelta(days=REVISION_INTERVALS[idx])


def due_revisions(user_id, today=None):
    today = today or date.today()
    out = []
    for p in _problems(user_id):
        due = next_revision_due(p)
        if due and due <= today:
            out.append((p, due))
    out.sort(key=lambda x: x[1])
    return out


def topic_stats(user_id) -> list:
    groups = defaultdict(list)
    for p in _problems(user_id):
        groups[p.topic].append(p)
    rows = []
    for topic, items in groups.items():
        diff = Counter(p.difficulty for p in items)
        times = [p.time_taken_minutes for p in items if p.time_taken_minutes]
        rows.append({
            "topic": topic,
            "solved": len(items),
            "easy": diff.get("easy", 0), "medium": diff.get("medium", 0), "hard": diff.get("hard", 0),
            "avg_time_minutes": round(sum(times) / len(times), 1) if times else None,
            "pending_revisions": sum(1 for p in items if p.revision_status == "pending"),
            "mastered": sum(1 for p in items if p.revision_status == "mastered"),
        })
    rows.sort(key=lambda r: -r["solved"])
    return rows


def difficulty_stats(user_id) -> list:
    problems = _problems(user_id)
    total = len(problems)
    rows = []
    for d in DIFFICULTIES:
        items = [p for p in problems if p.difficulty == d]
        times = [p.time_taken_minutes for p in items if p.time_taken_minutes]
        rows.append({"difficulty": d, "solved": len(items), "percentage": pct(len(items), total) or 0,
                     "avg_time_minutes": round(sum(times) / len(times), 1) if times else None})
    return rows


def daily_activity(user_id, days=30, today=None) -> list:
    today = today or date.today()
    start = today - timedelta(days=days - 1)
    solved = Counter(p.solved_date for p in _problems(user_id) if p.solved_date >= start)
    revised = Counter(r.revised_on for r in _revisions(user_id) if r.revised_on >= start)
    return [{"date": (start + timedelta(days=i)).isoformat(),
             "solved": solved.get(start + timedelta(days=i), 0),
             "revised": revised.get(start + timedelta(days=i), 0)} for i in range(days)]


def weekly_activity(user_id, weeks=12, today=None) -> list:
    today = today or date.today()
    this_monday = today - timedelta(days=today.weekday())
    start = this_monday - timedelta(weeks=weeks - 1)
    solved, revised = Counter(), Counter()
    for p in _problems(user_id):
        if p.solved_date >= start:
            solved[p.solved_date - timedelta(days=p.solved_date.weekday())] += 1
    for r in _revisions(user_id):
        if r.revised_on >= start:
            revised[r.revised_on - timedelta(days=r.revised_on.weekday())] += 1
    out = []
    for i in range(weeks):
        wk = start + timedelta(weeks=i)
        out.append({"week_start": wk.isoformat(), "solved": solved.get(wk, 0), "revised": revised.get(wk, 0)})
    return out


def weak_topics(user_id) -> dict:
    """Heuristic: untouched core topics, thinly practised topics, and slow/unrevised topics."""
    stats = topic_stats(user_id)
    practised = {r["topic"] for r in stats}
    all_times = [r["avg_time_minutes"] for r in stats if r["avg_time_minutes"]]
    overall_avg = sum(all_times) / len(all_times) if all_times else None
    weak = []
    for r in stats:
        reasons = []
        if r["solved"] < 3:
            reasons.append("fewer than 3 problems solved")
        if r["solved"] >= 3 and r["medium"] + r["hard"] == 0:
            reasons.append("only easy problems solved")
        if overall_avg and r["avg_time_minutes"] and r["avg_time_minutes"] > overall_avg * 1.5:
            reasons.append("solving time well above your average")
        if r["solved"] and r["pending_revisions"] / r["solved"] > 0.6:
            reasons.append("most problems not yet revised")
        if reasons:
            weak.append({"topic": r["topic"], "solved": r["solved"], "reasons": reasons})
    return {"weak_topics": weak,
            "untouched_core_topics": [t for t in CORE_TOPICS if t not in practised]}


def overview(user_id) -> dict:
    problems = _problems(user_id)
    week_ago = date.today() - timedelta(days=6)
    platforms = Counter(p.platform for p in problems)
    languages = Counter(p.language for p in problems if p.language)
    times = [p.time_taken_minutes for p in problems if p.time_taken_minutes]
    revision_status = Counter(p.revision_status for p in problems)
    return {
        "total_solved": len(problems),
        "solved_last_7_days": sum(1 for p in problems if p.solved_date >= week_ago),
        "total_revisions": len(_revisions(user_id)),
        "revisions_due": len(due_revisions(user_id)),
        "avg_time_minutes": round(sum(times) / len(times), 1) if times else None,
        "by_difficulty": difficulty_stats(user_id),
        "by_platform": dict(platforms.most_common()),
        "by_language": dict(languages.most_common()),
        "revision_status": dict(revision_status),
        "topics_covered": len({p.topic for p in problems}),
        "core_topic_coverage": pct(len({p.topic for p in problems} & set(CORE_TOPICS)), len(CORE_TOPICS)) or 0,
        **streaks(activity_dates(user_id)),
    }
