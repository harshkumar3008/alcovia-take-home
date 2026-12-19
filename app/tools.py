import re
from datetime import date, datetime
from typing import Any, Callable

from app.auth import can_access_student, get_allowed_student_ids
from app.store import store


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "data": data}


def _err(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}


def _student_id_of(record: dict[str, Any]) -> str:
    return record.get("student_id") or record.get("id", "")


def _parse_dt(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=store.now.tzinfo)
    return dt


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def _format_student(s: dict[str, Any]) -> dict[str, Any]:
    return {
        "student_id": _student_id_of(s),
        "name": s.get("name"),
        "grade": s.get("grade"),
        "coach_id": s.get("coach_id"),
        "status": s.get("status"),
    }


def _format_session(s: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": s.get("session_id"),
        "student_id": s.get("student_id"),
        "type": s.get("type"),
        "mentor_name": s.get("mentor_name"),
        "start": s.get("start"),
        "duration_min": s.get("duration_min"),
        "status": s.get("status"),
        "summary": s.get("summary"),
    }


def list_students(caller_id: str, role: str, args: dict[str, Any]) -> dict[str, Any]:
    allowed = get_allowed_student_ids(caller_id, role)
    name_filter = args.get("name")

    if name_filter is not None and not isinstance(name_filter, str):
        return _err("invalid_request", "'name' must be a string.")

    results = [
        _format_student(s)
        for s in store.students
        if _student_id_of(s) in allowed
    ]

    if name_filter:
        needle = name_filter.strip().lower()
        results = [s for s in results if needle in (s.get("name") or "").lower()]

    return _ok({"students": results})


def get_roadmap(caller_id: str, role: str, args: dict[str, Any]) -> dict[str, Any]:
    student_id = args.get("student_id")
    if not student_id or not isinstance(student_id, str):
        return _err("invalid_request", "'student_id' is required.")

    student_exists = any(_student_id_of(s) == student_id for s in store.students)
    if not student_exists:
        return _err("not_found", f"No student found with id '{student_id}'.")

    if not can_access_student(caller_id, role, student_id):
        return _err("forbidden", "You do not have permission to view this roadmap.")

    roadmap = next(
        (r for r in store.roadmaps if r.get("student_id") == student_id), None
    )
    if not roadmap:
        return _err("not_found", f"No roadmap found for student '{student_id}'.")

    return _ok(
        {
            "student_id": roadmap.get("student_id"),
            "updated_at": roadmap.get("updated_at"),
            "goals": roadmap.get("goals", []),
        }
    )


def list_sessions(caller_id: str, role: str, args: dict[str, Any]) -> dict[str, Any]:
    student_id = args.get("student_id")
    status_filter = args.get("status")

    if not student_id or not isinstance(student_id, str):
        return _err("invalid_request", "'student_id' is required.")

    if status_filter is not None and status_filter not in {"upcoming", "past"}:
        return _err("invalid_request", "'status' must be 'upcoming', 'past', or omitted.")

    student_exists = any(_student_id_of(s) == student_id for s in store.students)
    if not student_exists:
        return _err("not_found", f"No student found with id '{student_id}'.")

    if not can_access_student(caller_id, role, student_id):
        return _err("forbidden", "You do not have permission to view these sessions.")

    now = store.now
    matched = []
    for s in store.sessions:
        if s.get("student_id") != student_id:
            continue
        start_dt = _parse_dt(s["start"])
        if status_filter == "upcoming" and start_dt < now:
            continue
        if status_filter == "past" and start_dt >= now:
            continue
        matched.append((start_dt, s))

    matched.sort(key=lambda pair: pair[0])
    return _ok({"sessions": [_format_session(s) for _, s in matched]})


def get_progress(caller_id: str, role: str, args: dict[str, Any]) -> dict[str, Any]:
    student_id = args.get("student_id")
    raw_from = args.get("from")
    raw_to = args.get("to")

    if not student_id or not isinstance(student_id, str):
        return _err("invalid_request", "'student_id' is required.")

    from_date = None
    to_date = None
    try:
        if raw_from is not None:
            from_date = _parse_date(str(raw_from))
        if raw_to is not None:
            to_date = _parse_date(str(raw_to))
    except ValueError:
        return _err("invalid_request", "'from' and 'to' must be valid YYYY-MM-DD dates.")

    if from_date and to_date and from_date > to_date:
        return _err("invalid_request", "'from' date cannot be after 'to' date.")

    student_exists = any(_student_id_of(s) == student_id for s in store.students)
    if not student_exists:
        return _err("not_found", f"No student found with id '{student_id}'.")

    if not can_access_student(caller_id, role, student_id):
        return _err("forbidden", "You do not have permission to view these progress logs.")

    entries = []
    for entry in store.progress_logs:
        if entry.get("student_id") != student_id:
            continue
        entry_date = _parse_date(entry["date"])
        if from_date and entry_date < from_date:
            continue
        if to_date and entry_date > to_date:
            continue
        entries.append((entry_date, entry))

    entries.sort(key=lambda pair: pair[0])
    formatted = [
        {
            "log_id": e.get("log_id"),
            "student_id": e.get("student_id"),
            "date": e.get("date"),
            "text": e.get("text"),
        }
        for _, e in entries
    ]
    return _ok({"entries": formatted})


STOP_WORDS = {
    "a", "an", "the", "is", "are", "was", "were", "in", "on", "at", "to", "for",
    "of", "and", "or", "do", "does", "did", "can", "i", "my", "we", "our", "you",
    "it", "this", "that", "how", "what", "when", "where", "why", "who",
}


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if w not in STOP_WORDS and len(w) > 1}


def search_faqs(caller_id: str, role: str, args: dict[str, Any]) -> dict[str, Any]:
    if not caller_id or role not in {"teen", "parent", "coach"}:
        return _err("forbidden", "Invalid caller identity.")

    query = args.get("query")
    if not query or not isinstance(query, str) or not query.strip():
        return _err("invalid_request", "'query' must be a non-empty string.")

    q_tokens = _tokenize(query)
    if not q_tokens:
        return _ok({"results": []})

    scored = []
    for faq in store.faqs:
        # Respect role/visibility restrictions if present on an FAQ entry.
        allowed_roles = faq.get("roles") or faq.get("audience")
        if isinstance(allowed_roles, list) and role not in allowed_roles:
            continue
        if isinstance(allowed_roles, str) and allowed_roles not in {"all", role}:
            continue
        if faq.get("internal_only") and role != "coach":
            continue

        question_tokens = _tokenize(faq.get("question", ""))
        answer_tokens = _tokenize(faq.get("answer", ""))
        q_overlap = len(q_tokens & question_tokens)
        a_overlap = len(q_tokens & answer_tokens)
        score = q_overlap * 2 + a_overlap

        # Require meaningful keyword overlap rather than returning a random guess.
        if score >= 2 or (len(q_tokens) == 1 and (q_overlap == 1 or a_overlap == 1)):
            scored.append((score, faq.get("updated_at", ""), faq))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    results = [
        {
            "faq_id": f.get("faq_id"),
            "question": f.get("question"),
            "answer": f.get("answer"),
            "updated_at": f.get("updated_at"),
        }
        for _, _, f in scored[:5]
    ]
    return _ok({"results": results})


def reschedule_session(
    caller_id: str, role: str, args: dict[str, Any]
) -> dict[str, Any]:
    session_id = args.get("session_id")
    new_datetime_raw = args.get("new_datetime")

    if not session_id or not isinstance(session_id, str):
        return _err("invalid_request", "'session_id' is required.")
    if not new_datetime_raw or not isinstance(new_datetime_raw, str):
        return _err("invalid_request", "'new_datetime' is required.")

    try:
        new_dt = _parse_dt(new_datetime_raw)
    except ValueError:
        return _err("invalid_request", "'new_datetime' must be a valid ISO-8601 datetime.")

    session = next(
        (s for s in store.sessions if s.get("session_id") == session_id), None
    )
    if not session:
        return _err("not_found", f"No session found with id '{session_id}'.")

    if not can_access_student(caller_id, role, session.get("student_id", "")):
        return _err("forbidden", "You do not have permission to reschedule this session.")

    if session.get("status") in {"completed", "cancelled"}:
        return _err(
            "invalid_request",
            f"Cannot reschedule a session with status '{session.get('status')}'.",
        )

    current_start = _parse_dt(session["start"])
    if current_start < store.now:
        return _err("invalid_request", "Cannot reschedule a session that has already passed.")

    if new_dt <= store.now:
        return _err("invalid_request", "'new_datetime' must be in the future.")

    old_start = session["start"]
    session["start"] = new_datetime_raw

    store.log_action(
        tool="reschedule_session",
        caller_id=caller_id,
        role=role,
        payload={
            "session_id": session_id,
            "student_id": session["student_id"],
            "old_datetime": old_start,
            "new_datetime": new_datetime_raw,
        },
    )
    return _ok({"session": _format_session(session)})


def escalate_to_coach(
    caller_id: str, role: str, args: dict[str, Any]
) -> dict[str, Any]:
    student_id = args.get("student_id")
    reason = args.get("reason")
    summary = args.get("summary")

    if not student_id or not isinstance(student_id, str):
        return _err("invalid_request", "'student_id' is required.")
    if not reason or not isinstance(reason, str) or not reason.strip():
        return _err("invalid_request", "'reason' is required.")
    if not summary or not isinstance(summary, str) or not summary.strip():
        return _err("invalid_request", "'summary' is required.")

    student = next(
        (s for s in store.students if _student_id_of(s) == student_id), None
    )
    if not student:
        return _err("not_found", f"No student found with id '{student_id}'.")

    if not can_access_student(caller_id, role, student_id):
        return _err("forbidden", "You do not have permission to escalate for this student.")

    task = {
        "task_id": store.next_task_id(),
        "student_id": student_id,
        "coach_id": student.get("coach_id"),
        "reason": reason.strip(),
    }
    store.log_action(
        tool="escalate_to_coach",
        caller_id=caller_id,
        role=role,
        payload={**task, "summary": summary.strip()},
    )
    return _ok({"task": task})


def log_feedback(caller_id: str, role: str, args: dict[str, Any]) -> dict[str, Any]:
    student_id = args.get("student_id")
    text = args.get("text")

    if not student_id or not isinstance(student_id, str):
        return _err("invalid_request", "'student_id' is required.")
    if not text or not isinstance(text, str) or not text.strip():
        return _err("invalid_request", "'text' must be a non-empty string.")

    student_exists = any(_student_id_of(s) == student_id for s in store.students)
    if not student_exists:
        return _err("not_found", f"No student found with id '{student_id}'.")

    if not can_access_student(caller_id, role, student_id):
        return _err("forbidden", "You do not have permission to log feedback for this student.")

    feedback = {
        "feedback_id": store.next_feedback_id(),
        "student_id": student_id,
    }
    store.log_action(
        tool="log_feedback",
        caller_id=caller_id,
        role=role,
        payload={**feedback, "text": text.strip()},
    )
    return _ok({"feedback": feedback})


TOOL_REGISTRY: dict[str, Callable[[str, str, dict[str, Any]], dict[str, Any]]] = {
    "list_students": list_students,
    "get_roadmap": get_roadmap,
    "list_sessions": list_sessions,
    "get_progress": get_progress,
    "search_faqs": search_faqs,
    "reschedule_session": reschedule_session,
    "escalate_to_coach": escalate_to_coach,
    "log_feedback": log_feedback,
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "list_students",
        "description": (
            "Return the students this caller is authorized to act for, optionally filtered by "
            "a case-insensitive name substring. Call this first when you do not know a student's ID."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Optional partial student name filter."}
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_roadmap",
        "description": (
            "Fetch a student's goals and milestones with statuses and due dates. "
            "Returns 'forbidden' if the caller is not linked to the student, or 'not_found' if absent."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string", "description": "Target student ID (e.g. ST001)."}
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_sessions",
        "description": (
            "List a student's sessions sorted earliest first. Use status='upcoming' or 'past' "
            "evaluated against the service's current clock, or omit status for all sessions."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string", "description": "Target student ID."},
                "status": {
                    "type": "string",
                    "enum": ["upcoming", "past"],
                    "description": "Optional filter for upcoming or past sessions.",
                },
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_progress",
        "description": (
            "Fetch dated progress log entries for a student sorted earliest first. "
            "'from' and 'to' are inclusive YYYY-MM-DD dates. Returns 'invalid_request' if from > to."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "from": {"type": "string", "description": "Optional start date (YYYY-MM-DD, inclusive)."},
                "to": {"type": "string", "description": "Optional end date (YYYY-MM-DD, inclusive)."},
            },
            "required": ["student_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_faqs",
        "description": (
            "Search Alcovia program FAQs visible to the caller's role. "
            "Returns an empty list when no FAQ genuinely matches instead of guessing."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "User's question or keywords."}
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "reschedule_session",
        "description": (
            "Move an upcoming, uncompleted session to a future ISO-8601 datetime. "
            "Refuses past/completed/cancelled sessions, past target times, or unauthorized callers."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "Session ID to move (e.g. S005)."},
                "new_datetime": {
                    "type": "string",
                    "description": "New ISO-8601 datetime with timezone offset (e.g. 2026-12-28T17:30:00+05:30).",
                },
            },
            "required": ["session_id", "new_datetime"],
            "additionalProperties": False,
        },
    },
    {
        "name": "escalate_to_coach",
        "description": (
            "Create a task for the student's assigned coach when a request requires human follow-up "
            "(e.g. mentor change, scheduling exception, concern)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "reason": {"type": "string", "description": "Short category such as 'mentor_change'."},
                "summary": {"type": "string", "description": "Concise context for the coach."},
            },
            "required": ["student_id", "reason", "summary"],
            "additionalProperties": False,
        },
    },
    {
        "name": "log_feedback",
        "description": (
            "Record feedback or a complaint about the program on behalf of an authorized student."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": {"type": "string"},
                "text": {"type": "string", "description": "Feedback or complaint details."},
            },
            "required": ["student_id", "text"],
            "additionalProperties": False,
        },
    },
]