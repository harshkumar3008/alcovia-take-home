# Alcovia Assistant Tool Layer

HTTP service exposing the eight tools behind Alcovia's AI assistant, with centralized role-based access control, deterministic time handling (`data/meta.json`), and stateful action logging.

## How to Run

```bash
python -m venv venv
venv\Scripts\activate      # Windows (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Run tests:
```bash
python -m pytest -v
```

## Endpoints

- `GET /tools` — Lists all 8 tools with descriptions and JSON schemas for model tool-calling.
- `POST /tools/{tool_name}` — Executes a tool with `{ "caller_id", "role", "args" }`. Returns `{ "ok": true, "data": ... }` or `{ "ok": false, "error": { "code", "message" } }`.
- `POST /reset` — Reloads `data/*.json` from disk and deletes `actions_log.jsonl`.

## What I Found in the Data & Design Decisions

- **Fixed clock (`data/meta.json`):** All "upcoming" vs "past" session checks and reschedule validations use `now` from `data/meta.json` (`2026-12-21T10:00:00+05:30`) rather than the system clock so behavior is deterministic.
- **Centralized privacy (`app/auth.py`):** Every student- and session-scoped tool delegates authorization to a single module. Teens can only access their own `student_id`. Parents and coaches are cross-checked against both `parents.json`/`coaches.json` and `students.json` so out-of-sync links cannot leak data or silently drop valid relationships.
- **Consistent error codes:** Unauthorized calls return `forbidden`, missing records return `not_found`, and malformed or disallowed inputs (e.g., inverted date ranges, invalid statuses, rescheduling a past/cancelled/completed session, or choosing a past `new_datetime`) return `invalid_request`.
- **No guessed FAQ answers:** `search_faqs` filters out stop words, respects role/visibility fields when present on an FAQ entry, and returns an empty list (`[]`) instead of a random nearest match when nothing genuinely overlaps.
- **Stateful actions (`actions_log.jsonl`):** Successful `reschedule_session`, `escalate_to_coach`, and `log_feedback` calls append a timestamped JSON line to `actions_log.jsonl`. Rescheduled sessions update in memory immediately so subsequent `list_sessions` calls reflect the new time until `POST /reset` is called.