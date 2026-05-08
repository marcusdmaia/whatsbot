"""Repository for scheduled contact messages."""

import time

from db.connection import get_db
from db.repositories import contact_repo

VALID_STATUSES = {"scheduled", "running", "sent", "cancelled", "failed"}
VALID_ATTACHMENT_KINDS = {"none", "image", "audio", "pdf"}


def _row_to_dict(row) -> dict:
    return {
        "id": row["id"],
        "contact_id": row["contact_id"],
        "phone": row["phone"],
        "contact_name": row["contact_name"] or "",
        "message": row["message"] or "",
        "scheduled_at": row["scheduled_at"],
        "agent_id": row["agent_id"],
        "attachment_kind": row["attachment_kind"] or "none",
        "attachment_path": row["attachment_path"],
        "attachment_filename": row["attachment_filename"],
        "attachment_mime_type": row["attachment_mime_type"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "started_at": row["started_at"],
        "completed_at": row["completed_at"],
        "last_error": row["last_error"],
    }


def create_scheduled_message(
    *,
    phone: str,
    message: str = "",
    scheduled_at: float,
    agent_id: int | None = None,
    attachment_kind: str = "none",
    attachment_path: str | None = None,
    attachment_filename: str | None = None,
    attachment_mime_type: str | None = None,
) -> dict:
    contact = contact_repo.get_or_create(phone)
    now = time.time()
    kind = (attachment_kind or "none").strip().lower()
    if kind not in VALID_ATTACHMENT_KINDS:
        kind = "none"
    conn = get_db()
    cur = conn.execute(
        """
        INSERT INTO scheduled_messages (
            contact_id, message, scheduled_at, agent_id,
            attachment_kind, attachment_path, attachment_filename, attachment_mime_type,
            status, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'scheduled', ?, ?)
        """,
        (
            contact["id"],
            (message or "").strip(),
            float(scheduled_at or now),
            int(agent_id) if agent_id not in (None, "", 0, "0") else None,
            kind,
            attachment_path,
            attachment_filename,
            attachment_mime_type,
            now,
            now,
        ),
    )
    conn.commit()
    return get_scheduled_message(cur.lastrowid)


def get_scheduled_message(schedule_id: int) -> dict | None:
    conn = get_db()
    row = conn.execute(
        """
        SELECT s.*, c.phone, c.name AS contact_name
        FROM scheduled_messages s
        JOIN contacts c ON c.id = s.contact_id
        WHERE s.id = ?
        """,
        (schedule_id,),
    ).fetchone()
    return _row_to_dict(row) if row else None


def list_scheduled_messages(limit: int = 100) -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        """
        SELECT s.*, c.phone, c.name AS contact_name
        FROM scheduled_messages s
        JOIN contacts c ON c.id = s.contact_id
        ORDER BY s.scheduled_at DESC, s.id DESC
        LIMIT ?
        """,
        (max(1, int(limit or 100)),),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def list_scheduled_by_phone(phone: str, limit: int = 20) -> list[dict]:
    conn = get_db()
    contact = contact_repo.get_by_phone(phone)
    if not contact:
        return []
    rows = conn.execute(
        """
        SELECT s.*, c.phone, c.name AS contact_name
        FROM scheduled_messages s
        JOIN contacts c ON c.id = s.contact_id
        WHERE s.contact_id = ?
        ORDER BY s.scheduled_at DESC, s.id DESC
        LIMIT ?
        """,
        (contact["id"], max(1, int(limit or 20))),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def list_due_scheduled_messages(now: float | None = None) -> list[dict]:
    conn = get_db()
    now = float(now or time.time())
    rows = conn.execute(
        """
        SELECT s.*, c.phone, c.name AS contact_name
        FROM scheduled_messages s
        JOIN contacts c ON c.id = s.contact_id
        WHERE s.status = 'scheduled' AND s.scheduled_at <= ?
        ORDER BY s.scheduled_at ASC, s.id ASC
        """,
        (now,),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def claim_scheduled_message(schedule_id: int, *, force: bool = False) -> dict | None:
    conn = get_db()
    now = time.time()
    if force:
        cur = conn.execute(
            """
            UPDATE scheduled_messages
               SET status = 'running',
                   started_at = COALESCE(started_at, ?),
                   last_error = NULL,
                   updated_at = ?
             WHERE id = ?
               AND status NOT IN ('running', 'sent', 'cancelled')
            """,
            (now, now, schedule_id),
        )
    else:
        cur = conn.execute(
            """
            UPDATE scheduled_messages
               SET status = 'running',
                   started_at = COALESCE(started_at, ?),
                   last_error = NULL,
                   updated_at = ?
             WHERE id = ?
               AND status = 'scheduled'
               AND scheduled_at <= ?
            """,
            (now, now, schedule_id, now),
        )
    conn.commit()
    if cur.rowcount <= 0:
        return None
    return get_scheduled_message(schedule_id)


def finish_scheduled_message(
    schedule_id: int,
    *,
    status: str = "sent",
    last_error: str | None = None,
) -> dict | None:
    conn = get_db()
    now = time.time()
    status = (status or "sent").strip().lower()
    if status not in VALID_STATUSES:
        status = "sent"
    conn.execute(
        """
        UPDATE scheduled_messages
           SET status = ?,
               completed_at = CASE WHEN ? IN ('sent', 'cancelled', 'failed') THEN ? ELSE completed_at END,
               last_error = ?,
               updated_at = ?
         WHERE id = ?
        """,
        (status, status, now, last_error, now, schedule_id),
    )
    conn.commit()
    return get_scheduled_message(schedule_id)


def delete_scheduled_message(schedule_id: int) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM scheduled_messages WHERE id = ?", (schedule_id,))
    conn.commit()
    return cur.rowcount > 0
