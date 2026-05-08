CREATE TABLE IF NOT EXISTS config (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    phone           TEXT    NOT NULL UNIQUE,
    name            TEXT    NOT NULL DEFAULT '',
    email           TEXT    NOT NULL DEFAULT '',
    profession      TEXT    NOT NULL DEFAULT '',
    company         TEXT    NOT NULL DEFAULT '',
    address         TEXT    NOT NULL DEFAULT '',
    ai_enabled      INTEGER NOT NULL DEFAULT 1,
    is_group        INTEGER NOT NULL DEFAULT 0,
    group_name      TEXT    NOT NULL DEFAULT '',
    is_archived     INTEGER NOT NULL DEFAULT 0,
    archived_by_app INTEGER NOT NULL DEFAULT 0,
    can_send        INTEGER NOT NULL DEFAULT 1,
    trigger_unlocked INTEGER NOT NULL DEFAULT 0,
    current_agent_id INTEGER,
    current_agent_assigned_at REAL,
    stage_changed_at REAL,
    unread_count    INTEGER NOT NULL DEFAULT 0,
    unread_ai_count INTEGER NOT NULL DEFAULT 0,
    created_at      REAL    NOT NULL,
    updated_at      REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_contacts_updated ON contacts(updated_at);
CREATE INDEX IF NOT EXISTS idx_contacts_archived ON contacts(is_archived);
CREATE INDEX IF NOT EXISTS idx_contacts_current_agent ON contacts(current_agent_id);

CREATE TABLE IF NOT EXISTS observations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    text       TEXT    NOT NULL,
    created_at REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_obs_contact ON observations(contact_id);

CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    role       TEXT    NOT NULL,
    content    TEXT    NOT NULL DEFAULT '',
    ts         REAL    NOT NULL,
    media_type TEXT,
    media_path TEXT,
    status     TEXT,
    msg_id     TEXT
);
CREATE INDEX IF NOT EXISTS idx_msg_contact_ts ON messages(contact_id, ts);
CREATE INDEX IF NOT EXISTS idx_msg_id ON messages(msg_id);

CREATE TABLE IF NOT EXISTS usage (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id        INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    call_type         TEXT    NOT NULL,
    model             TEXT    NOT NULL,
    prompt_tokens     INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    total_tokens      INTEGER NOT NULL DEFAULT 0,
    cost_usd          REAL    NOT NULL DEFAULT 0.0,
    ts                REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_contact_ts ON usage(contact_id, ts);
CREATE INDEX IF NOT EXISTS idx_usage_ts ON usage(ts);

CREATE TABLE IF NOT EXISTS tags (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT    NOT NULL UNIQUE,
    color TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS contact_tags (
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    tag_id     INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (contact_id, tag_id)
);
CREATE INDEX IF NOT EXISTS idx_ct_tag ON contact_tags(tag_id);

CREATE TABLE IF NOT EXISTS image_library (
     id INTEGER PRIMARY KEY,
     label TEXT UNIQUE,
     filename TEXT,
     mime_type TEXT,
     storage_path TEXT,
     description TEXT,
     storage_url TEXT,
     created_at REAL
);

CREATE TABLE IF NOT EXISTS stage_campaigns (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    name                 TEXT    NOT NULL,
    stage_tag            TEXT    NOT NULL,
    agent_id             INTEGER,
    message              TEXT    NOT NULL DEFAULT '',
    attachment_kind      TEXT    NOT NULL DEFAULT 'none',
    attachment_path      TEXT,
    attachment_filename   TEXT,
    attachment_mime_type TEXT,
    scheduled_at         REAL    NOT NULL,
    status               TEXT    NOT NULL DEFAULT 'scheduled',
    batch_size           INTEGER NOT NULL DEFAULT 2,
    pause_seconds        INTEGER NOT NULL DEFAULT 40,
    max_batches          INTEGER NOT NULL DEFAULT 1,
    processed_count      INTEGER NOT NULL DEFAULT 0,
    sent_count           INTEGER NOT NULL DEFAULT 0,
    failed_count         INTEGER NOT NULL DEFAULT 0,
    created_at           REAL    NOT NULL,
    updated_at           REAL    NOT NULL,
    started_at           REAL,
    completed_at         REAL,
    last_error           TEXT
);
CREATE INDEX IF NOT EXISTS idx_stage_campaigns_status ON stage_campaigns(status, scheduled_at);
CREATE INDEX IF NOT EXISTS idx_stage_campaigns_stage ON stage_campaigns(stage_tag);
CREATE INDEX IF NOT EXISTS idx_stage_campaigns_agent ON stage_campaigns(agent_id);

CREATE TABLE IF NOT EXISTS scheduled_messages (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id           INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    message              TEXT    NOT NULL DEFAULT '',
    scheduled_at         REAL    NOT NULL,
    agent_id             INTEGER,
    attachment_kind      TEXT    NOT NULL DEFAULT 'none',
    attachment_path      TEXT,
    attachment_filename   TEXT,
    attachment_mime_type TEXT,
    status               TEXT    NOT NULL DEFAULT 'scheduled',
    created_at           REAL    NOT NULL,
    updated_at           REAL    NOT NULL,
    started_at           REAL,
    completed_at         REAL,
    last_error           TEXT
);
CREATE INDEX IF NOT EXISTS idx_scheduled_messages_status ON scheduled_messages(status, scheduled_at);
CREATE INDEX IF NOT EXISTS idx_scheduled_messages_contact ON scheduled_messages(contact_id);
CREATE INDEX IF NOT EXISTS idx_scheduled_messages_agent ON scheduled_messages(agent_id);

CREATE TABLE IF NOT EXISTS agents (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL UNIQUE,
    description   TEXT    NOT NULL DEFAULT '',
    system_prompt TEXT    NOT NULL DEFAULT '',
    model         TEXT    NOT NULL DEFAULT '',
    audio_model   TEXT    NOT NULL DEFAULT '',
    image_model   TEXT    NOT NULL DEFAULT '',
    invoke_mode   TEXT    NOT NULL DEFAULT 'always',
    active        INTEGER NOT NULL DEFAULT 1,
    created_at    REAL    NOT NULL,
    updated_at    REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_agents_active ON agents(active);

CREATE TABLE IF NOT EXISTS agent_triggers (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword    TEXT    NOT NULL,
    match_mode TEXT    NOT NULL DEFAULT 'starts_with',
    agent_id   INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    priority   INTEGER NOT NULL DEFAULT 100,
    active     INTEGER NOT NULL DEFAULT 1,
    created_at REAL    NOT NULL,
    updated_at REAL    NOT NULL,
    UNIQUE(keyword, match_mode, agent_id)
);
CREATE INDEX IF NOT EXISTS idx_agent_triggers_active ON agent_triggers(active, priority, id);
CREATE INDEX IF NOT EXISTS idx_agent_triggers_agent ON agent_triggers(agent_id);

CREATE TABLE IF NOT EXISTS unread_msg_ids (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    msg_id     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_unread_contact ON unread_msg_ids(contact_id);

CREATE TABLE IF NOT EXISTS executions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    phone        TEXT    NOT NULL,
    trigger_type TEXT    NOT NULL DEFAULT 'webhook',
    status       TEXT    NOT NULL DEFAULT 'running',
    started_at   REAL    NOT NULL,
    completed_at REAL,
    error        TEXT
);
CREATE INDEX IF NOT EXISTS idx_exec_started ON executions(started_at);

CREATE TABLE IF NOT EXISTS execution_steps (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    execution_id INTEGER NOT NULL REFERENCES executions(id) ON DELETE CASCADE,
    step_type    TEXT    NOT NULL,
    status       TEXT    NOT NULL DEFAULT 'ok',
    data         TEXT,
    ts           REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_step_exec ON execution_steps(execution_id);
