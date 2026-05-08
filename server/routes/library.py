"""Image library endpoints (upload/list/get/send-by-label)."""

import asyncio
import re
import time
from pathlib import Path

from fastapi import File, Form, UploadFile

from db.repositories import image_repo
from gowa.client import GOWASendError, extract_msg_id
from server.helpers import _err, _ok


def _normalize_label(label: str) -> str:
    normalized = (label or "").strip().lower()
    normalized = re.sub(r"\s+", "-", normalized)
    return normalized


def _safe_filename(filename: str) -> str:
    name = Path(filename or "image").name
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", name)


def register_routes(app, deps):
    gowa_client = deps.gowa_client
    agent_handler = deps.agent_handler
    ws_manager = deps.ws_manager
    settings = deps.settings

    library_dir = settings.data_dir / "statics" / "library"
    library_dir.mkdir(parents=True, exist_ok=True)

    @app.post("/api/upload-library-image")
    async def upload_library_image(
        label: str = Form(...),
        description: str = Form(""),
        storage_url: str = Form(""),
        file: UploadFile | None = File(default=None),
    ):
        normalized_label = _normalize_label(label)
        if not normalized_label:
            return _err("Campo 'label' é obrigatório.")

        storage_url = (storage_url or "").strip()
        if not file and not storage_url:
            return _err("Envie um arquivo de imagem ou uma URL externa.")

        filename = ""
        mime_type = ""
        storage_path = ""

        if file:
            filename = _safe_filename(file.filename or f"{normalized_label}.bin")
            if not filename:
                filename = f"{normalized_label}.bin"
            target = library_dir / f"{int(time.time() * 1000)}-{filename}"
            content = await file.read()
            if not content:
                return _err("Arquivo vazio.")
            target.write_bytes(content)
            mime_type = file.content_type or "application/octet-stream"
            storage_path = str(target.resolve())
        else:
            filename = Path(storage_url).name or f"{normalized_label}.url"
            mime_type = "image/url"

        await asyncio.to_thread(
            image_repo.add_image,
            normalized_label,
            filename,
            mime_type,
            storage_path,
            description.strip() or None,
            storage_url or None,
        )
        return _ok({"label": normalized_label, "message": "Imagem salva com sucesso."})

    @app.get("/api/library-images")
    async def list_library_images():
        images = await asyncio.to_thread(image_repo.list_images)
        payload = []
        for img in images:
            storage_path = img.get("storage_path") or ""
            public_path = ""
            if storage_path:
                sp = Path(storage_path)
                try:
                    rel = sp.relative_to(settings.data_dir)
                    public_path = "/" + rel.as_posix()
                except ValueError:
                    public_path = storage_path
            payload.append({
                "label": img.get("label", ""),
                "filename": img.get("filename", ""),
                "mime_type": img.get("mime_type", ""),
                "description": img.get("description", "") or "",
                "storage_path": storage_path,
                "storage_url": img.get("storage_url", "") or "",
                "public_path": public_path,
            })
        return _ok(payload)

    @app.get("/api/library-images/{label}")
    async def get_library_image(label: str):
        normalized_label = _normalize_label(label)
        image = await asyncio.to_thread(image_repo.get_image_by_label, normalized_label)
        if not image:
            return _err("Imagem não encontrada.", status=404)
        return _ok(image)

    @app.post("/api/library-images/send")
    async def send_library_image(body: dict):
        phone = (body.get("phone") or "").strip()
        label = _normalize_label(body.get("image_label") or body.get("label") or "")
        caption = (body.get("message") or "").strip()

        if not phone:
            return _err("Campo 'phone' é obrigatório.")
        if not label:
            return _err("Campo 'image_label' é obrigatório.")

        image = await asyncio.to_thread(image_repo.get_image_by_label, label)
        if not image:
            return _err(f"Label '{label}' não encontrado.", status=404)

        storage_url = (image.get("storage_url") or "").strip()
        storage_path = (image.get("storage_path") or "").strip()

        try:
            if storage_path:
                send_result = await asyncio.to_thread(gowa_client.send_image, phone, storage_path, caption)
                msg_id = extract_msg_id(send_result)
                rel_path = ""
                try:
                    rel_path = str(Path(storage_path).resolve().relative_to(settings.data_dir)).replace("\\", "/")
                except Exception:
                    pass
                media_path = rel_path or storage_path
                contact = agent_handler._get_contact(phone)
                contact.add_message(
                    "assistant",
                    caption,
                    media_type="image",
                    media_path=media_path,
                    status="sent",
                    msg_id=msg_id,
                )
                await ws_manager.broadcast("new_message", {
                    "phone": phone,
                    "message": {
                        "role": "assistant",
                        "content": caption,
                        "ts": time.time(),
                        "media_type": "image",
                        "media_path": media_path,
                        "status": "sent",
                        "msg_id": msg_id,
                    },
                })
            elif storage_url:
                text = f"{caption}\n{storage_url}" if caption else storage_url
                result = await asyncio.to_thread(gowa_client.send_message, phone, text)
                msg_id = extract_msg_id(result)
                await asyncio.to_thread(
                    agent_handler.save_assistant_message, phone, text,
                    msg_id=msg_id, status="sent",
                )
            else:
                return _err("Imagem sem path/url configurado.", status=400)
        except GOWASendError as e:
            return _err(f"Falha ao enviar imagem: {e}", status=500)
        except Exception as e:
            return _err(f"Erro ao enviar imagem: {e}", status=500)

        return _ok({"message": "Imagem enviada.", "label": label})

    @app.delete("/api/library-images/{label}")
    async def delete_library_image(label: str):
        normalized_label = _normalize_label(label)
        image = await asyncio.to_thread(image_repo.get_image_by_label, normalized_label)
        if not image:
            return _err("Imagem não encontrada.", status=404)
        storage_path = str(image.get("storage_path") or "").strip()
        if storage_path:
            try:
                Path(storage_path).unlink(missing_ok=True)
            except Exception:
                pass
        ok = await asyncio.to_thread(image_repo.delete_image, normalized_label)
        if not ok:
            return _err("Erro ao excluir imagem.", status=500)
        return _ok({"deleted": normalized_label})

    @app.put("/api/library-images/{label}")
    async def update_library_image(label: str, body: dict):
        normalized_label = _normalize_label(label)
        image = await asyncio.to_thread(image_repo.get_image_by_label, normalized_label)
        if not image:
            return _err("Imagem não encontrada.", status=404)
        new_label_raw = (body.get("new_label") or "").strip()
        description = (body.get("description") or "").strip()
        new_label_clean = _normalize_label(new_label_raw) if new_label_raw else normalized_label
        if new_label_clean != normalized_label:
            existing = await asyncio.to_thread(image_repo.get_image_by_label, new_label_clean)
            if existing:
                return _err(f"Label '{new_label_clean}' já existe.", status=400)
        await asyncio.to_thread(
            image_repo.add_image,
            new_label_clean,
            image.get("filename", ""),
            image.get("mime_type", ""),
            image.get("storage_path", ""),
            description or image.get("description", ""),
            image.get("storage_url", ""),
        )
        if new_label_clean != normalized_label:
            await asyncio.to_thread(image_repo.delete_image, normalized_label)
        return _ok({"label": new_label_clean, "message": "Imagem atualizada."})
