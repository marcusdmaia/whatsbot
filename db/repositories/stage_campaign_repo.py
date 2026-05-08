"""Repository for stage-based follow-up campaigns."""

import time

from db.connection import get_db


VALID_STATUSES = {"scheduled", "running", "completed", "cancelled", "failed"}


def _row_to_dict(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "stage_tag": row["stage_tag"],
        "agent_id": row["agent_id"],
        "message": row["message"],
        "attachment_kind": row["attachment_kind"] or "none",
        "attachment_path": row["attachment_path"],
        "attachment_filename": row["attachment_filename"],
        "attachment_mime_type": row["attachment_mime_type"],
        "scheduled_at": row["scheduled_at"],
        "status": row["status"],
        "batch_size": row["batch_size"],
        "pause_seconds": row["pause_seconds"],
        "max_batches": row["max_batches"],
        "processed_count": row["processed_count"],
        "sent_count": row["sent_count"],
        "failed_count": row["failed_count"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "started_at": row["started_at"],
        "completed_at": row["completed_at"],
        "last_error": row["last_error"],
    }


def create_campaign(
    *,
    name: str,
    stage_tag: str,
    agent_id: int | None,
    message: str = "",
    attachment_kind: str = "none",
    attachment_path: str | None = None,
    attachment_filename: str | None = None,
    attachment_mime_type: str | None = None,
    scheduled_at: float | None = None,
    status: str = "scheduled",
    batch_size: int = 2,
    pause_seconds: int = 40,
    max_batches: int = 1,
) -> dict:
    conn = get_db()
    now = time.time()
    scheduled_at = float(scheduled_at or now)
    status = (status or "scheduled").strip().lower()
    if status not in VALID_STATUSES:
        status = "scheduled"
    cur = conn.execute(
        """
        INSERT INTO stage_campaigns (
            name, stage_tag, agent_id, message,
            attachment_kind, attachment_path, attachment_filename, attachment_mime_type,
            scheduled_at, status, batch_size, pause_seconds, max_batches,
            processed_count, sent_count, failed_count,
            created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?)
        """,
        (
            (name or "").strip(),
            (stage_tag or "").strip(),
            agent_id,
            message or "",
            (attachment_kind or "none").strip().lower(),
            attachment_path,
            attachment_filename,
            attachment_mime_type,
            scheduled_at,
            status,
            max(1, int(batch_size or 1)),
            max(0, int(pause_seconds or 0)),
            max(1, int(max_batches or 1)),
            now,
            now,
        ),
    )
    conn.commit()
    return get_campaign(cur.lastrowid)


def get_campaign(campaign_id: int) -> dict | None:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM stage_campaigns WHERE id = ?",
        (campaign_id,),
    ).fetchone()
    return _row_to_dict(row) if row else None


def list_campaigns(limit: int = 100) -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        """
        SELECT * FROM stage_campaigns
        ORDER BY scheduled_at DESC, id DESC
        LIMIT ?
        """,
        (max(1, int(limit or 100)),),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def update_campaign(campaign_id: int, **fields) -> dict | None:
    allowed = {
        "name", "stage_tag", "agent_id", "message",
        "attachment_kind", "attachment_path", "attachment_filename", "attachment_mime_type",
        "scheduled_at", "status", "batch_size", "pause_seconds", "max_batches",
        "processed_count", "sent_count", "failed_count",
        "started_at", "completed_at", "last_error",
    }
    data = {k: v for k, v in fields.items() if k in allowed}
    if not data:
        return get_campaign(campaign_id)
    if "status" in data:
        status = (data["status"] or "").strip().lower()
        data["status"] = status if status in VALID_STATUSES else "scheduled"
    if "attachment_kind" in data:
        data["attachment_kind"] = (data["attachment_kind"] or "none").strip().lower()
    if "batch_size" in data:
        data["batch_size"] = max(1, int(data["batch_size"] or 1))
    if "pause_seconds" in data:
        data["pause_seconds"] = max(0, int(data["pause_seconds"] or 0))
    if "max_batches" in data:
        data["max_batches"] = max(1, int(data["max_batches"] or 1))
    if "scheduled_at" in data and data["scheduled_at"] is not None:
        data["scheduled_at"] = float(data["scheduled_at"])
    if "agent_id" in data and data["agent_id"] not in (None, ""):
        data["agent_id"] = int(data["agent_id"])
    data["updated_at"] = time.time()
    set_clause = ", ".join(f"{k} = ?" for k in data)
    values = list(data.values()) + [campaign_id]
    conn = get_db()
    conn.execute(f"UPDATE stage_campaigns SET {set_clause} WHERE id = ?", values)
    conn.commit()
    return get_campaign(campaign_id)


def delete_campaign(campaign_id: int) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM stage_campaigns WHERE id = ?", (campaign_id,))
    conn.commit()
    return cur.rowcount > 0


def list_due_campaigns(now: float | None = None) -> list[dict]:
    conn = get_db()
    now = float(now or time.time())
    rows = conn.execute(
        """
        SELECT * FROM stage_campaigns
        WHERE status = 'scheduled' AND scheduled_at <= ?
        ORDER BY scheduled_at ASC, id ASC
        """,
        (now,),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def claim_campaign(campaign_id: int, *, force: bool = False) -> dict | None:
    conn = get_db()
    now = time.time()
    if force:
        cur = conn.execute(
            """
            UPDATE stage_campaigns
               SET status = 'running',
                   started_at = COALESCE(started_at, ?),
                   last_error = NULL,
                   updated_at = ?
             WHERE id = ?
               AND status NOT IN ('running', 'completed', 'cancelled')
            """,
            (now, now, campaign_id),
        )
    else:
        cur = conn.execute(
            """
            UPDATE stage_campaigns
               SET status = 'running',
                   started_at = COALESCE(started_at, ?),
                   last_error = NULL,
                   updated_at = ?
             WHERE id = ?
               AND status = 'scheduled'
               AND scheduled_at <= ?
            """,
            (now, now, campaign_id, now),
        )
    conn.commit()
    if cur.rowcount <= 0:
        return None
    return get_campaign(campaign_id)


def finish_campaign(
    campaign_id: int,
    *,
    status: str = "completed",
    processed_delta: int = 0,
    sent_delta: int = 0,
    failed_delta: int = 0,
    last_error: str | None = None,
) -> dict | None:
    status = (status or "completed").strip().lower()
    if status not in VALID_STATUSES:
        status = "completed"
    conn = get_db()
    now = time.time()
    conn.execute(
        """
        UPDATE stage_campaigns
           SET status = ?,
               processed_count = processed_count + ?,
               sent_count = sent_count + ?,
               failed_count = failed_count + ?,
               completed_at = CASE WHEN ? IN ('completed', 'cancelled', 'failed') THEN ? ELSE completed_at END,
               last_error = ?,
               updated_at = ?
         WHERE id = ?
        """,
        (
            status,
            int(processed_delta or 0),
            int(sent_delta or 0),
            int(failed_delta or 0),
            status,
            now,
            last_error,
            now,
            campaign_id,
        ),
    )
    conn.commit()
    return get_campaign(campaign_id)


def bump_progress(campaign_id: int, *, processed: int = 0, sent: int = 0, failed: int = 0) -> dict | None:
    conn = get_db()
    conn.execute(
        """
        UPDATE stage_campaigns
           SET processed_count = processed_count + ?,
               sent_count = sent_count + ?,
               failed_count = failed_count + ?,
               updated_at = ?
         WHERE id = ?
        """,
        (int(processed or 0), int(sent or 0), int(failed or 0), time.time(), campaign_id),
    )
    conn.commit()
    return get_campaign(campaign_id)


def list_contacts_by_stage(stage_tag: str) -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        """
        SELECT c.*
        FROM contacts c
        JOIN contact_tags ct ON ct.contact_id = c.id
        JOIN tags t ON t.id = ct.tag_id
        WHERE c.is_archived = 0
          AND t.name = ?
        ORDER BY COALESCE(
            (SELECT MAX(ts) FROM messages WHERE contact_id = c.id),
            c.updated_at
        ) DESC
        """,
        ((stage_tag or "").strip(),),
    ).fetchall()
    return [dict(r) for r in rows]
