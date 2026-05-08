"""Agent and trigger routing management endpoints."""

import asyncio

from db.repositories import agent_repo, agent_trigger_repo
from server.helpers import _err, _ok


def register_routes(app, deps):
    agent_handler = deps.agent_handler

    @app.get("/api/agents")
    async def list_agents():
        return _ok(await asyncio.to_thread(agent_repo.list_agents, False))

    @app.post("/api/agents")
    async def create_agent(body: dict):
        name = (body.get("name") or "").strip()
        if not name:
            return _err("Campo 'name' é obrigatório.")
        try:
            created = await asyncio.to_thread(
                agent_repo.create_agent,
                name,
                (body.get("description") or "").strip(),
                body.get("system_prompt") or "",
                body.get("model") or "",
                body.get("audio_model") or "",
                body.get("image_model") or "",
                body.get("invoke_mode", "always"),
                bool(body.get("active", True)),
            )
        except Exception as e:
            return _err(f"Falha ao criar agente: {e}")
        return _ok(created)

    @app.put("/api/agents/{agent_id}")
    async def update_agent(agent_id: int, body: dict):
        current = await asyncio.to_thread(agent_repo.get_agent, agent_id)
        if not current:
            return _err("Agente não encontrado.", status=404)
        try:
            updated = await asyncio.to_thread(
                agent_repo.update_agent,
                agent_id,
                name=body.get("name", current.get("name", "")),
                description=body.get("description", current.get("description", "")),
                system_prompt=body.get("system_prompt", current.get("system_prompt", "")),
                model=body.get("model", current.get("model", "")),
                audio_model=body.get("audio_model", current.get("audio_model", "")),
                image_model=body.get("image_model", current.get("image_model", "")),
                invoke_mode=body.get("invoke_mode", current.get("invoke_mode", "always")),
                active=body.get("active", current.get("active", True)),
            )
        except Exception as e:
            return _err(f"Falha ao atualizar agente: {e}")
        return _ok(updated)

    @app.delete("/api/agents/{agent_id}")
    async def delete_agent(agent_id: int):
        # Keep default agent as immutable to avoid full routing loss.
        agent = await asyncio.to_thread(agent_repo.get_agent, agent_id)
        if not agent:
            return _err("Agente não encontrado.", status=404)
        if (agent.get("name") or "").strip().lower() == (agent_handler.default_agent_name or "").strip().lower():
            return _err("O agente padrão não pode ser removido.", status=400)
        ok = await asyncio.to_thread(agent_repo.delete_agent, agent_id)
        if not ok:
            return _err("Falha ao remover agente.", status=400)
        return _ok({"deleted": True})

    @app.get("/api/agent-triggers")
    async def list_triggers():
        triggers = await asyncio.to_thread(agent_trigger_repo.list_triggers, False)
        agents = await asyncio.to_thread(agent_repo.list_agents, False)
        by_id = {a["id"]: a for a in agents}
        payload = []
        for t in triggers:
            agent = by_id.get(t["agent_id"])
            payload.append({
                **t,
                "agent_name": (agent or {}).get("name", ""),
            })
        return _ok(payload)

    @app.post("/api/agent-triggers")
    async def create_trigger(body: dict):
        keyword = (body.get("keyword") or "").strip()
        if not keyword:
            return _err("Campo 'keyword' é obrigatório.")
        agent_id = body.get("agent_id")
        if not agent_id:
            return _err("Campo 'agent_id' é obrigatório.")
        agent = await asyncio.to_thread(agent_repo.get_agent, int(agent_id))
        if not agent:
            return _err("Agente inválido.", status=400)
        try:
            created = await asyncio.to_thread(
                agent_trigger_repo.create_trigger,
                keyword,
                body.get("match_mode", "starts_with"),
                int(agent_id),
                int(body.get("priority", 100)),
                bool(body.get("active", True)),
            )
        except Exception as e:
            return _err(f"Falha ao criar gatilho: {e}")
        return _ok(created)

    @app.put("/api/agent-triggers/{trigger_id}")
    async def update_trigger(trigger_id: int, body: dict):
        current = await asyncio.to_thread(agent_trigger_repo.get_trigger, trigger_id)
        if not current:
            return _err("Gatilho não encontrado.", status=404)
        agent_id = int(body.get("agent_id", current["agent_id"]))
        agent = await asyncio.to_thread(agent_repo.get_agent, agent_id)
        if not agent:
            return _err("Agente inválido.", status=400)
        try:
            updated = await asyncio.to_thread(
                agent_trigger_repo.update_trigger,
                trigger_id,
                keyword=body.get("keyword", current["keyword"]),
                match_mode=body.get("match_mode", current["match_mode"]),
                agent_id=agent_id,
                priority=int(body.get("priority", current["priority"])),
                active=bool(body.get("active", current["active"])),
            )
        except Exception as e:
            return _err(f"Falha ao atualizar gatilho: {e}")
        return _ok(updated)

    @app.delete("/api/agent-triggers/{trigger_id}")
    async def delete_trigger(trigger_id: int):
        ok = await asyncio.to_thread(agent_trigger_repo.delete_trigger, trigger_id)
        if not ok:
            return _err("Gatilho não encontrado.", status=404)
        return _ok({"deleted": True})
