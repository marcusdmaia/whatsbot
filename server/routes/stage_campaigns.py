"""Stage campaign API endpoints."""

import asyncio
import mimetypes
import re
import time
from pathlib import Path

from fastapi import File, Form, UploadFile

from db.repositories import agent_repo, stage_campaign_repo
from server.helpers import _err, _ok
from server.stage_campaigns import execute_stage_campaign, parse_schedule_timestamp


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

    campaigns_dir = settings.data_dir / "statics" / "campaigns"
    campaigns_dir.mkdir(parents=True, exist_ok=True)

    @app.get("/api/stage-campaigns")
    async def list_stage_campaigns(limit: int = 100):
        items = await asyncio.to_thread(stage_campaign_repo.list_campaigns, limit)
        agents = await asyncio.to_thread(agent_repo.list_agents, False)
        agent_map = {a["id"]: a for a in agents}
        payload = []
        for item in items:
            stage_tag = item.get("stage_tag", "")
            target_count = len(await asyncio.to_thread(stage_campaign_repo.list_contacts_by_stage, stage_tag)) if stage_tag else 0
            attachment_path = (item.get("attachment_path") or "").strip()
            attachment_public_path = ""
            if attachment_path:
                try:
                    rel = Path(attachment_path).resolve().relative_to(settings.data_dir)
                    attachment_public_path = "/" + rel.as_posix()
                except Exception:
                    attachment_public_path = attachment_path
            item = {
                **item,
                "target_count": target_count,
                "agent_name": (agent_map.get(item.get("agent_id")) or {}).get("name", ""),
                "attachment_public_path": attachment_public_path,
            }
            payload.append(item)
        return _ok(payload)

    @app.post("/api/stage-campaigns")
    async def create_stage_campaign(
        name: str = Form(...),
        stage_tag: str = Form(...),
        agent_id: str = Form(""),
        message: str = Form(""),
        scheduled_at: str = Form(""),
        status: str = Form("scheduled"),
        batch_size: str = Form("2"),
        pause_seconds: str = Form("40"),
        max_batches: str = Form("1"),
        file: UploadFile | None = File(default=None),
    ):
        clean_name = (name or "").strip()
        clean_stage = (stage_tag or "").strip()
        if not clean_name:
            return _err("Campo 'name' Ã© obrigatÃ³rio.")
        if not clean_stage:
            return _err("Campo 'stage_tag' Ã© obrigatÃ³rio.")
        if not (message or "").strip() and not file:
            return _err("Informe uma mensagem ou um anexo.")

        agent_value = None
        if str(agent_id).strip():
            try:
                agent_value = int(agent_id)
            except ValueError:
                return _err("Campo 'agent_id' invÃ¡lido.")
            agent = await asyncio.to_thread(agent_repo.get_agent, agent_value)
            if not agent:
                return _err("Agente invÃ¡lido.", status=400)

        attachment_kind = "none"
        attachment_path = None
        attachment_filename = None
        attachment_mime_type = None

        if file:
            content = await file.read()
            if not content:
                return _err("Arquivo vazio.")
            attachment_filename = _safe_filename(file.filename or "campaign-file")
            attachment_mime_type = file.content_type or mimetypes.guess_type(attachment_filename)[0] or "application/octet-stream"
            attachment_kind = _infer_attachment_kind(attachment_filename, attachment_mime_type)
            if attachment_kind == "none":
                return _err("O anexo precisa ser imagem, Ã¡udio ou PDF.")
            target = campaigns_dir / f"{int(time.time() * 1000)}-{attachment_filename}"
            target.write_bytes(content)
            attachment_path = str(target.resolve())

        scheduled_ts = parse_schedule_timestamp(scheduled_at)
        if scheduled_ts is None:
            scheduled_ts = time.time()

        try:
            batch_size_value = int(batch_size or 1)
            pause_seconds_value = int(pause_seconds or 0)
            max_batches_value = int(max_batches or 1)
        except ValueError:
            return _err("Campos de intervalo precisam ser numéricos.")

        created = await asyncio.to_thread(
            stage_campaign_repo.create_campaign,
            name=clean_name,
            stage_tag=clean_stage,
            agent_id=agent_value,
            message=(message or "").strip(),
            attachment_kind=attachment_kind,
            attachment_path=attachment_path,
            attachment_filename=attachment_filename,
            attachment_mime_type=attachment_mime_type,
            scheduled_at=scheduled_ts,
            status=status,
            batch_size=batch_size_value,
            pause_seconds=pause_seconds_value,
            max_batches=max_batches_value,
        )
        return _ok(created)

    @app.post("/api/stage-campaigns/{campaign_id}/run")
    async def run_stage_campaign(campaign_id: int):
        result = await execute_stage_campaign(deps, campaign_id, force=True)
        if not result.get("ok"):
            return _err(result.get("error", "Falha ao executar campanha."))
        return _ok(result)

    @app.post("/api/stage-campaigns/{campaign_id}/cancel")
    async def cancel_stage_campaign(campaign_id: int):
        current = await asyncio.to_thread(stage_campaign_repo.get_campaign, campaign_id)
        if not current:
            return _err("Campanha nÃ£o encontrada.", status=404)
        updated = await asyncio.to_thread(stage_campaign_repo.update_campaign, campaign_id, status="cancelled", completed_at=time.time())
        return _ok(updated)

    @app.delete("/api/stage-campaigns/{campaign_id}")
    async def delete_stage_campaign(campaign_id: int):
        ok = await asyncio.to_thread(stage_campaign_repo.delete_campaign, campaign_id)
        if not ok:
            return _err("Campanha nÃ£o encontrada.", status=404)
        return _ok({"deleted": True})
