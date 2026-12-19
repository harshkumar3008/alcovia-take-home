import json
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ACTIONS_LOG = BASE_DIR / "actions_log.jsonl"


class DataStore:
    def __init__(self) -> None:
        self.reset()

    def _load(self, filename: str) -> Any:
        with open(DATA_DIR / filename, "r", encoding="utf-8") as f:
            return json.load(f)

    def reset(self) -> None:
        self.meta: dict[str, Any] = self._load("meta.json")
        self.students: list[dict[str, Any]] = self._load("students.json")
        self.parents: list[dict[str, Any]] = self._load("parents.json")
        self.coaches: list[dict[str, Any]] = self._load("coaches.json")
        self.roadmaps: list[dict[str, Any]] = self._load("roadmaps.json")
        self.sessions: list[dict[str, Any]] = self._load("sessions.json")
        self.progress_logs: list[dict[str, Any]] = self._load("progress_logs.json")
        self.faqs: list[dict[str, Any]] = self._load("faqs.json")

        self._task_counter = 0
        self._feedback_counter = 0

        if ACTIONS_LOG.exists():
            ACTIONS_LOG.unlink()

    @property
    def now(self) -> datetime:
        # Always use meta.json's "now" so tests stay deterministic.
        return datetime.fromisoformat(self.meta["now"])

    def next_task_id(self) -> str:
        self._task_counter += 1
        return f"T-{self._task_counter:04d}"

    def next_feedback_id(self) -> str:
        self._feedback_counter += 1
        return f"FB-{self._feedback_counter:04d}"

    def log_action(
        self, tool: str, caller_id: str, role: str, payload: dict[str, Any]
    ) -> None:
        entry = {
            "timestamp": self.now.isoformat(),
            "tool": tool,
            "caller_id": caller_id,
            "role": role,
            **payload,
        }
        with open(ACTIONS_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")


store = DataStore()