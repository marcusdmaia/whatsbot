"""Contact CRUD and messaging endpoints."""

import asyncio
import logging
import mimetypes
import time
from pathlib import Path

from fastapi import File, Form, Request, Response, UploadFile
from fastapi.responses import FileResponse
from gowa.client import GOWASendError, extract_msg_id

from db.repositories import agent_repo, contact_repo, message_repo, image_repo
from server.helpers import _ok, _err

logger = logging.getLogger(__name__)


def register_routes(app, deps):
    agent_handler = deps.agent_handler
    gowa_client = deps.gowa_client
    ws_manager = deps.ws_manager
    state = deps.state
    settings = deps.settings
    statics_senditems_dir = deps.statics_senditems_dir

    async def _send_read_receipts(phone: str, msg_ids: list[str]):
        """Send read receipts to GOWA in background (best-effort)."""
        for mid in msg_ids:
            try:
                await asyncio.to_thread(gowa_client.mark_as_read, mid, phone)
                logger.info("[ReadReceipt] Sent for %s msg %s", phone, mid)
            except Exception as e:
                logger.warning("[ReadReceipt] Failed for %s msg %s: %s", phone, mid, e)

    @app.get("/api/contacts")
    async def list_contacts(q: str = "", archived: bool = False):
        """List all contacts with summary info."""
        results = await asyncio.to_thread(contact_repo.list_contacts, q, archived)
        return _ok(results)

    @app.post("/api/contacts/check-phone")
    async def check_phone(request: Request):
        """Check if a phone number is registered on WhatsApp."""
        body = await request.json()
        phone = (body.get("phone") or "").strip()
        if not phone:
            return _err("Campo 'phone' Ã© obrigatÃ³rio.")

        # Normalize: strip non-digits, ensure country code
        digits = "".join(c for c in phone if c.isdigit())
        if len(digits) < 10:
            return _err("NÃºmero invÃ¡lido. Informe DDD + nÃºmero.")
        if not digits.startswith("55"):
            digits = "55" + digits

        try:
            result = await asyncio.to_thread(gowa_client.check_phone, digits)
        except GOWASendError as e:
            return _err(f"Erro ao verificar nÃºmero: {e}")

        registered = result.get("registered", False)
        name = result.get("name", "")
        # Use canonical phone from WhatsApp (avoids BR 12/13 digit duplicates)
        canonical = result.get("canonical_phone", digits) if registered else digits

        # If registered, pre-create contact with WhatsApp name and AI setting
        if registered:
            ai_default = settings.get("default_ai_enabled", True)
            def _save():
                contact_repo.get_or_create(canonical, default_ai_enabled=ai_default)
                if name:
                    c = contact_repo.get_by_phone(canonical)
                    if c and not c["name"]:
                        contact_repo.update(c["id"], name=f"~{name}")
            await asyncio.to_thread(_save)

        return _ok({
            "phone": canonical,
            "registered": registered,
            "jid": result.get("jid", ""),
            "name": name,
        })

    @app.get("/api/contacts/{phone}")
    async def get_contact(phone: str, mark_read: bool = True):
        """Return full contact data including conversation history."""
        def _load():
            data = contact_repo.get_full_contact(phone)
            if data is None:
                # Auto-create contact for verified phone numbers
                ai_default = settings.get("default_ai_enabled", True)
                contact_repo.get_or_create(phone, default_ai_enabled=ai_default)
                data = contact_repo.get_full_contact(phone)
            if data is None:
                return None, []
            contact_id = data["id"]
            # Mark as read when viewing contact (skip if mark_read=false)
            msg_ids = []
            if mark_read and (data.get("unread_count", 0) > 0 or data.get("unread_ai_count", 0) > 0):
                msg_ids = contact_repo.mark_as_read(contact_id)
                data["unread_count"] = 0
                data["unread_ai_count"] = 0
                # Update in-memory cache
                if phone in agent_handler._contacts:
                    agent_handler._contacts[phone].unread_count = 0
                    agent_handler._contacts[phone].unread_ai_count = 0
            # Load messages
            data["messages"] = message_repo.get_all(contact_id)
            # Load usage for the full response
            data["usage"] = []
            return data, msg_ids
        data, msg_ids = await asyncio.to_thread(_load)
        if data is None:
            return _err("Contato nÃ£o encontrado.", status=404)
        if msg_ids:
            asyncio.create_task(_send_read_receipts(phone, msg_ids))
        # Check group send permissions (fresh check on every contact load)
        if data.get("is_group") and state.bot_phone:
            try:
                can_send = await asyncio.to_thread(
                    gowa_client.can_bot_send_in_group, phone, state.bot_phone)
                if data.get("can_send", True) != can_send:
                    await asyncio.to_thread(
                        contact_repo.update, data["id"], can_send=1 if can_send else 0)
                    data["can_send"] = can_send
                    if phone in agent_handler._contacts:
                        agent_handler._contacts[phone].can_send = can_send
            except Exception as e:
                logger.warning("[Contact] Failed to check group send permission: %s", e)
        return _ok(data)

    @app.delete("/api/contacts/{phone}")
    async def delete_contact(phone: str):
        """Permanently delete a contact and all associated data."""
        def _delete():
            data = contact_repo.get_by_phone(phone)
            if data is None:
                return False
            contact_repo.delete(data["id"])
            # Clear in-memory cache
            agent_handler._contacts.pop(phone, None)
            return True
        found = await asyncio.to_thread(_delete)
        if not found:
            return _err("Contato nÃ£o encontrado.", status=404)
        logger.info("[Contact] Deleted contact %s", phone)
        await ws_manager.broadcast("contact_deleted", {"phone": phone})
        return _ok({"message": "Contato apagado."})

    @app.post("/api/contacts/{phone}/archive")
    async def archive_contact(phone: str, body: dict):
        """Archive or unarchive a contact (by app)."""
        archived = body.get("archived")
        if archived is None:
            return _err("Campo 'archived' Ã© obrigatÃ³rio.")
        def _archive():
            data = contact_repo.get_by_phone(phone)
            if data is None:
                return None
            contact_repo.set_archived(data["id"], bool(archived), by_app=True)
            # Update in-memory cache
            if phone in agent_handler._contacts:
                agent_handler._contacts[phone].is_archived = bool(archived)
                agent_handler._contacts[phone].archived_by_app = bool(archived)
            return bool(archived)
        result = await asyncio.to_thread(_archive)
        if result is None:
            return _err("Contato nÃ£o encontrado.", status=404)
        logger.info("[Contact] %s contact %s", "Archived" if result else "Unarchived", phone)
        await ws_manager.broadcast("contact_archived", {"phone": phone, "archived": result})
        return _ok({"archived": result})

    @app.post("/api/contacts/{phone}/send")
    async def send_to_contact(phone: str, body: dict):
        """Send a manual message to a contact (operator-initiated, no LLM)."""
        message = (body.get("message") or "").strip()
        if not message:
            return _err("Campo 'message' Ã© obrigatÃ³rio.")

        agent_id_raw = body.get("agent_id")
        agent_id = None
        if agent_id_raw not in (None, "", 0, "0"):
            try:
                agent_id = int(agent_id_raw)
            except ValueError:
                return _err("Campo 'agent_id' é inválido.")
            agent = await asyncio.to_thread(agent_repo.get_agent, agent_id)
            if not agent or not agent.get("active", False):
                return _err("Agente inválido.", status=400)
        # Track sent message to filter GOWA echo-backs (must be before send)
        state.recently_sent[f"{phone}:{message[:120]}"] = time.time()
        state.recent_outbound[phone] = time.time()

        def _apply_sender_state():
            contact = agent_handler._get_contact(phone)
            if agent_id is not None:
                contact.set_current_agent(agent_id)
                contact.set_trigger_unlocked(True)
                contact.set_ai_enabled(True)
            else:
                contact.set_current_agent(None)
                contact.set_trigger_unlocked(False)
                contact.set_ai_enabled(False)
            return contact.ai_enabled, contact.current_agent_id

        ai_enabled, current_agent_id = await asyncio.to_thread(_apply_sender_state)

        # Try to send via GOWA â€” always save message (with status on failure)
        send_failed = False
        error_msg = ""
        send_result = None
        try:
            send_result = await asyncio.to_thread(gowa_client.send_message, phone, message)
        except GOWASendError as e:
            logger.error("[Send] Failed to send message to %s: %s", phone, e)
            send_failed = True
            error_msg = str(e)
        except Exception as e:
            logger.error("[Send] Failed to send message to %s: %s", phone, e)
            send_failed = True
            error_msg = str(e)

        msg_id = extract_msg_id(send_result) if not send_failed else None

        # Always save to contact memory (with status="failed" if send failed)
        try:
            if agent_id is not None:
                msg_data = await asyncio.to_thread(
                    agent_handler.save_assistant_message, phone, message,
                    status="failed" if send_failed else "sent",
                    msg_id=msg_id,
                )
            else:
                msg_data = await asyncio.to_thread(
                    agent_handler.save_operator_message, phone, message,
                    status="failed" if send_failed else "sent",
                    msg_id=msg_id,
                )
        except Exception as e:
            logger.error("[Send] Failed to save message for %s: %s", phone, e)
            return _err(f"Erro ao salvar mensagem: {e}", status=500)

        if send_failed:
            # Broadcast error event for frontend toast/error bubble
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Falha ao enviar mensagem: {error_msg}",
                    "ts": time.time(),
                },
            })
            await ws_manager.broadcast("contact_ai_toggled", {
                "phone": phone,
                "ai_enabled": ai_enabled,
            })
            await ws_manager.broadcast("contact_agent_changed", {
                "phone": phone,
                "agent_id": current_agent_id,
            })
            return _err(f"Falha ao enviar mensagem: {error_msg}", status=500)

        logger.info("[Send] Manual message to %s: %s", phone, message[:80])
        await ws_manager.broadcast("contact_ai_toggled", {
            "phone": phone,
            "ai_enabled": ai_enabled,
        })
        await ws_manager.broadcast("contact_agent_changed", {
            "phone": phone,
            "agent_id": current_agent_id,
        })

        # Broadcast to all WS clients
        await ws_manager.broadcast("new_message", {
            "phone": phone,
            "message": msg_data,
        })

        return _ok({"message": "Mensagem enviada.", "msg_id": msg_id})

    @app.post("/api/contacts/{phone}/transfer-agent")
    async def transfer_contact_agent(phone: str, body: dict):
        """Transfer contact to a specific agent."""
        agent_id_raw = body.get("agent_id")
        reason = (body.get("reason") or "").strip()

        if not agent_id_raw:
            return _err("Campo 'agent_id' é obrigatório.")

        try:
            agent_id = int(agent_id_raw)
        except ValueError:
            return _err("Campo 'agent_id' é inválido.")

        agent = await asyncio.to_thread(agent_repo.get_agent, agent_id)
        if not agent or not agent.get("active", False):
            return _err("Agente inválido ou inativo.", status=400)

        def _transfer_agent():
            contact = agent_handler._get_contact(phone)
            contact.set_current_agent(agent_id)
            contact.set_trigger_unlocked(True)
            contact.set_ai_enabled(True)
            contact.save()
            return contact

        contact = await asyncio.to_thread(_transfer_agent)

        logger.info("[Transfer] Contact %s transferred to agent %s (%s)",
                   phone, agent.get("name", ""), reason)

        # Broadcast agent change to all WS clients
        await ws_manager.broadcast("contact_agent_changed", {
            "phone": phone,
            "agent_id": agent_id,
            "agent_name": agent.get("name", ""),
            "reason": reason,
        })

        return _ok({
            "agent_id": agent_id,
            "agent_name": agent.get("name", ""),
            "transferred": True
        })

    @app.post("/api/contacts/{phone}/retry-send")
    async def retry_send_to_contact(phone: str, body: dict):
        """Retry sending a message that previously failed."""
        message = (body.get("message") or "").strip()
        if not message:
            return _err("Campo 'message' Ã© obrigatÃ³rio.")

        # Track for echo-back filtering
        state.recently_sent[f"{phone}:{message[:120]}"] = time.time()
        state.recent_outbound[phone] = time.time()

        def _pause_sender_state():
            contact = agent_handler._get_contact(phone)
            contact.set_current_agent(None)
            contact.set_trigger_unlocked(False)
            contact.set_ai_enabled(False)
            return contact.ai_enabled, contact.current_agent_id

        ai_enabled, current_agent_id = await asyncio.to_thread(_pause_sender_state)

        send_result = None
        try:
            send_result = await asyncio.to_thread(gowa_client.send_message, phone, message)
        except GOWASendError as e:
            logger.error("[Retry] Failed to resend to %s: %s", phone, e)
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Falha ao reenviar mensagem: {e}",
                    "ts": time.time(),
                },
            })
            return _err(f"Falha ao reenviar: {e}", status=500)
        except Exception as e:
            logger.error("[Retry] Failed to resend to %s: %s", phone, e)
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Erro inesperado ao reenviar: {e}",
                    "ts": time.time(),
                },
            })
            return _err(f"Erro ao reenviar: {e}", status=500)

        msg_id = extract_msg_id(send_result)
        state.recent_outbound[phone] = time.time()
        await ws_manager.broadcast("contact_ai_toggled", {"phone": phone, "ai_enabled": ai_enabled})
        await ws_manager.broadcast("contact_agent_changed", {"phone": phone, "agent_id": current_agent_id})

        # Mark the existing failed message as sent
        try:
            await asyncio.to_thread(agent_handler.mark_message_sent, phone, message, msg_id)
        except Exception as e:
            logger.error("[Retry] Failed to update message status for %s: %s", phone, e)

        state.msg_count += 1
        logger.info("[Retry] Resent to %s: %s", phone, message[:80])
        return _ok({"message": "Mensagem reenviada."})

    @app.post("/api/contacts/{phone}/send-image")
    async def send_image_to_contact(
        phone: str,
        image: UploadFile = File(...),
        caption: str = Form(""),
    ):
        """Send an image to a contact (operator-initiated)."""
        suffix = Path(image.filename or "img.png").suffix or ".png"
        dest = statics_senditems_dir / f"{int(time.time() * 1000)}{suffix}"
        content = await image.read()
        dest.write_bytes(content)
        state.recent_outbound[phone] = time.time()

        def _pause_image_sender_state():
            contact = agent_handler._get_contact(phone)
            contact.set_current_agent(None)
            contact.set_trigger_unlocked(False)
            contact.set_ai_enabled(False)
            return contact.ai_enabled, contact.current_agent_id

        ai_enabled, current_agent_id = await asyncio.to_thread(_pause_image_sender_state)

        send_result = None
        try:
            send_result = await asyncio.to_thread(gowa_client.send_image, phone, str(dest), caption)
        except GOWASendError as e:
            logger.error("[Send] Failed to send image to %s: %s", phone, e)
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Falha ao enviar imagem: {e}",
                    "ts": time.time(),
                },
            })
            return _err(f"Falha ao enviar imagem: {e}", status=500)
        except Exception as e:
            logger.error("[Send] Failed to send image to %s: %s", phone, e)
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Erro inesperado ao enviar imagem: {e}",
                    "ts": time.time(),
                },
            })
            return _err(f"Erro ao enviar imagem: {e}", status=500)

        msg_id = extract_msg_id(send_result)
        state.recent_outbound[phone] = time.time()

        # Relative path for storage and frontend
        rel_path = f"statics/senditems/{dest.name}"
        msg_data = {
            "role": "assistant",
            "content": caption,
            "ts": time.time(),
            "media_type": "image",
            "media_path": rel_path,
            "status": "sent",
            "msg_id": msg_id,
        }
        contact = agent_handler._get_contact(phone)
        contact.add_message("assistant", caption, media_type="image", media_path=rel_path,
                            status="sent", msg_id=msg_id)

        await ws_manager.broadcast("contact_ai_toggled", {"phone": phone, "ai_enabled": ai_enabled})
        await ws_manager.broadcast("contact_agent_changed", {"phone": phone, "agent_id": current_agent_id})
        await ws_manager.broadcast("new_message", {"phone": phone, "message": msg_data})
        logger.info("[Send] Image sent to %s", phone)
        return _ok({"message": "Imagem enviada."})

    @app.post("/api/contacts/{phone}/send-audio")
    async def send_audio_to_contact(
        phone: str,
        audio: UploadFile = File(...),
    ):
        """Send an audio file to a contact (operator-initiated)."""
        suffix = Path(audio.filename or "voice.ogg").suffix or ".ogg"
        dest = statics_senditems_dir / f"{int(time.time() * 1000)}{suffix}"
        content = await audio.read()
        dest.write_bytes(content)
        state.recent_outbound[phone] = time.time()

        def _pause_audio_sender_state():
            contact = agent_handler._get_contact(phone)
            contact.set_current_agent(None)
            contact.set_trigger_unlocked(False)
            contact.set_ai_enabled(False)
            return contact.ai_enabled, contact.current_agent_id

        ai_enabled, current_agent_id = await asyncio.to_thread(_pause_audio_sender_state)

        send_result = None
        try:
            send_result = await asyncio.to_thread(gowa_client.send_audio, phone, str(dest))
        except GOWASendError as e:
            logger.error("[Send] Failed to send audio to %s: %s", phone, e)
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Falha ao enviar Ã¡udio: {e}",
                    "ts": time.time(),
                },
            })
            return _err(f"Falha ao enviar Ã¡udio: {e}", status=500)
        except Exception as e:
            logger.error("[Send] Failed to send audio to %s: %s", phone, e)
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Erro inesperado ao enviar Ã¡udio: {e}",
                    "ts": time.time(),
                },
            })
            return _err(f"Erro ao enviar Ã¡udio: {e}", status=500)

        msg_id = extract_msg_id(send_result)
        state.recent_outbound[phone] = time.time()

        rel_path = f"statics/senditems/{dest.name}"
        msg_data = {
            "role": "assistant",
            "content": "[Ãudio]",
            "ts": time.time(),
            "media_type": "audio",
            "media_path": rel_path,
            "status": "sent",
            "msg_id": msg_id,
        }
        contact = agent_handler._get_contact(phone)
        contact.add_message("assistant", "[Ãudio]", media_type="audio", media_path=rel_path,
                            status="sent", msg_id=msg_id)

        await ws_manager.broadcast("contact_ai_toggled", {"phone": phone, "ai_enabled": ai_enabled})
        await ws_manager.broadcast("contact_agent_changed", {"phone": phone, "agent_id": current_agent_id})
        await ws_manager.broadcast("new_message", {"phone": phone, "message": msg_data})
        logger.info("[Send] Audio sent to %s", phone)
        return _ok({"message": "Ãudio enviado."})

    @app.post("/api/contacts/{phone}/send-attachment")
    async def send_attachment_to_contact(
        phone: str,
        file: UploadFile = File(...),
        caption: str = Form(""),
        agent_id: str = Form(""),
    ):
        """Send an image, audio or PDF to a contact (operator-initiated)."""
        suffix = Path(file.filename or "attachment.bin").suffix or ""
        content_type = file.content_type or mimetypes.guess_type(file.filename or "")[0] or "application/octet-stream"
        lower_name = (file.filename or "").lower()
        if content_type.startswith("image/"):
            attachment_kind = "image"
        elif content_type.startswith("audio/"):
            attachment_kind = "audio"
        elif content_type == "application/pdf" or lower_name.endswith(".pdf") or suffix.lower() == ".pdf":
            attachment_kind = "pdf"
        else:
            return _err("O anexo precisa ser imagem, áudio ou PDF.")

        dest_suffix = suffix or (".pdf" if attachment_kind == "pdf" else ".bin")
        dest = statics_senditems_dir / f"{int(time.time() * 1000)}{dest_suffix}"
        content = await file.read()
        if not content:
            return _err("Arquivo vazio.")
        dest.write_bytes(content)
        msg_text = (caption or file.filename or "").strip()
        state.recently_sent[f"{phone}:{msg_text[:120]}"] = time.time()
        state.recent_outbound[phone] = time.time()

        resolved_agent_id = None
        if agent_id not in (None, "", 0, "0"):
            try:
                resolved_agent_id = int(agent_id)
            except ValueError:
                return _err("Campo 'agent_id' é inválido.")
            agent = await asyncio.to_thread(agent_repo.get_agent, resolved_agent_id)
            if not agent or not agent.get("active", False):
                return _err("Agente inválido.", status=400)

        def _apply_sender_state():
            contact = agent_handler._get_contact(phone)
            if resolved_agent_id is not None:
                contact.set_current_agent(resolved_agent_id)
                contact.set_trigger_unlocked(True)
                contact.set_ai_enabled(True)
            else:
                contact.set_current_agent(None)
                contact.set_trigger_unlocked(False)
                contact.set_ai_enabled(False)
            return contact.ai_enabled, contact.current_agent_id

        ai_enabled, current_agent_id = await asyncio.to_thread(_apply_sender_state)

        send_result = None
        try:
            if attachment_kind == "image":
                send_result = await asyncio.to_thread(gowa_client.send_image, phone, str(dest), caption)
            elif attachment_kind == "audio":
                send_result = await asyncio.to_thread(gowa_client.send_audio, phone, str(dest))
            else:
                send_result = await asyncio.to_thread(gowa_client.send_file, phone, str(dest), caption)
        except GOWASendError as e:
            logger.error("[Send] Failed to send attachment to %s: %s", phone, e)
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Falha ao enviar anexo: {e}",
                    "ts": time.time(),
                },
            })
            return _err(f"Falha ao enviar anexo: {e}", status=500)
        except Exception as e:
            logger.error("[Send] Failed to send attachment to %s: %s", phone, e)
            await ws_manager.broadcast("new_message", {
                "phone": phone,
                "message": {
                    "role": "error",
                    "content": f"Erro inesperado ao enviar anexo: {e}",
                    "ts": time.time(),
                },
            })
            return _err(f"Erro ao enviar anexo: {e}", status=500)

        msg_id = extract_msg_id(send_result)
        state.recent_outbound[phone] = time.time()
        rel_path = f"statics/senditems/{dest.name}"
        msg_data = {
            "role": "assistant" if resolved_agent_id is not None else "operator",
            "content": msg_text,
            "ts": time.time(),
            "media_type": "document" if attachment_kind == "pdf" else attachment_kind,
            "media_path": rel_path,
            "status": "sent",
            "msg_id": msg_id,
        }
        contact = agent_handler._get_contact(phone)
        contact.add_message(
            "assistant" if resolved_agent_id is not None else "operator",
            msg_text,
            media_type="document" if attachment_kind == "pdf" else attachment_kind,
            media_path=rel_path,
            status="sent",
            msg_id=msg_id,
        )

        await ws_manager.broadcast("contact_ai_toggled", {"phone": phone, "ai_enabled": ai_enabled})
        await ws_manager.broadcast("contact_agent_changed", {"phone": phone, "agent_id": current_agent_id})
        await ws_manager.broadcast("new_message", {"phone": phone, "message": msg_data})
        logger.info("[Send] Attachment sent to %s", phone)
        return _ok({"message": "Anexo enviado."})

    @app.post("/api/contacts/{phone}/presence")
    async def send_presence_to_contact(phone: str, body: dict):
        """Send typing/stop presence indicator to a contact (operator-initiated)."""
        action = body.get("action", "start")
        await asyncio.to_thread(gowa_client.send_chat_presence, phone, action)
        return _ok({"status": "ok"})

    @app.post("/api/contacts/{phone}/read")
    async def mark_contact_read(phone: str):
        """Mark all messages from this contact as read (reset unread_count)."""
        def _mark():
            contact = agent_handler._get_contact(phone)
            return contact.mark_as_read()
        msg_ids = await asyncio.to_thread(_mark)
        if msg_ids:
            asyncio.create_task(_send_read_receipts(phone, msg_ids))
        return _ok({"message": "Marcado como lido."})

    @app.post("/api/contacts/{phone}/toggle-ai")
    async def toggle_contact_ai(phone: str, body: dict):
        """Enable or disable AI auto-reply for a specific contact."""
        enabled = body.get("enabled")
        if enabled is None:
            return _err("Campo 'enabled' Ã© obrigatÃ³rio.")
        def _toggle():
            contact = agent_handler._get_contact(phone)
            contact.set_ai_enabled(bool(enabled))
            return contact.ai_enabled
        result = await asyncio.to_thread(_toggle)
        await ws_manager.broadcast("contact_ai_toggled", {
            "phone": phone,
            "ai_enabled": result,
        })
        return _ok({"ai_enabled": result})

    @app.post("/api/contacts/{phone}/set-agent")
    async def set_contact_agent(phone: str, body: dict):
        """Assign or clear the current sector agent for this contact."""
        agent_id_raw = body.get("agent_id")

        def _set():
            contact = agent_handler._get_contact(phone)
            if agent_id_raw in (None, "", 0, "0"):
                contact.set_current_agent(None)
                contact.set_trigger_unlocked(False)
                contact.set_ai_enabled(False)
                return {"agent_id": None}
            agent_id = int(agent_id_raw)
            agent = agent_repo.get_agent(agent_id)
            if not agent or not agent.get("active", False):
                return None
            contact.set_current_agent(agent_id)
            contact.set_trigger_unlocked(True)
            contact.set_ai_enabled(True)
            return {"agent_id": agent_id, "agent_name": agent.get("name", "")}

        result = await asyncio.to_thread(_set)
        if result is None:
            return _err("Agente invÃ¡lido.", status=400)
        await ws_manager.broadcast("contact_ai_toggled", {
            "phone": phone,
            "ai_enabled": result.get("agent_id") is not None,
        })
        await ws_manager.broadcast("contact_agent_changed", {"phone": phone, **result})
        return _ok(result)

    @app.post("/api/contacts/{phone}/set-scope")
    async def set_contact_scope(phone: str, body: dict):
        """Assign the product scope (clube/reset/reengajamento) for this contact."""
        scope = (body.get("scope") or "").strip().lower()
        if scope not in {"clube", "reset", "reengajamento"}:
            return _err("Campo 'scope' inválido. Aceita: clube, reset, reengajamento", status=400)

        def _set():
            contact = agent_handler._get_contact(phone)
            contact_repo.set_product_scope(contact.id, scope)
            
            # Para reengajamento, adicionar tag de estágio baseada em inatividade
            if scope == "reengajamento":
                # Remover tags de pipeline antigas (clube_*, reset_*)
                other_stage_tags = [t for t in contact.tags if t.startswith("clube_") or t.startswith("reset_")]
                new_tags = [t for t in contact.tags if t not in other_stage_tags]
                # Buscar last_message_ts do banco de dados
                db_contact = contact_repo.get_by_phone(phone)
                last_ts = db_contact.get("last_msg_ts") if db_contact else None
                reeng_stage = contact_repo.categorize_inactivity_stage(last_ts)
                new_tags.append(reeng_stage)
                contact.set_tags(new_tags)
                return {"scope": scope, "tags": contact.tags}
            
            current_stage = next((t for t in contact.tags if t.startswith("clube_") or t.startswith("reset_")), None)
            if current_stage:
                base = current_stage.split("_", 1)[1] if "_" in current_stage else "novo_lead"
            else:
                base = "novo_lead"
            # keep only the stage from the selected scope
            stage_tag = f"{scope}_{base}"
            other_stage_tags = [t for t in contact.tags if t.startswith("clube_") or t.startswith("reset_")]
            new_tags = [t for t in contact.tags if t not in other_stage_tags]
            new_tags.append(stage_tag)
            contact.set_tags(new_tags)
            return {"scope": scope, "stage_tag": stage_tag, "tags": contact.tags}

        result = await asyncio.to_thread(_set)
        await ws_manager.broadcast("contact_scope_changed", {"phone": phone, **result})
        await ws_manager.broadcast("contact_tags_updated", {"phone": phone, "tags": result.get("tags", [])})
        return _ok(result)
    
    @app.post("/api/reengajamento/sync-now")
    async def sync_reengajamento_now():
        """Sincroniza tags de reengajamento manualmente (para testes)."""
        try:
            stats = await asyncio.to_thread(contact_repo.sync_reengajamento_tags)
            await ws_manager.broadcast("reengajamento_synced", {
                "checked": stats["checked"],
                "updated": stats["updated"],
                "stages": stats["stages"],
            })
            return _ok({
                "message": "Sincronização concluída",
                "stats": stats,
            })
        except Exception as e:
            logger.error("[Reengajamento] Manual sync error: %s", e)
            return _err(f"Erro ao sincronizar: {e}")

    @app.get("/api/contacts/{phone}/avatar")
    async def get_contact_avatar(phone: str):
        """Return contact's WhatsApp profile photo (cached on disk)."""
        avatars_dir = statics_senditems_dir.parent / "avatars"
        avatars_dir.mkdir(parents=True, exist_ok=True)
        avatar_path = avatars_dir / f"{phone}.jpg"

        if avatar_path.exists():
            return FileResponse(str(avatar_path), media_type="image/jpeg")

        # Fetch from GOWA on-demand
        try:
            data = await asyncio.to_thread(gowa_client.get_avatar, phone)
        except Exception:
            data = None

        if data and isinstance(data, bytes):
            avatar_path.write_bytes(data)
            return FileResponse(str(avatar_path), media_type="image/jpeg")

        return Response(status_code=204)

    @app.post("/api/contacts/{phone}/trigger-agent")
    async def trigger_contact_agent(phone: str, body: dict):
        """Manually assign an agent and trigger the conversation flow immediately."""
        from pathlib import Path

        agent_id_raw = body.get("agent_id")
        if not agent_id_raw:
            return _err("Campo 'agent_id' é obrigatório.")
        try:
            agent_id = int(agent_id_raw)
        except ValueError:
            return _err("Campo 'agent_id' inválido.", status=400)

        agent = await asyncio.to_thread(agent_repo.get_agent, agent_id)
        if not agent or not agent.get("active", False):
            return _err("Agente inválido ou inativo.", status=400)

        # Set agent on contact
        contact = agent_handler._get_contact(phone)
        contact.set_current_agent(agent_id)
        contact.set_trigger_unlocked(True)
        contact.set_ai_enabled(True)

        # Get the last user message from the conversation to use as trigger
        last_user_msg = ""
        try:
            msgs = await asyncio.to_thread(message_repo.get_context, contact.id, 5)
            for m in reversed(msgs):
                if m.get("role") == "user" and m.get("content", "").strip():
                    last_user_msg = m["content"].strip()
                    break
        except Exception:
            pass

        trigger_text = last_user_msg or f"[Início automático: {agent.get('name', 'Agente')}]"

        # Process through agent handler
        result = await asyncio.to_thread(
            agent_handler.process_message, phone, trigger_text,
            save_user_message=False, save_response=False)

        # Handle tool calls
        if result.tool_calls:
            for tc in result.tool_calls:
                if tc.get("tool") == "send_image_attachment":
                    args = tc.get("args", {})
                    image_label = (args.get("image_label") or "").strip().lower()
                    caption = (args.get("message") or "").strip()
                    if image_label:
                        try:
                            image_data = await asyncio.to_thread(image_repo.get_image_by_label, image_label)
                            if image_data:
                                storage_path = str(image_data.get("storage_path") or "").strip()
                                if storage_path:
                                    send_result = await asyncio.to_thread(gowa_client.send_image, phone, storage_path, caption)
                                    msg_id = extract_msg_id(send_result)
                                    contact = agent_handler._get_contact(phone)
                                    media_path = ""
                                    try:
                                        rel = Path(storage_path).resolve().relative_to(settings.data_dir)
                                        media_path = rel.as_posix()
                                    except Exception:
                                        pass
                                    await asyncio.to_thread(
                                        contact.add_message, "assistant", caption,
                                        media_type="image", media_path=media_path or storage_path,
                                        status="sent", msg_id=msg_id)
                                    await asyncio.to_thread(contact.increment_unread_ai)
                                    await ws_manager.broadcast("new_message", {
                                        "phone": phone,
                                        "message": {
                                            "role": "assistant", "content": caption,
                                            "ts": time.time(), "status": "sent", "msg_id": msg_id,
                                            "media_type": "image", "media_path": media_path or storage_path,
                                        },
                                    })
                        except Exception as e:
                            logger.error("[Trigger] send_image_attachment failed (%s): %s", image_label, e)

        # Send reply if any
        if result.reply:
            try:
                send_result = await asyncio.to_thread(gowa_client.send_message, phone, result.reply)
                msg_id = extract_msg_id(send_result)
                await asyncio.to_thread(
                    agent_handler.save_assistant_message, phone, result.reply,
                    status="sent", msg_id=msg_id)
                await ws_manager.broadcast("new_message", {
                    "phone": phone,
                    "message": {
                        "role": "assistant", "content": result.reply,
                        "ts": time.time(), "status": "sent", "msg_id": msg_id,
                    },
                })
            except Exception as e:
                logger.error("[Trigger] Failed to send reply to %s: %s", phone, e)

        # Broadcast state changes
        await ws_manager.broadcast("contact_ai_toggled", {"phone": phone, "ai_enabled": True})
        await ws_manager.broadcast("contact_agent_changed", {
            "phone": phone, "agent_id": agent_id, "agent_name": agent.get("name", ""),
        })

        return _ok({
            "message": "Agente ativado com sucesso.",
            "agent_name": agent.get("name", ""),
            "has_reply": bool(result.reply),
            "reply_preview": (result.reply or "")[:100],
        })

    @app.put("/api/contacts/{phone}/info")
    async def update_contact_info(phone: str, body: dict):
        """Update contact info fields (name, email, profession, company, observations)."""
        def _update():
            contact = agent_handler._get_contact(phone)
            # Update scalar fields via update_info
            contact.update_info(
                name=body.get("name", ""),
                email=body.get("email", ""),
                profession=body.get("profession", ""),
                company=body.get("company", ""),
            )
            # Observations: replace entire list (update_info only appends)
            if "observations" in body:
                new_obs = [
                    o for o in body["observations"] if isinstance(o, str) and o.strip()
                ]
                contact.info["observations"] = new_obs
                contact_repo.set_observations(contact.id, new_obs)
            return contact.info
        info = await asyncio.to_thread(_update)
        return _ok(info)


