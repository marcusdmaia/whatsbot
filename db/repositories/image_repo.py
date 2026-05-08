import time

from db.connection import get_db


def add_image(
    label: str,
    filename: str,
    mime_type: str,
    storage_path: str,
    description: str | None = None,
    storage_url: str | None = None,
):
    """Create or update a library image entry by label."""
    conn = get_db()
    now = time.time()
    conn.execute(
        """
        INSERT INTO image_library (
            label, filename, mime_type, storage_path, description, storage_url, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(label) DO UPDATE SET
            filename=excluded.filename,
            mime_type=excluded.mime_type,
            storage_path=excluded.storage_path,
            description=excluded.description,
            storage_url=excluded.storage_url
        """,
        (label, filename, mime_type, storage_path, description, storage_url, now),
    )
    conn.commit()


def get_image_by_label(label: str) -> dict | None:
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM image_library WHERE label = ?",
        (label,),
    ).fetchone()
    return dict(row) if row else None


def list_images() -> list[dict]:
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM image_library ORDER BY created_at DESC, id DESC"
    ).fetchall()
    return [dict(row) for row in rows]


def delete_image(label: str) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM image_library WHERE label = ?", (label,))
    conn.commit()
    return cur.rowcount > 0
