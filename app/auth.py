from app.store import store


def _student_id_of(record: dict) -> str:
    return record.get("student_id") or record.get("id", "")


def _parent_id_of(record: dict) -> str:
    return record.get("parent_id") or record.get("id", "")


def _coach_id_of(record: dict) -> str:
    return record.get("coach_id") or record.get("id", "")


def get_allowed_student_ids(caller_id: str, role: str) -> set[str]:
    if not caller_id or role not in {"teen", "parent", "coach"}:
        return set()

    valid_students = {_student_id_of(s) for s in store.students}

    if role == "teen":
        return {caller_id} if caller_id in valid_students else set()

    if role == "parent":
        parent = next(
            (p for p in store.parents if _parent_id_of(p) == caller_id), None
        )
        if not parent:
            return set()
        linked = set(parent.get("student_ids", []))
        # Cross-check with students.json in case links are out of sync.
        for s in store.students:
            s_parents = s.get("parent_ids", [])
            if caller_id in s_parents:
                linked.add(_student_id_of(s))
        return linked & valid_students

    if role == "coach":
        coach = next(
            (c for c in store.coaches if _coach_id_of(c) == caller_id), None
        )
        if not coach:
            return set()
        assigned = set(coach.get("student_ids", []))
        for s in store.students:
            if s.get("coach_id") == caller_id:
                assigned.add(_student_id_of(s))
        return assigned & valid_students

    return set()


def can_access_student(caller_id: str, role: str, student_id: str) -> bool:
    return student_id in get_allowed_student_ids(caller_id, role)