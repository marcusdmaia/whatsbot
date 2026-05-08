"""Helpers for scheduled one-off conversation messages."""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path

from db.repositories import agent_repo, scheduled_message_repo
from gowa.client import GOWASendError, extract_msg_id

logger = logging.getLogger(__name__)


def _normalize_attachment_kind(kind: str) -> str:
    value = (kind or "none").strip().lower()
    if value in {"image", "audio", "pdf"}:
        return value
    return "none"


def _relpath_or_abs(path: str, settings) -> str:
    if not path:
        return ""
    try:
        rel = Path(path).resolve().relative_to(settings.data_dir)
        return rel.as_posix()
    except Exception:
        return path


async def _send_scheduled_item(deps, schedule: dict) -> tuple[bool, str | None]:
    gowa_client = deps.gowa_client
    agent_handler = deps.agent_handler
    ws_manager = deps.ws_manager
    settings = deps.settings

    phone = schedule.get("phone", "")
    if not phone:
        return False, "Contato sem telefone."

    state_contact = agent_handler._get_contact(phone)
    deps.state.recent_outbound[phone] = time.time()

    agent_id = schedule.get("agent_id")
    agent_mode = False
    if agent_id not in (None, "", 0, "0"):
        try:
            agent = await asyncio.to_thread(agent_repo.get_agent, int(agent_id))
            if agent and agent.get("active", False):
                agent_mode = True
                state_contact.set_current_agent(int(agent_id))
                state_contact.set_trigger_unlocked(True)
                state_contact.set_ai_enabled(True)
                await ws_manager.broadcast("contact_agent_changed", {"phone": phone, "agent_id": int(agent_id)})
                await ws_manager.broadcast("contact_ai_toggled", {"phone": phone, "ai_enabled": True})
        except Exception as e:
            logger.warning("[Schedule] Failed to bind agent %s to %s: %s", agent_id, phone, e)
    if not agent_mode:
        state_contact.set_current_agent(None)
        state_contact.set_trigger_unlocked(False)
        state_contact.set_ai_enabled(False)
        await ws_manager.broadcast("contact_agent_changed", {"phone": phone, "agent_id": None})
        await ws_manager.broadcast("contact_ai_toggled", {"phone": phone, "ai_enabled": False})

    message = (schedule.get("message") or "").strip()
    attachment_kind = _normalize_attachment_kind(schedule.get("attachment_kind"))
    attachment_path = (schedule.get("attachment_path") or "").strip()
    attachment_filename = (schedule.get("attachment_filename") or "").strip()
    caption = message or attachment_filename or ""

    try:
        if attachment_kind == "image":
            if not attachment_path or not Path(attachment_path).exists():
                return False, "Arquivo de imagem nao encontrado."
            result = await asyncio.to_thread(gowa_client.send_image, phone, attachment_path, caption)
            media_type = "image"
            media_path = _relpath_or_abs(attachment_path, settings)
            msg_text = caption
        elif attachment_kind == "audio":
            if not attachment_path or not Path(attachment_path).exists():
                return False, "Arquivo de audio nao encontrado."
            result = await asyncio.to_thread(gowa_client.send_audio, phone, attachment_path)
            media_type = "audio"
            media_path = _relpath_or_abs(attachment_path, settings)
            msg_text = caption
        elif attachment_kind == "pdf":
            if not attachment_path or not Path(attachment_path).exists():
                return False, "Arquivo PDF nao encontrado."
            result = await asyncio.to_thread(gowa_client.send_file, phone, attachment_path, caption)
            media_type = "document"
            media_path = _relpath_or_abs(attachment_path, settings)
            msg_text = caption
        else:
            if not message:
                return False, "Mensagem vazia."
            result = await asyncio.to_thread(gowa_client.send_message, phone, message)
            media_type = None
            media_path = None
            msg_text = message

        msg_id = extract_msg_id(result)
        state_contact.add_message(
            "assistant" if agent_mode else "operator",
            msg_text,
            media_type=media_type,
            media_path=media_path,
            status="sent",
            msg_id=msg_id,
        )
        await ws_manager.broadcast("new_message", {
            "phone": phone,
            "message": {
                "role": "assistant" if agent_id not in (None, "", 0, "0") else "operator",
                "content": msg_text,
                "ts": time.time(),
                "status": "sent",
                "msg_id": msg_id,
                "media_type": media_type,
                "media_path": media_path,
                "agent_mode": agent_mode,
            },
        })
        return True, None
    except GOWASendError as e:
        logger.error("[Schedule] Send failed for %s: %s", phone, e)
        state_contact.add_message(
            "assistant",
            caption or message,
            media_type=attachment_kind if attachment_kind != "pdf" else "document",
            media_path=_relpath_or_abs(attachment_path, settings) if attachment_path else None,
            status="failed",
        )
        await ws_manager.broadcast("new_message", {
            "phone": phone,
            "message": {
                "role": "error",
                "content": f"Falha ao enviar mensagem agendada: {e}",
                "ts": time.time(),
            },
        })
        return False, str(e)
    except Exception as e:
        logger.exception("[Schedule] Unexpected send error for %s", phone)
        return False, str(e)


async def execute_scheduled_message(deps, schedule_id: int, *, force: bool = False) -> dict:
    schedule = await asyncio.to_thread(scheduled_message_repo.claim_scheduled_message, schedule_id, force=force)
    if not schedule:
        existing = await asyncio.to_thread(scheduled_message_repo.get_scheduled_message, schedule_id)
        return {"ok": False, "error": "Agendamento nao disponivel.", "schedule": existing}

    ok, error = await _send_scheduled_item(deps, schedule)
    if ok:
        finished = await asyncio.to_thread(scheduled_message_repo.finish_scheduled_message, schedule_id, status="sent")
        return {"ok": True, "schedule": finished or schedule}

    finished = await asyncio.to_thread(scheduled_message_repo.finish_scheduled_message, schedule_id, status="failed", last_error=error)
    return {"ok": False, "error": error or "Falha ao enviar agendamento.", "schedule": finished or schedule}
