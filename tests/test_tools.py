from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
ACTIONS_LOG = Path(__file__).resolve().parent.parent / "actions_log.jsonl"


def setup_function():
    res = client.post("/reset")
    assert res.status_code == 200


def call(tool: str, caller_id: str, role: str, args: dict):
    res = client.post(
        f"/tools/{tool}",
        json={"caller_id": caller_id, "role": role, "args": args},
    )
    assert res.status_code == 200
    return res.json()


def test_get_tools_lists_all_eight():
    res = client.get("/tools")
    assert res.status_code == 200
    names = {t["name"] for t in res.json()["tools"]}
    assert names == {
        "list_students",
        "get_roadmap",
        "list_sessions",
        "get_progress",
        "search_faqs",
        "reschedule_session",
        "escalate_to_coach",
        "log_feedback",
    }


def test_list_students_parent_authorized():
    body = call("list_students", "P001", "parent", {})
    assert body["ok"] is True
    assert body["data"]["students"][0]["student_id"] == "ST001"


def test_get_roadmap_blocks_other_student():
    body = call("get_roadmap", "ST002", "teen", {"student_id": "ST001"})
    assert body["ok"] is False
    assert body["error"]["code"] == "forbidden"


def test_list_sessions_upcoming_sorted():
    body = call("list_sessions", "ST001", "teen", {"student_id": "ST001", "status": "upcoming"})
    assert body["ok"] is True
    sessions = body["data"]["sessions"]
    assert len(sessions) >= 1
    assert sessions[0]["session_id"] == "S001"


def test_get_progress_rejects_inverted_range():
    body = call(
        "get_progress",
        "P012",
        "parent",
        {"student_id": "ST012", "from": "2026-12-20", "to": "2026-11-01"},
    )
    assert body["ok"] is False
    assert body["error"]["code"] == "invalid_request"


def test_search_faqs_returns_match_and_no_guess():
    hit = call("search_faqs", "ST004", "teen", {"query": "how long is a mentor session"})
    assert hit["ok"] is True
    assert hit["data"]["results"][0]["faq_id"] == "F004"

    miss = call("search_faqs", "ST004", "teen", {"query": "quantum rocket propulsion"})
    assert miss["ok"] is True
    assert miss["data"]["results"] == []


def test_reschedule_persists_and_resets():
    new_time = "2026-12-28T17:30:00+05:30"
    res = call(
        "reschedule_session",
        "P014",
        "parent",
        {"session_id": "S005", "new_datetime": new_time},
    )
    assert res["ok"] is True
    assert res["data"]["session"]["start"] == new_time
    assert ACTIONS_LOG.exists()

    listed = call("list_sessions", "P014", "parent", {"student_id": "ST014", "status": "upcoming"})
    starts = [s["start"] for s in listed["data"]["sessions"] if s["session_id"] == "S005"]
    assert starts == [new_time]

    client.post("/reset")
    assert not ACTIONS_LOG.exists()


def test_reschedule_blocks_unauthorized_parent():
    res = call(
        "reschedule_session",
        "P001",
        "parent",
        {"session_id": "S005", "new_datetime": "2026-12-28T17:30:00+05:30"},
    )
    assert res["ok"] is False
    assert res["error"]["code"] == "forbidden"
    assert not ACTIONS_LOG.exists()


def test_escalate_and_log_feedback_write_log():
    esc = call(
        "escalate_to_coach",
        "P009",
        "parent",
        {
            "student_id": "ST009",
            "reason": "mentor_change",
            "summary": "Session clashes with football practice.",
        },
    )
    assert esc["ok"] is True
    assert esc["data"]["task"]["student_id"] == "ST009"

    fb = call(
        "log_feedback",
        "ST010",
        "teen",
        {"student_id": "ST010", "text": "The last workshop was too fast."},
    )
    assert fb["ok"] is True
    assert fb["data"]["feedback"]["student_id"] == "ST010"
    assert ACTIONS_LOG.exists()