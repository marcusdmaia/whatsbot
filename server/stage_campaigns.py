"""Stage campaign execution helpers shared by routes and background workers."""

from __future__ import annotations

import asyncio
import logging
import mimetypes
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

from db.repositories import contact_repo, stage_campaign_repo
from gowa.client import GOWASendError, extract_msg_id

logger = logging.getLogger(__name__)


_BRT = timezone(timedelta(hours=-3))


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


async def _send_campaign_item(deps, campaign: dict, contact: dict) -> tuple[bool, str | None]:
    gowa_client = deps.gowa_client
    agent_handler = deps.agent_handler
    ws_manager = deps.ws_manager
    settings = deps.settings

    phone = contact.get("phone", "")
    if not phone:
        return False, "Contato sem telefone."

    deps.state.recent_outbound[phone] = time.time()

    agent_id = campaign.get("agent_id")
    stage_tag = str(campaign.get("stage_tag") or "").strip().lower()
    scope = "reset" if stage_tag.startswith("reset_") else "clube"
    if agent_id:
        try:
            cm = agent_handler._get_contact(phone)
            contact_repo.set_product_scope(cm.id, scope)
            cm.set_current_agent(int(agent_id))
            cm.set_trigger_unlocked(True)
            cm.set_ai_enabled(True)
            deps.state.recent_outbound[phone] = time.time()
            await ws_manager.broadcast("contact_agent_changed", {
                "phone": phone,
                "agent_id": int(agent_id),
            })
            await ws_manager.broadcast("contact_ai_toggled", {
                "phone": phone,
                "ai_enabled": True,
            })
        except Exception as e:
            logger.warning("[Campaign] Failed to bind agent %s to %s: %s", agent_id, phone, e)
    else:
        try:
            cm = agent_handler._get_contact(phone)
            contact_repo.set_product_scope(cm.id, scope)
        except Exception:
            pass

    message = (campaign.get("message") or "").strip()
    attachment_kind = _normalize_attachment_kind(campaign.get("attachment_kind"))
    attachment_path = (campaign.get("attachment_path") or "").strip()
    attachment_filename = (campaign.get("attachment_filename") or "").strip()
    caption = message or campaign.get("name") or attachment_filename or ""

    try:
        if attachment_kind == "image":
            if not attachment_path or not Path(attachment_path).exists():
                return False, "Arquivo de imagem nÃ£o encontrado."
            result = await asyncio.to_thread(gowa_client.send_image, phone, attachment_path, caption)
            media_type = "image"
            media_path = _relpath_or_abs(attachment_path, settings)
            msg_text = caption
        elif attachment_kind == "audio":
            if not attachment_path or not Path(attachment_path).exists():
                return False, "Arquivo de Ã¡udio nÃ£o encontrado."
            result = await asyncio.to_thread(gowa_client.send_audio, phone, attachment_path)
            media_type = "audio"
            media_path = _relpath_or_abs(attachment_path, settings)
            msg_text = caption
        elif attachment_kind == "pdf":
            if not attachment_path or not Path(attachment_path).exists():
                return False, "Arquivo PDF nÃ£o encontrado."
            result = await asyncio.to_thread(gowa_client.send_file, phone, attachment_path, caption)
            media_type = "document"
            media_path = _relpath_or_abs(attachment_path, settings)
            msg_text = caption
        else:
            result = await asyncio.to_thread(gowa_client.send_message, phone, message)
            media_type = None
            media_path = None
            msg_text = message

        msg_id = extract_msg_id(result)
        cm = agent_handler._get_contact(phone)
        cm.add_message(
            "assistant",
            msg_text,
            media_type=media_type,
            media_path=media_path,
            status="sent",
            msg_id=msg_id,
        )
        await ws_manager.broadcast("new_message", {
            "phone": phone,
            "message": {
                "role": "assistant",
                "content": msg_text,
                "ts": time.time(),
                "status": "sent",
                "msg_id": msg_id,
                "media_type": media_type,
                "media_path": media_path,
            },
        })
        return True, None
    except GOWASendError as e:
        logger.error("[Campaign] Send failed for %s: %s", phone, e)
        cm = agent_handler._get_contact(phone)
        cm.add_message(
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
                "content": f"Falha ao enviar campanha: {e}",
                "ts": time.time(),
            },
        })
        return False, str(e)
    except Exception as e:
        logger.exception("[Campaign] Unexpected send error for %s", phone)
        return False, str(e)


async def execute_stage_campaign(deps, campaign_id: int, *, force: bool = False) -> dict:
    """Execute one campaign, optionally forcing a manual run."""
    campaign = await asyncio.to_thread(stage_campaign_repo.claim_campaign, campaign_id, force=force)
    if not campaign:
        existing = await asyncio.to_thread(stage_campaign_repo.get_campaign, campaign_id)
        return {"ok": False, "error": "Campanha nÃ£o disponÃ­vel para execuÃ§Ã£o.", "campaign": existing}

    stage_tag = (campaign.get("stage_tag") or "").strip()
    if not stage_tag:
        await asyncio.to_thread(stage_campaign_repo.finish_campaign, campaign_id, status="failed", last_error="stage_tag vazio")
        return {"ok": False, "error": "stage_tag vazio", "campaign": campaign}

    batch_size = max(1, int(campaign.get("batch_size") or 1))
    pause_seconds = max(0, int(campaign.get("pause_seconds") or 0))
    max_batches = max(1, int(campaign.get("max_batches") or 1))

    targets = await asyncio.to_thread(stage_campaign_repo.list_contacts_by_stage, stage_tag)
    if not targets:
        await asyncio.to_thread(stage_campaign_repo.finish_campaign, campaign_id, status="completed", processed_delta=0)
        return {"ok": True, "message": "Nenhum contato encontrado para este estágio.", "campaign": campaign}

    total_allowed = batch_size * max_batches
    targets = targets[:total_allowed]

    sent = 0
    failed = 0
    processed = 0
    batches = [targets[i:i + batch_size] for i in range(0, len(targets), batch_size)]

    for batch_index, batch in enumerate(batches):
        current_state = await asyncio.to_thread(stage_campaign_repo.get_campaign, campaign_id)
        if current_state and current_state.get("status") == "cancelled":
            await asyncio.to_thread(stage_campaign_repo.finish_campaign, campaign_id, status="cancelled", last_error="Campanha cancelada.")
            return {
                "ok": True,
                "campaign": current_state,
                "processed": processed,
                "sent": sent,
                "failed": failed,
                "cancelled": True,
            }
        for contact in batch:
            current_state = await asyncio.to_thread(stage_campaign_repo.get_campaign, campaign_id)
            if current_state and current_state.get("status") == "cancelled":
                await asyncio.to_thread(stage_campaign_repo.finish_campaign, campaign_id, status="cancelled", last_error="Campanha cancelada.")
                return {
                    "ok": True,
                    "campaign": current_state,
                    "processed": processed,
                    "sent": sent,
                    "failed": failed,
                    "cancelled": True,
                }
            ok, error = await _send_campaign_item(deps, campaign, contact)
            processed += 1
            if ok:
                sent += 1
            else:
                failed += 1
            await asyncio.to_thread(stage_campaign_repo.bump_progress, campaign_id, processed=1, sent=1 if ok else 0, failed=0 if ok else 1)
            if processed < len(targets):
                await asyncio.sleep(2)
        if batch_index < len(batches) - 1 and pause_seconds > 0:
            await asyncio.sleep(pause_seconds)

    status = "completed" if failed == 0 else "completed"
    finished = await asyncio.to_thread(
        stage_campaign_repo.finish_campaign,
        campaign_id,
        status=status,
        processed_delta=0,
        sent_delta=0,
        failed_delta=0,
        last_error=None if failed == 0 else f"{failed} envio(s) falharam.",
    )
    return {
        "ok": True,
        "campaign": finished or campaign,
        "processed": processed,
        "sent": sent,
        "failed": failed,
    }


def parse_schedule_timestamp(value) -> float | None:
    """Parse a timestamp submitted by the UI."""
    if value in (None, "", 0):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_BRT)
        return dt.timestamp()
    except Exception:
        return None
