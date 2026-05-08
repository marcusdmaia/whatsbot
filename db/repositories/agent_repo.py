"""Repository for sector agents."""

import time

from db.connection import get_db

VALID_INVOKE_MODES = {"always", "new_only", "trigger_only"}


def _normalize_invoke_mode(mode: str) -> str:
    v = (mode or "").strip().lower()
    if v not in VALID_INVOKE_MODES:
        return "always"
    return v


def _row_to_dict(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "system_prompt": row["system_prompt"],
        "model": row["model"],
        "audio_model": row["audio_model"],
        "image_model": row["image_model"],
        "invoke_mode": row["invoke_mode"] if row["invoke_mode"] else "always",
        "active": bool(row["active"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_agents(active_only: bool = False) -> list[dict]:
    conn = get_db()
    if active_only:
        rows = conn.execute(
            "SELECT * FROM agents WHERE active = 1 ORDER BY id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM agents ORDER BY active DESC, id"
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_agent(agent_id: int) -> dict | None:
    conn = get_db()
    row = conn.execute("SELECT * FROM agents WHERE id = ?", (agent_id,)).fetchone()
    return _row_to_dict(row) if row else None


def get_agent_by_name(name: str) -> dict | None:
    conn = get_db()
    needle = (name or "").strip().lower()
    if not needle:
        return None
    row = conn.execute(
        "SELECT * FROM agents WHERE LOWER(name) = ?",
        (needle,),
    ).fetchone()
    return _row_to_dict(row) if row else None


def create_agent(
    name: str,
    description: str = "",
    system_prompt: str = "",
    model: str = "",
    audio_model: str = "",
    image_model: str = "",
    invoke_mode: str = "always",
    active: bool = True,
) -> dict:
    conn = get_db()
    now = time.time()
    cur = conn.execute(
        """
        INSERT INTO agents (name, description, system_prompt, model, audio_model, image_model, invoke_mode, active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            (name or "").strip(),
            (description or "").strip(),
            system_prompt or "",
            model or "",
            audio_model or "",
            image_model or "",
            _normalize_invoke_mode(invoke_mode),
            1 if active else 0,
            now,
            now,
        ),
    )
    conn.commit()
    return get_agent(cur.lastrowid)


def update_agent(agent_id: int, **fields) -> dict | None:
    allowed = {"name", "description", "system_prompt", "model", "audio_model", "image_model", "invoke_mode", "active"}
    data = {k: v for k, v in fields.items() if k in allowed}
    if not data:
        return get_agent(agent_id)
    if "name" in data:
        data["name"] = (data["name"] or "").strip()
    if "description" in data:
        data["description"] = (data["description"] or "").strip()
    if "invoke_mode" in data:
        data["invoke_mode"] = _normalize_invoke_mode(data["invoke_mode"])
    if "active" in data:
        data["active"] = 1 if bool(data["active"]) else 0
    data["updated_at"] = time.time()
    set_clause = ", ".join(f"{k} = ?" for k in data)
    values = list(data.values()) + [agent_id]
    conn = get_db()
    conn.execute(f"UPDATE agents SET {set_clause} WHERE id = ?", values)
    conn.commit()
    return get_agent(agent_id)


def delete_agent(agent_id: int) -> bool:
    conn = get_db()
    conn.execute(
        """
        UPDATE contacts
        SET current_agent_id = NULL,
            current_agent_assigned_at = NULL,
            trigger_unlocked = 0,
            ai_enabled = 0
        WHERE current_agent_id = ?
        """,
        (agent_id,),
    )
    conn.execute("UPDATE stage_campaigns SET agent_id = NULL WHERE agent_id = ?", (agent_id,))
    cur = conn.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
    conn.commit()
    return cur.rowcount > 0


def ensure_default_agent(
    *,
    name: str = "geral",
    system_prompt: str = "",
    model: str = "",
    audio_model: str = "",
    image_model: str = "",
    invoke_mode: str = "always",
) -> dict:
    existing = get_agent_by_name(name)
    if existing:
        return existing
    return create_agent(
        name=name,
        description="Agente padrão",
        system_prompt=system_prompt,
        model=model,
        audio_model=audio_model,
        image_model=image_model,
        invoke_mode=invoke_mode,
        active=True,
    )
