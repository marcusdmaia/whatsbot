"""Scheduled message endpoints for one-off conversation follow-ups."""

import asyncio
import logging
import mimetypes
import re
import time
from pathlib import Path

from fastapi import File, Form, UploadFile

from db.repositories import agent_repo, scheduled_message_repo
from server.helpers import _err, _ok
from server.stage_campaigns import parse_schedule_timestamp

logger = logging.getLogger(__name__)


def _safe_filename(filename: str) -> str:
    name = Path(filename or "file").name
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", name)


def _infer_attachment_kind(filename: str, mime_type: str) -> str:
    mime = (mime_type or "").lower()
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("audio/"):
        return "audio"
    if mime == "application/pdf" or filename.lower().endswith(".pdf"):
        return "pdf"
    return "none"


def register_routes(app, deps):
    settings = deps.settings
    schedules_dir = settings.data_dir / "statics" / "scheduled"
    schedules_dir.mkdir(parents=True, exist_ok=True)

    @app.get("/api/contacts/{phone}/scheduled-messages")
    async def list_contact_scheduled_messages(phone: str, limit: int = 20):
        items = await asyncio.to_thread(scheduled_message_repo.list_scheduled_by_phone, phone, limit)
        return _ok(items)

    @app.post("/api/contacts/{phone}/schedule-message")
    async def create_contact_schedule(
        phone: str,
        message: str = Form(""),
        scheduled_at: str = Form(...),
        agent_id: str = Form(""),
        file: UploadFile | None = File(default=None),
    ):
        clean_message = (message or "").strip()
        if not clean_message and not file:
            return _err("Informe uma mensagem ou um anexo.")

        scheduled_ts = parse_schedule_timestamp(scheduled_at)
        if scheduled_ts is None:
            return _err("Informe data e hora do agendamento.")

        agent_value = None
        if str(agent_id).strip():
            try:
                agent_value = int(agent_id)
            except ValueError:
                return _err("Campo 'agent_id' inválido.")
            agent = await asyncio.to_thread(agent_repo.get_agent, agent_value)
            if not agent or not agent.get("active", False):
                return _err("Agente inválido.", status=400)

        attachment_kind = "none"
        attachment_path = None
        attachment_filename = None
        attachment_mime_type = None

        if file:
            content = await file.read()
            if not content:
                return _err("Arquivo vazio.")
            attachment_filename = _safe_filename(file.filename or "schedule-file")
            attachment_mime_type = file.content_type or mimetypes.guess_type(attachment_filename)[0] or "application/octet-stream"
            attachment_kind = _infer_attachment_kind(attachment_filename, attachment_mime_type)
            if attachment_kind == "none":
                return _err("O anexo precisa ser imagem, áudio ou PDF.")
            target = schedules_dir / f"{int(time.time() * 1000)}-{attachment_filename}"
            target.write_bytes(content)
            attachment_path = str(target.resolve())

        created = await asyncio.to_thread(
            scheduled_message_repo.create_scheduled_message,
            phone=phone,
            message=clean_message,
            scheduled_at=scheduled_ts,
            agent_id=agent_value,
            attachment_kind=attachment_kind,
            attachment_path=attachment_path,
            attachment_filename=attachment_filename,
            attachment_mime_type=attachment_mime_type,
        )
        return _ok(created)

    @app.post("/api/scheduled-messages/{schedule_id}/cancel")
    async def cancel_contact_schedule(schedule_id: int):
        current = await asyncio.to_thread(scheduled_message_repo.get_scheduled_message, schedule_id)
        if not current:
            return _err("Agendamento não encontrado.", status=404)
        updated = await asyncio.to_thread(scheduled_message_repo.finish_scheduled_message, schedule_id, status="cancelled")
        return _ok(updated)

    @app.delete("/api/scheduled-messages/{schedule_id}")
    async def delete_contact_schedule(schedule_id: int):
        ok = await asyncio.to_thread(scheduled_message_repo.delete_scheduled_message, schedule_id)
        if not ok:
            return _err("Agendamento não encontrado.", status=404)
        return _ok({"deleted": True})

