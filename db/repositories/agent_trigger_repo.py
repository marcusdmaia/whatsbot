"""Repository for trigger -> agent routing rules."""

import time

from db.connection import get_db

VALID_MATCH_MODES = {"starts_with", "contains", "exact"}


def _normalize_keyword(keyword: str) -> str:
    return (keyword or "").strip().lower()


def _normalize_mode(match_mode: str) -> str:
    mode = (match_mode or "").strip().lower()
    if mode not in VALID_MATCH_MODES:
        return "starts_with"
    return mode


def _row_to_dict(row) -> dict:
    return {
        "id": row["id"],
        "keyword": row["keyword"],
        "match_mode": row["match_mode"],
        "agent_id": row["agent_id"],
        "priority": row["priority"],
        "active": bool(row["active"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_triggers(active_only: bool = False) -> list[dict]:
    conn = get_db()
    if active_only:
        rows = conn.execute(
            "SELECT * FROM agent_triggers WHERE active = 1 ORDER BY priority, id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM agent_triggers ORDER BY active DESC, priority, id"
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_trigger(trigger_id: int) -> dict | None:
    conn = get_db()
    row = conn.execute("SELECT * FROM agent_triggers WHERE id = ?", (trigger_id,)).fetchone()
    return _row_to_dict(row) if row else None


def create_trigger(
    keyword: str,
    match_mode: str,
    agent_id: int,
    priority: int = 100,
    active: bool = True,
) -> dict:
    conn = get_db()
    now = time.time()
    cur = conn.execute(
        """
        INSERT INTO agent_triggers (keyword, match_mode, agent_id, priority, active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            _normalize_keyword(keyword),
            _normalize_mode(match_mode),
            int(agent_id),
            int(priority),
            1 if active else 0,
            now,
            now,
        ),
    )
    conn.commit()
    return get_trigger(cur.lastrowid)


def update_trigger(trigger_id: int, **fields) -> dict | None:
    allowed = {"keyword", "match_mode", "agent_id", "priority", "active"}
    data = {k: v for k, v in fields.items() if k in allowed}
    if not data:
        return get_trigger(trigger_id)
    if "keyword" in data:
        data["keyword"] = _normalize_keyword(data["keyword"])
    if "match_mode" in data:
        data["match_mode"] = _normalize_mode(data["match_mode"])
    if "agent_id" in data:
        data["agent_id"] = int(data["agent_id"])
    if "priority" in data:
        data["priority"] = int(data["priority"])
    if "active" in data:
        data["active"] = 1 if bool(data["active"]) else 0
    data["updated_at"] = time.time()
    set_clause = ", ".join(f"{k} = ?" for k in data)
    values = list(data.values()) + [trigger_id]
    conn = get_db()
    conn.execute(f"UPDATE agent_triggers SET {set_clause} WHERE id = ?", values)
    conn.commit()
    return get_trigger(trigger_id)


def delete_trigger(trigger_id: int) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM agent_triggers WHERE id = ?", (trigger_id,))
    conn.commit()
    return cur.rowcount > 0
