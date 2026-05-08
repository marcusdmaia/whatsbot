"""SQLite connection management with thread-local storage."""

import logging
import sqlite3
import threading
from pathlib import Path

logger = logging.getLogger(__name__)

_db_path: Path | None = None
_local = threading.local()
_SCHEMA_FILE = Path(__file__).parent / "schema.sql"


def init_db(db_path: Path) -> None:
    """Initialize the database: set path and create tables."""
    global _db_path
    _db_path = db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = get_db()
    conn.executescript(_SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.commit()
    _run_migrations(conn)
    logger.info("Database initialized at %s", db_path)


def _run_migrations(conn: sqlite3.Connection) -> None:
    """Apply incremental schema migrations for existing databases."""
    # Migration: add archived_by_app column to contacts
    cols = {row[1] for row in conn.execute("PRAGMA table_info(contacts)").fetchall()}
    if "archived_by_app" not in cols:
        conn.execute("ALTER TABLE contacts ADD COLUMN archived_by_app INTEGER NOT NULL DEFAULT 0")
        conn.commit()
        logger.info("Migration: added archived_by_app column to contacts")

    if "can_send" not in cols:
        conn.execute("ALTER TABLE contacts ADD COLUMN can_send INTEGER NOT NULL DEFAULT 1")
        conn.commit()
        logger.info("Migration: added can_send column to contacts")

    if "trigger_unlocked" not in cols:
        conn.execute("ALTER TABLE contacts ADD COLUMN trigger_unlocked INTEGER NOT NULL DEFAULT 0")
        conn.commit()
        logger.info("Migration: added trigger_unlocked column to contacts")

    if "current_agent_id" not in cols:
        conn.execute("ALTER TABLE contacts ADD COLUMN current_agent_id INTEGER")
        conn.commit()
        logger.info("Migration: added current_agent_id column to contacts")

    if "current_agent_assigned_at" not in cols:
        conn.execute("ALTER TABLE contacts ADD COLUMN current_agent_assigned_at REAL")
        conn.commit()
        logger.info("Migration: added current_agent_assigned_at column to contacts")

    if "product_scope" not in cols:
        conn.execute("ALTER TABLE contacts ADD COLUMN product_scope TEXT NOT NULL DEFAULT 'clube'")
        conn.commit()
        logger.info("Migration: added product_scope column to contacts")
    conn.execute("UPDATE contacts SET product_scope = 'clube' WHERE product_scope IS NULL OR product_scope = ''")
    conn.commit()

    # Migration: add invoke_mode column to agents table
    agent_cols = {row[1] for row in conn.execute("PRAGMA table_info(agents)").fetchall()}
    if agent_cols and "invoke_mode" not in agent_cols:
        conn.execute("ALTER TABLE agents ADD COLUMN invoke_mode TEXT NOT NULL DEFAULT 'always'")
        conn.commit()
        logger.info("Migration: added invoke_mode column to agents")

    # Migration: namespace pipeline tags by product scope
    stage_base_names = [
        "novo_lead",
        "aguardando_resposta",
        "interessado",
        "negociacao",
        "cliente",
        "sem_interesse",
    ]
    tag_rows = conn.execute("SELECT id, name, color FROM tags").fetchall()
    existing = {row["name"]: row for row in tag_rows}
    for base in stage_base_names:
        legacy = existing.get(base)
        clube_name = f"clube_{base}"
        reset_name = f"reset_{base}"
        if legacy:
            if clube_name in existing:
                clube_row = existing[clube_name]
                conn.execute(
                    "UPDATE contact_tags SET tag_id = ? WHERE tag_id = ?",
                    (clube_row["id"], legacy["id"]),
                )
                conn.execute("DELETE FROM tags WHERE id = ?", (legacy["id"],))
                logger.info("Migration: merged legacy pipeline tag %s into %s", base, clube_name)
                existing[clube_name] = clube_row
            else:
                conn.execute("UPDATE tags SET name = ? WHERE id = ?", (clube_name, legacy["id"]))
                logger.info("Migration: renamed pipeline tag %s -> %s", base, clube_name)
                existing[clube_name] = legacy
            existing.pop(base, None)
        elif clube_name not in existing:
            conn.execute("INSERT INTO tags (name, color) VALUES (?, ?)", (clube_name, "#3E7A68"))
            logger.info("Migration: created pipeline tag %s", clube_name)
        if reset_name not in existing:
            color = (existing.get(clube_name) or legacy or {"color": "#3E7A68"})["color"]
            conn.execute("INSERT INTO tags (name, color) VALUES (?, ?)", (reset_name, color))
            logger.info("Migration: created pipeline tag %s", reset_name)
    conn.commit()

    # Migration: add stage_changed_at column to contacts
    if "stage_changed_at" not in cols:
        conn.execute("ALTER TABLE contacts ADD COLUMN stage_changed_at REAL")
        conn.commit()
        logger.info("Migration: added stage_changed_at column to contacts")


def get_db() -> sqlite3.Connection:
    """Return a thread-local SQLite connection (created on first access)."""
    if _db_path is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = sqlite3.connect(str(_db_path), check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.row_factory = sqlite3.Row
        _local.conn = conn
    return conn
