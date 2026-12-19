# Student OS — Backend

REST API for **Student OS**, an AI-powered platform for student academics, productivity and career development. Built with Flask, SQLAlchemy and Google Gemini.

## Features

| Module | Highlights |
|---|---|
| Authentication | Register, login (email or username), JWT access + refresh tokens, refresh rotation, logout with revocation, profile, change password (invalidates all other sessions), account deletion |
| Academics | Semesters, subjects, credits, internal/external marks, internal assessments, 10-point grading, **SGPA / CGPA**, semester and subject performance, history, target-CGPA calculator |
| Attendance | Present / absent / cancelled, bulk marking, subject-wise and overall %, **classes needed to reach a target**, classes you can skip, trends (day/week/month), weekday analytics |
| DSA tracker | Problem log, topic and difficulty stats, daily and weekly activity, **streaks**, revision history with spaced repetition (3/7/14/30/60 days), weak-topic detection |
| Internships | Application tracker with 6 statuses, status history, filtering, search, sorting, pagination, funnel stats (response/interview/offer rates) |
| Projects | Projects, milestones, completion %, GitHub and deployment links, full change history |
| Skills | Categories, proficiency 1–5, target levels, learning-hour logs, skill gaps against your own targets and 7 role templates |
| Goals and productivity | Daily, weekly and long-term goals, activity / study-hour logging, consistency, streaks, change vs the previous period |
| Interviews | Rounds, questions asked, prep notes, result, feedback, pass rate |
| Dashboard | One-call overview, plus a full analytics endpoint |
| Notifications | Auto-generated, de-duplicated reminders (deadlines, interviews, assessments, low attendance, goals), read/unread |
| AI (Gemini) | Career, DSA, academic, attendance, project and productivity assistants, plus context-aware chat with history |

## Architecture

```
Student_OS_Backend/
├── app/
│   ├── __init__.py        # app factory, SQLite FK pragma, CLI commands
│   ├── extensions.py      # db, migrate, jwt, bcrypt, cors, limiter
│   ├── models/            # SQLAlchemy models (20 tables)
│   ├── schemas/           # Marshmallow validation / serialisation
│   ├── services/          # business logic and analytics (all calculations live here)
│   ├── routes/            # thin Flask blueprints (one per module)
│   ├── ai/                # Gemini client, context builders, prompts, AI features
│   └── utils/             # responses, errors, helpers, JWT handlers, OpenAPI generator
├── migrations/            # Alembic migrations (Flask-Migrate)
├── tests/                 # pytest suite (74 tests)
├── config.py              # Development / Testing / Production configs
├── run.py                 # entry point (also the gunicorn target)
└── requirements.txt
```

**Design principles**
- Routes only parse input and shape output. All calculations are in `app/services/*`, and those services feed both the dashboard and the AI layer.
- Every user-owned row has a `user_id`. Records are always fetched with `get_owned_or_404(model, id)`, which returns **404** (not 403) for other users' data, so it never reveals that a record exists.
- Python computes the metrics and Gemini only interprets them. Gemini receives a JSON summary of the authenticated user's relevant data with no email or username. It has no database or tool access, and its output is never executed.

**Response format**
```json
{ "success": true,  "message": "OK", "data": { ... }, "meta": { "page": 1, "per_page": 20, "total": 42, "pages": 3 } }
{ "success": false, "message": "Validation failed", "code": "VALIDATION_ERROR", "errors": { "field": ["..."] } }
```
Status codes: 200, 201, 400 (bad query or JSON), 401 (auth), 404, 409 (duplicate), 422 (validation), 429 (rate limit), 502/503 (AI unavailable or not configured).

## Technology stack
Python 3.11+ · Flask 3.1 · Flask-SQLAlchemy 3.1 / SQLAlchemy 2 · Flask-Migrate (Alembic) · Flask-JWT-Extended · Flask-Bcrypt · Flask-CORS · Flask-Limiter · Marshmallow 3 · google-genai (Gemini) · python-dotenv · Gunicorn · PostgreSQL (prod) / SQLite (dev/test) · Pytest

## Installation

```bash
cd Student_OS_Backend
python -m venv venv
# Windows:      venv\Scripts\activate
# macOS/Linux:  source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
```

### Environment variables
| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Empty means SQLite at `instance/student_os.db`. Use `postgresql://user:pass@host:5432/db` for PostgreSQL. |
| `SECRET_KEY`, `JWT_SECRET_KEY` | Required in production; the app refuses to start without them |
| `GEMINI_API_KEY` | Optional. Without it, AI endpoints return `503 AI_NOT_CONFIGURED` and everything else works. |
| `GEMINI_MODEL` | Default `gemini-2.5-flash` |
| `APP_ENV` | `development` (default) / `production` |
| `AI_RATE_LIMIT`, `CORS_ORIGINS`, `JWT_ACCESS_MINUTES`, `JWT_REFRESH_DAYS`, `DEFAULT_ATTENDANCE_TARGET` | Optional tuning |

### Database setup and migrations
```bash
# Windows PowerShell: $env:FLASK_APP="run.py"   |   bash: export FLASK_APP=run.py
flask db upgrade                       # create / upgrade schema
flask db migrate -m "describe change"  # after changing models
flask db downgrade                     # roll back one revision
```

## Running
```bash
python run.py                                  # http://127.0.0.1:5000
# production (Linux):
APP_ENV=production gunicorn "run:app" -w 4 -b 0.0.0.0:8000
```
- Swagger UI: **http://127.0.0.1:5000/api/docs** · OpenAPI JSON: `/api/openapi.json`
- Scheduled jobs (cron): `flask generate-notifications` (daily reminders for all users) and `flask purge-tokens` (clean expired revoked tokens)

Quick check:
```bash
curl -X POST localhost:5000/api/auth/register -H "Content-Type: application/json" \
  -d '{"email":"me@example.com","username":"me","password":"Passw0rd123","full_name":"Me"}'
# then: -H "Authorization: Bearer <access_token>" on every other request
```

## Testing
```bash
python -m pytest            # uses an isolated in-memory SQLite database
```
Covers: registration/login/refresh/logout/revocation, auth protection, CRUD for every module, attendance maths (property test over thousands of inputs), SGPA/CGPA, DSA stats and streaks, internship filtering and stats, notifications, dashboard, **cross-user isolation**, and AI endpoints with a missing key plus a mocked Gemini.

## Calculation notes
- **Grades:** O≥90 (10), A+≥80 (9), A≥70 (8), B+≥60 (7), B≥50 (6), C≥45 (5), P≥40 (4), F (0). An official `grade_point` on a subject overrides the computed one.
- **SGPA** = Σ(credits × GP) / Σ credits over graded subjects. **CGPA** = credit-weighted across all semesters. Zero-credit subjects are excluded.
- **Internal marks:** if not entered, they are derived from graded assessments as (Σ obtained / Σ max) × internal_max.
- **Attendance:** cancelled classes are excluded from conducted classes. With 0 conducted, the percentage is `null`. Classes needed = ⌈(t·c − p)/(1 − t)⌉; a 100% target is unreachable after any absence.
- **Streaks:** consecutive days with a solved problem or a revision, counted back from today (or from yesterday if today has no activity yet).

## API endpoints
All endpoints except `auth/register`, `auth/login`, `health`, `openapi.json` and `docs` require `Authorization: Bearer <access_token>`. `auth/refresh` takes the **refresh** token. List endpoints support `page`, `per_page` (≤100) and `sort=field` / `sort=-field`. See Swagger for request bodies.

**Total: 126 endpoints.**

### academics
| Method | Path | Description |
|---|---|---|
| GET | `/api/academics/assessments/<int:assessment_id>` | Get an assessment. |
| PATCH | `/api/academics/assessments/<int:assessment_id>` | Update an assessment. |
| DELETE | `/api/academics/assessments/<int:assessment_id>` | Delete an assessment. |
| GET | `/api/academics/cgpa` | CGPA summary across all semesters. |
| GET | `/api/academics/cgpa/target` | SGPA required in upcoming credits to reach a target CGPA. |
| GET | `/api/academics/history` | Complete academic history. |
| GET | `/api/academics/performance/semesters` | Semester-wise performance and SGPA trend. |
| GET | `/api/academics/performance/subjects` | Subject-wise performance, strongest/weakest subjects and grade distribution. |
| GET | `/api/academics/semesters` | List semesters with SGPA. |
| POST | `/api/academics/semesters` | Create a semester. |
| GET | `/api/academics/semesters/<int:semester_id>` | Get a semester with its subjects and evaluations. |
| PATCH | `/api/academics/semesters/<int:semester_id>` | Update a semester. |
| DELETE | `/api/academics/semesters/<int:semester_id>` | Delete a semester and all its subjects, assessments and attendance. |
| GET | `/api/academics/semesters/<int:semester_id>/result` | Semester result: per-subject grades, SGPA, credits, backlogs. |
| POST | `/api/academics/semesters/<int:semester_id>/subjects` | Add a subject to a semester. |
| GET | `/api/academics/subjects` | List all subjects (optionally by semester). |
| GET | `/api/academics/subjects/<int:subject_id>` | Get a subject with assessments and evaluation. |
| PATCH | `/api/academics/subjects/<int:subject_id>` | Update subject details or marks. |
| DELETE | `/api/academics/subjects/<int:subject_id>` | Delete a subject. |
| GET | `/api/academics/subjects/<int:subject_id>/assessments` | List internal assessments of a subject. |
| POST | `/api/academics/subjects/<int:subject_id>/assessments` | Add an internal assessment (quiz, midterm, assignment ...). |

### ai
| Method | Path | Description |
|---|---|---|
| POST | `/api/ai/academic` | AI Academic Assistant: weak subjects, trends, study improvements. |
| POST | `/api/ai/attendance` | AI Attendance Assistant: pattern explanation and suggestions. |
| POST | `/api/ai/career` | AI Career Assistant: career paths, missing skills, preparation areas. |
| POST | `/api/ai/chat` | Context-aware chat using the student's relevant data. |
| GET | `/api/ai/chat/history` | Chat history (oldest first). |
| DELETE | `/api/ai/chat/history` | Clear chat history. |
| POST | `/api/ai/dsa` | AI DSA Assistant: weak topics, strategies and a practice plan. |
| POST | `/api/ai/productivity` | AI Productivity Assistant: patterns and realistic improvements. |
| POST | `/api/ai/project` | AI Project Assistant: review one project, an idea, or the whole portfolio. |
| GET | `/api/ai/status` | Whether AI features are configured. |

### attendance
| Method | Path | Description |
|---|---|---|
| GET | `/api/attendance/analytics` | Attendance analytics: weekday patterns, absence streaks, best/worst subjects. |
| GET | `/api/attendance/records` | List attendance records (filterable, paginated). |
| POST | `/api/attendance/records` | Record attendance for one class (present / absent / cancelled). |
| GET | `/api/attendance/records/<int:record_id>` | Get an attendance record. |
| PATCH | `/api/attendance/records/<int:record_id>` | Update an attendance record (e.g. mark a class as cancelled). |
| DELETE | `/api/attendance/records/<int:record_id>` | Delete an attendance record. |
| POST | `/api/attendance/records/bulk` | Mark attendance for multiple subjects on one date (creates or updates). |
| GET | `/api/attendance/subjects/<int:subject_id>` | Attendance summary for one subject. |
| GET | `/api/attendance/summary` | Overall and subject-wise attendance with classes needed to reach target. |
| GET | `/api/attendance/trends` | Attendance trend series. |

### auth
| Method | Path | Description |
|---|---|---|
| POST | `/api/auth/change-password` | Change password; revokes the token used for this request. |
| POST | `/api/auth/login` | Log in with email or username; returns access and refresh tokens. |
| POST | `/api/auth/logout` | Revoke the current access token (and optionally a refresh_token in the body). |
| GET | `/api/auth/me` | Get the authenticated user's profile. |
| PATCH | `/api/auth/me` | Update profile fields. |
| DELETE | `/api/auth/me` | Delete the account and all associated data. |
| POST | `/api/auth/refresh` | Exchange a refresh token for a new access token (refresh token is rotated). |
| POST | `/api/auth/register` | Register a new student account. |

### dashboard
| Method | Path | Description |
|---|---|---|
| GET | `/api/dashboard` | Centralised dashboard across all modules. |
| GET | `/api/dashboard/analytics` | Detailed analytics from every module in one call. |

### dsa
| Method | Path | Description |
|---|---|---|
| GET | `/api/dsa/problems` | List solved problems (filter, search, sort, paginate). |
| POST | `/api/dsa/problems` | Log a solved problem. |
| GET | `/api/dsa/problems/<int:problem_id>` | Get a problem with its revision history. |
| PATCH | `/api/dsa/problems/<int:problem_id>` | Update a problem. |
| DELETE | `/api/dsa/problems/<int:problem_id>` | Delete a problem. |
| POST | `/api/dsa/problems/<int:problem_id>/revisions` | Record a revision of a problem (updates spaced-repetition schedule). |
| GET | `/api/dsa/problems/<int:problem_id>/revisions` | Revision history of a problem. |
| DELETE | `/api/dsa/revisions/<int:revision_id>` | Delete a revision entry. |
| GET | `/api/dsa/revisions/due` | Problems due for revision (spaced repetition: 3, 7, 14, 30, 60 days). |
| GET | `/api/dsa/stats` | Overall DSA statistics, solved count and streaks. |
| GET | `/api/dsa/stats/activity` | Daily and weekly activity series. |
| GET | `/api/dsa/stats/difficulty` | Difficulty-wise statistics. |
| GET | `/api/dsa/stats/streak` | Current and longest practice streak. |
| GET | `/api/dsa/stats/topics` | Topic-wise progress. |

### goals
| Method | Path | Description |
|---|---|---|
| GET | `/api/goals` | List goals (filter, sort, paginate). |
| POST | `/api/goals` | Create a daily, weekly or long-term goal. |
| GET | `/api/goals/<int:goal_id>` | Get a goal. |
| PATCH | `/api/goals/<int:goal_id>` | Update a goal (progress 100 auto-completes it). |
| DELETE | `/api/goals/<int:goal_id>` | Delete a goal. |
| POST | `/api/goals/<int:goal_id>/complete` | Mark a goal as completed. |
| PATCH | `/api/goals/<int:goal_id>/progress` | Set goal progress: {"progress": 0-100}. |
| GET | `/api/goals/stats` | Goal completion statistics by type. |

### internships
| Method | Path | Description |
|---|---|---|
| GET | `/api/internships` | List internship applications (filter, search, sort, paginate). |
| POST | `/api/internships` | Track a new internship application. |
| GET | `/api/internships/<int:internship_id>` | Get an internship application with status history. |
| PATCH | `/api/internships/<int:internship_id>` | Update an internship application. |
| DELETE | `/api/internships/<int:internship_id>` | Delete an internship application. |
| PATCH | `/api/internships/<int:internship_id>/status` | Change application status (logged in status history). |
| GET | `/api/internships/stats` | Application statistics: funnel, rates, stipends, deadlines. |

### interviews
| Method | Path | Description |
|---|---|---|
| GET | `/api/interviews` | List interviews (filter, sort, paginate). |
| POST | `/api/interviews` | Log an interview round. |
| GET | `/api/interviews/<int:interview_id>` | Get an interview. |
| PATCH | `/api/interviews/<int:interview_id>` | Update an interview (result, feedback, questions...). |
| DELETE | `/api/interviews/<int:interview_id>` | Delete an interview. |
| POST | `/api/interviews/<int:interview_id>/questions` | Append questions asked: {"questions": ["..."]}. |
| GET | `/api/interviews/stats` | Interview statistics and upcoming interviews. |

### meta
| Method | Path | Description |
|---|---|---|
| GET | `/api/docs` | Swagger UI. |
| GET | `/api/health` | Health check (database connectivity and AI configuration). |
| GET | `/api/openapi.json` | OpenAPI 3 specification. |

### notifications
| Method | Path | Description |
|---|---|---|
| GET | `/api/notifications` | List notifications (newest first). |
| POST | `/api/notifications` | Create a custom reminder. |
| DELETE | `/api/notifications/<int:notification_id>` | Delete a notification. |
| PATCH | `/api/notifications/<int:notification_id>/read` | Mark a notification as read. |
| PATCH | `/api/notifications/<int:notification_id>/unread` | Mark a notification as unread. |
| POST | `/api/notifications/generate` | Generate reminders (deadlines, interviews, academics, attendance, goals). |
| DELETE | `/api/notifications/read` | Delete all read notifications. |
| POST | `/api/notifications/read-all` | Mark all notifications as read. |
| GET | `/api/notifications/unread-count` | Number of unread notifications. |

### productivity
| Method | Path | Description |
|---|---|---|
| GET | `/api/productivity/activities` | List daily activity logs. |
| POST | `/api/productivity/activities` | Log an activity / study session. |
| GET | `/api/productivity/activities/<int:activity_id>` | Get an activity. |
| PATCH | `/api/productivity/activities/<int:activity_id>` | Update an activity. |
| DELETE | `/api/productivity/activities/<int:activity_id>` | Delete an activity. |
| GET | `/api/productivity/stats` | Productivity statistics: hours, consistency, patterns, change vs previous period. |
| GET | `/api/productivity/study-hours` | Daily study hours series. |

### projects
| Method | Path | Description |
|---|---|---|
| GET | `/api/projects` | List projects with progress. |
| POST | `/api/projects` | Create a project. |
| GET | `/api/projects/<int:project_id>` | Get a project with milestones and progress. |
| PATCH | `/api/projects/<int:project_id>` | Update project details or status (changes are recorded in history). |
| DELETE | `/api/projects/<int:project_id>` | Delete a project. |
| GET | `/api/projects/<int:project_id>/history` | Project change history. |
| POST | `/api/projects/<int:project_id>/milestones` | Add a milestone. |
| PATCH | `/api/projects/milestones/<int:milestone_id>` | Update or complete a milestone. |
| DELETE | `/api/projects/milestones/<int:milestone_id>` | Delete a milestone. |
| GET | `/api/projects/stats` | Project portfolio statistics. |

### skills
| Method | Path | Description |
|---|---|---|
| GET | `/api/skills` | List skills. |
| POST | `/api/skills` | Add a skill. |
| GET | `/api/skills/<int:skill_id>` | Get a skill with its learning log. |
| PATCH | `/api/skills/<int:skill_id>` | Update a skill. |
| DELETE | `/api/skills/<int:skill_id>` | Delete a skill. |
| POST | `/api/skills/<int:skill_id>/progress` | Record learning progress (hours, resource, new proficiency). |
| GET | `/api/skills/<int:skill_id>/progress` | Learning log of a skill. |
| GET | `/api/skills/gaps` | Skill gaps vs your own targets and (optionally) a target role. |
| DELETE | `/api/skills/progress/<int:log_id>` | Delete a learning log entry. |
| GET | `/api/skills/stats` | Skill statistics. |
