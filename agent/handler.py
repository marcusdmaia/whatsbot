import base64
import dataclasses
import json
import logging
import mimetypes
import re
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

from openai import OpenAI

from agent.memory import ContactMemory, TagRegistry, _build_image_content
from agent.tools import ALL_TOOLS
from db.repositories import agent_repo, agent_trigger_repo, contact_repo, image_repo, message_repo
from agent.execution import track_step

logger = logging.getLogger(__name__)

PIPELINE_BASE_TAGS = {
    "novo_lead",
    "aguardando_resposta",
    "interessado",
    "negociacao",
    "cliente",
    "sem_interesse",
}
REENGAJAMENTO_TAGS = {
    "este_mes",
    "dois_meses",
    "tres_meses",
    "seis_meses",
}
PIPELINE_SCOPES = ("clube", "reset", "reengajamento")


@dataclasses.dataclass
class ProcessResult:
    """Result of process_message with optional tool call metadata."""
    reply: str
    tool_calls: list[dict] = dataclasses.field(default_factory=list)
    contact_info: dict | None = None
    routing_meta: dict | None = None


class AgentHandler:
    """Processes incoming WhatsApp messages using OpenRouter LLM."""

    def __init__(
        self,
        api_key: str,
        system_prompt: str,
        max_context_messages: int = 10,
        inactivity_timeout_min: int = 30,
        model: str = "openai/gpt-4o-mini",
        audio_model: str = "google/gemini-2.0-flash-001",
        image_model: str = "google/gemini-2.0-flash-001",
        pricing_fn=None,
        default_ai_enabled: bool = True,
    ):
        self.api_key = api_key
        self.system_prompt = system_prompt
        self.max_context_messages = max_context_messages
        self.inactivity_timeout = inactivity_timeout_min * 60
        self.model = model
        self.audio_model = audio_model
        self.image_model = image_model
        self.default_ai_enabled = default_ai_enabled
        self._contacts: dict[str, ContactMemory] = {}
        self._client: OpenAI | None = None
        self.pricing_fn = pricing_fn
        self.split_messages: bool = True
        self.tag_registry = TagRegistry()
        self.default_agent_name: str = "geral"
        try:
            agent_repo.ensure_default_agent(
                name=self.default_agent_name,
                system_prompt=self.system_prompt,
                model=self.model,
                audio_model=self.audio_model,
                image_model=self.image_model,
                invoke_mode="always",
            )
        except Exception:
            logger.exception("Failed to ensure default agent")

    def _record_usage(self, phone: str, call_type: str, model: str, response) -> None:
        """Extract usage from an OpenAI-compatible response and record it."""
        try:
            usage = getattr(response, "usage", None)
            if not usage:
                return
            prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
            completion_tokens = getattr(usage, "completion_tokens", 0) or 0
            total_tokens = getattr(usage, "total_tokens", 0) or 0
            cost_usd = 0.0
            if self.pricing_fn:
                prompt_price, completion_price = self.pricing_fn(model)
                cost_usd = (prompt_tokens * prompt_price) + (completion_tokens * completion_price)
            contact = self._get_contact(phone)
            contact.add_usage(call_type, model, prompt_tokens, completion_tokens, total_tokens, cost_usd)
            logger.debug("Usage recorded for %s: %s %s tokens=%d cost=%.6f",
                         phone, call_type, model, total_tokens, cost_usd)
        except Exception as e:
            logger.warning("Failed to record usage: %s", e)

    def _get_client(self) -> OpenAI:
        if self._client is None or self._client.api_key != self.api_key:
            self._client = OpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=self.api_key,
            )
        return self._client

    def update_config(
        self,
        api_key: str | None = None,
        system_prompt: str | None = None,
        max_context_messages: int | None = None,
        inactivity_timeout_min: int | None = None,
        model: str | None = None,
        audio_model: str | None = None,
        image_model: str | None = None,
        split_messages: bool | None = None,
        default_ai_enabled: bool | None = None,
    ):
        if api_key is not None:
            self.api_key = api_key
            self._client = None
        if system_prompt is not None:
            self.system_prompt = system_prompt
        if max_context_messages is not None:
            self.max_context_messages = max_context_messages
        if inactivity_timeout_min is not None:
            self.inactivity_timeout = inactivity_timeout_min * 60
        if model is not None:
            self.model = model
        if audio_model is not None:
            self.audio_model = audio_model
        if image_model is not None:
            self.image_model = image_model
        if split_messages is not None:
            self.split_messages = split_messages
        if default_ai_enabled is not None:
            self.default_ai_enabled = default_ai_enabled
        try:
            default_agent = agent_repo.get_agent_by_name(self.default_agent_name)
            if default_agent:
                agent_repo.update_agent(
                    int(default_agent["id"]),
                    system_prompt=self.system_prompt,
                    model=self.model,
                    audio_model=self.audio_model,
                    image_model=self.image_model,
                    invoke_mode=default_agent.get("invoke_mode", "always"),
                )
            else:
                agent_repo.ensure_default_agent(
                    name=self.default_agent_name,
                    system_prompt=self.system_prompt,
                    model=self.model,
                    audio_model=self.audio_model,
                    image_model=self.image_model,
                    invoke_mode="always",
                )
        except Exception:
            logger.exception("Failed to sync default agent with handler config")

    def transcribe_audio(self, audio_path: str, phone: str = "") -> str:
        """Transcribe an audio file using the configured audio model."""
        if not self.api_key:
            return ""
        try:
            p = Path(audio_path)
            if not p.is_absolute():
                p = Path(__file__).resolve().parent.parent / p
            if not p.exists():
                logger.warning("Audio file not found for transcription: %s", audio_path)
                return ""
            data = p.read_bytes()
            b64 = base64.b64encode(data).decode()
            # Determine format from extension
            ext = p.suffix.lower().lstrip(".")
            if ext in ("oga", "ogg", "opus"):
                fmt = "ogg"
            elif ext == "mp3":
                fmt = "mp3"
            elif ext == "wav":
                fmt = "wav"
            else:
                fmt = "ogg"

            client = self._get_client()
            response = client.chat.completions.create(
                model=self.audio_model,
                timeout=60,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {"data": b64, "format": fmt},
                        },
                        {
                            "type": "text",
                            "text": "Transcreva este áudio fielmente em português. Retorne apenas a transcrição, sem comentários adicionais.",
                        },
                    ],
                }],
                max_tokens=2048,
            )
            self._record_usage(phone, "audio", self.audio_model, response)
            result = response.choices[0].message.content.strip()
            track_step("media_processed", {
                "type": "audio",
                "model": self.audio_model,
                "transcription_length": len(result),
            })
            logger.info("Audio transcribed (%d chars): %s", len(result), result[:80])
            return result
        except Exception as e:
            logger.error("Audio transcription failed: %s", e)
            track_step("error", {"error": str(e), "phase": "audio_transcription"}, status="error")
            return ""

    def describe_image(self, image_path: str, phone: str = "") -> str:
        """Describe an image using the configured image model."""
        if not self.api_key:
            return ""
        try:
            p = Path(image_path)
            if not p.is_absolute():
                p = Path(__file__).resolve().parent.parent / p
            if not p.exists():
                logger.warning("Image file not found for description: %s", image_path)
                return ""
            data = p.read_bytes()
            mime = mimetypes.guess_type(str(p))[0] or "image/png"
            b64 = base64.b64encode(data).decode()

            client = self._get_client()
            response = client.chat.completions.create(
                model=self.image_model,
                timeout=60,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{b64}"},
                        },
                        {
                            "type": "text",
                            "text": "Descreva detalhadamente o conteúdo desta imagem em português.",
                        },
                    ],
                }],
                max_tokens=1024,
            )
            self._record_usage(phone, "image", self.image_model, response)
            result = response.choices[0].message.content.strip()
            track_step("media_processed", {
                "type": "image",
                "model": self.image_model,
                "description_length": len(result),
            })
            logger.info("Image described (%d chars): %s", len(result), result[:80])
            return result
        except Exception as e:
            logger.error("Image description failed: %s", e)
            track_step("error", {"error": str(e), "phase": "image_description"}, status="error")
            return ""

    def _match_trigger(self, text: str, keyword: str, mode: str) -> bool:
        txt = (text or "").strip().lower()
        kw_raw = (keyword or "").strip()
        if not kw_raw:
            return False
        # Suporta multiplas palavras-chave separadas por |
        keywords = [k.strip().lower() for k in kw_raw.split("|") if k.strip()]
        mode = (mode or "starts_with").strip().lower()
        for kw in keywords:
            if mode == "contains":
                if kw in txt:
                    return True
            elif mode == "exact":
                if txt == kw:
                    return True
            else:  # starts_with
                if txt.startswith(kw):
                    return True
        return False

    def _all_pipeline_tags(self) -> set[str]:
        tags = set()
        for scope in ("clube", "reset"):
            for base in PIPELINE_BASE_TAGS:
                tags.add(f"{scope}_{base}")
        for base in REENGAJAMENTO_TAGS:
            tags.add(f"reengajamento_{base}")
        return tags

    def _current_product_scope(self, contact: ContactMemory) -> str:
        try:
            row = contact_repo.get_by_phone(contact.phone)
            if row and row.get("product_scope"):
                scope = str(row.get("product_scope", "")).strip().lower()
                if scope in PIPELINE_SCOPES:
                    return scope
        except Exception:
            pass
        for tag in contact.tags:
            for scope in PIPELINE_SCOPES:
                if tag.startswith(f"{scope}_"):
                    return scope
        return "clube"

    def _infer_scope_from_tags(self, tags: list[str], fallback: str = "clube") -> str:
        for tag in tags:
            for scope in PIPELINE_SCOPES:
                if tag.startswith(f"{scope}_"):
                    return scope
        return fallback if fallback in PIPELINE_SCOPES else "clube"

    def _normalize_contact_tag(self, contact: ContactMemory, tag: str, scope_hint: str | None = None) -> str:
        value = re.sub(r"\s+", "_", (tag or "").strip().lower())
        if not value:
            return ""

        for scope in PIPELINE_SCOPES:
            prefix = f"{scope}_"
            if value.startswith(prefix):
                base = value[len(prefix):]
                if base in PIPELINE_BASE_TAGS:
                    return value
                return value

        if value in PIPELINE_BASE_TAGS:
            scope = scope_hint or self._current_product_scope(contact)
            return f"{scope}_{value}"

        return value

    def _apply_contact_tags(
        self,
        contact: ContactMemory,
        *,
        add_tags: list[str] | None = None,
        remove_tags: list[str] | None = None,
        pipeline_tag: str | None = None,
    ) -> dict:
        current_scope = self._current_product_scope(contact)
        current_tags = [self._normalize_contact_tag(contact, tag, current_scope) for tag in contact.tags]
        final_tags: list[str] = []
        for tag in current_tags:
            if tag and tag not in final_tags:
                final_tags.append(tag)

        remove_set = {
            self._normalize_contact_tag(contact, tag, current_scope)
            for tag in (remove_tags or [])
            if str(tag).strip()
        }
        if remove_set:
            final_tags = [tag for tag in final_tags if tag not in remove_set]

        selected_pipeline = ""
        if pipeline_tag:
            selected_pipeline = self._normalize_contact_tag(contact, pipeline_tag, current_scope)
            if selected_pipeline in self._all_pipeline_tags():
                final_tags = [tag for tag in final_tags if tag not in self._all_pipeline_tags()]
                if selected_pipeline not in final_tags:
                    final_tags.append(selected_pipeline)
                current_scope = self._infer_scope_from_tags([selected_pipeline], fallback=current_scope)

        for raw_tag in (add_tags or []):
            normalized = self._normalize_contact_tag(contact, raw_tag, current_scope)
            if not normalized:
                continue
            if normalized in self._all_pipeline_tags():
                final_tags = [tag for tag in final_tags if tag not in self._all_pipeline_tags()]
                current_scope = self._infer_scope_from_tags([normalized], fallback=current_scope)
            if normalized not in final_tags:
                final_tags.append(normalized)

        final_tags = [tag for tag in final_tags if tag]
        pipeline_tags = [tag for tag in final_tags if tag in self._all_pipeline_tags()]

        if len(pipeline_tags) > 1:
            keep = selected_pipeline if selected_pipeline in pipeline_tags else pipeline_tags[-1]
            final_tags = [tag for tag in final_tags if tag not in self._all_pipeline_tags()]
            final_tags.append(keep)
            pipeline_tags = [keep]

        if not pipeline_tags:
            keep_scope = current_scope if current_scope in PIPELINE_SCOPES else "clube"
            fallback_pipeline = f"{keep_scope}_novo_lead"
            final_tags.append(fallback_pipeline)
            pipeline_tags = [fallback_pipeline]

        final_scope = self._infer_scope_from_tags(pipeline_tags, fallback=current_scope)
        final_tags = list(dict.fromkeys(final_tags))
        contact.set_tags(final_tags)
        contact_repo.set_product_scope(contact.id, final_scope)
        return {"tags": list(contact.tags), "scope": final_scope, "pipeline_tag": pipeline_tags[-1] if pipeline_tags else ""}

    def _first_name_from_contact(self, contact: ContactMemory) -> str:
        name = (contact.info.get("name") or "").strip()
        if name.startswith("~"):
            name = name[1:].strip()
        if not name:
            return ""
        parts = re.split(r"\s+", name)
        return parts[0] if parts else name

    def _describe_pipeline_stage(self, contact: ContactMemory) -> tuple[str, str]:
        current_scope = self._current_product_scope(contact)
        labels = {
            "novo_lead": "Novo lead",
            "aguardando_resposta": "Aguardando resposta",
            "interessado": "Interessado",
            "negociacao": "Negociação",
            "cliente": "Cliente",
            "sem_interesse": "Sem interesse",
        }
        for tag in contact.tags:
            if tag in self._all_pipeline_tags():
                base = tag.split("_", 1)[1] if "_" in tag else tag
                return labels.get(base, base.replace("_", " ").title()), tag
        return "Novo lead", f"{current_scope}_novo_lead"

    def _expand_prompt_macros(self, prompt: str, contact: ContactMemory, agent_profile: dict | None = None) -> str:
        _BRT = timezone(timedelta(hours=-3))
        now = datetime.now(_BRT)
        first_name = self._first_name_from_contact(contact)
        full_name = (contact.info.get("name") or "").strip()
        if full_name.startswith("~"):
            full_name = full_name[1:].strip()
        scope = self._current_product_scope(contact)
        product_label = "ShapeHouse Clube" if scope == "clube" else "Protocolo Reset"
        stage_label, stage_slug = self._describe_pipeline_stage(contact)
        current_agent_name = ""
        if agent_profile:
            current_agent_name = (agent_profile.get("name") or "").strip()
        if not current_agent_name and contact.current_agent_id:
            try:
                agent = agent_repo.get_agent(int(contact.current_agent_id))
                if agent:
                    current_agent_name = (agent.get("name") or "").strip()
            except Exception:
                pass
        if not current_agent_name:
            current_agent_name = "geral"

        replacements = {
            "{{primeiro_nome}}": first_name,
            "{{nome_completo}}": full_name,
            "{{telefone}}": contact.phone,
            "{{produto}}": product_label,
            "{{produto_slug}}": scope,
            "{{etapa}}": stage_label,
            "{{etapa_slug}}": stage_slug,
            "{{tags}}": ", ".join(contact.tags),
            "{{agente_atual}}": current_agent_name,
            "{{data_atual}}": now.strftime("%d/%m/%Y"),
            "{{hora_atual}}": now.strftime("%H:%M"),
            "{{dia_semana}}": ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"][now.weekday()],
        }
        result = prompt or ""
        for token, value in replacements.items():
            result = result.replace(token, value or "")
        return result

    def _get_agent_by_contact(self, contact: ContactMemory) -> dict | None:
        if not contact.current_agent_id:
            return None
        agent = agent_repo.get_agent(int(contact.current_agent_id))
        if not agent or not agent.get("active", False):
            try:
                contact.set_current_agent(None)
            except Exception:
                pass
            return None
        return agent

    def _select_agent_by_trigger(self, contact: ContactMemory, text: str, triggers: list[dict] | None = None) -> tuple[dict | None, dict | None]:
        if triggers is None:
            triggers = agent_trigger_repo.list_triggers(active_only=True)
        if not triggers:
            return None, None

        for trg in triggers:
            if not self._match_trigger(text, trg.get("keyword", ""), trg.get("match_mode", "starts_with")):
                continue
            agent = agent_repo.get_agent(int(trg["agent_id"]))
            if not agent or not agent.get("active", False):
                continue
            try:
                contact.set_current_agent(int(agent["id"]))
                contact.set_trigger_unlocked(True)
                logger.info(
                    "Trigger matched for %s -> agent=%s mode=%s keyword=%s",
                    contact.phone,
                    agent.get("name", ""),
                    trg.get("match_mode", "starts_with"),
                    trg.get("keyword", ""),
                )
            except Exception as e:
                logger.warning("Failed to persist trigger routing for %s: %s", contact.phone, e)
            return agent, trg
        return None, None

    def _agent_triggers_match(self, agent_id: int, text: str, triggers: list[dict] | None = None) -> bool:
        if triggers is None:
            triggers = agent_trigger_repo.list_triggers(active_only=True)
        for trg in triggers:
            if int(trg.get("agent_id", 0)) != int(agent_id):
                continue
            if self._match_trigger(text, trg.get("keyword", ""), trg.get("match_mode", "starts_with")):
                return True
        return False

    def _agent_allows_message(self, contact: ContactMemory, agent: dict, text: str, triggers: list[dict] | None = None) -> tuple[bool, str]:
        mode = (agent.get("invoke_mode") or "always").strip().lower()
        if mode == "always":
            return True, "always"
        if mode == "trigger_only":
            ok = self._agent_triggers_match(int(agent["id"]), text, triggers)
            return ok, "trigger_only"
        # new_only: responde só na primeira mensagem após entrar no agente
        assigned_at = contact.current_agent_assigned_at or 0.0
        already_replied = message_repo.count_assistant_since(contact.id, assigned_at) > 0
        return (not already_replied), "new_only"

    def _resolve_agent_context(self, contact: ContactMemory, text: str) -> tuple[bool, dict | None, dict]:
        """Return (allowed, active_agent, metadata) considering trigger and agent routing."""
        active_triggers = agent_trigger_repo.list_triggers(active_only=True)

        # 1) If contact already has an active agent, keep conversation routed there.
        current_agent = self._get_agent_by_contact(contact)
        if current_agent:
            return True, current_agent, {
                "mode": "current_agent",
                "agent": current_agent.get("name", ""),
                "policy": current_agent.get("invoke_mode", "always"),
            }

        # 2) Multi-agent trigger routing (new behavior)
        agent, matched_trigger = self._select_agent_by_trigger(contact, text, active_triggers)
        if agent:
            allowed, policy = self._agent_allows_message(contact, agent, text, active_triggers)
            if allowed:
                return True, agent, {
                    "mode": "agent_trigger",
                    "agent": agent.get("name", ""),
                    "policy": policy,
                    "trigger_keyword": (matched_trigger or {}).get("keyword", ""),
                    "trigger_mode": (matched_trigger or {}).get("match_mode", "starts_with"),
                }
            return False, agent, {
                "mode": "agent_policy_block_after_trigger",
                "agent": agent.get("name", ""),
                "policy": policy,
                "trigger_keyword": (matched_trigger or {}).get("keyword", ""),
                "trigger_mode": (matched_trigger or {}).get("match_mode", "starts_with"),
            }

        if active_triggers:
            return False, None, {
                "mode": "agent_trigger_miss",
                "required": True,
                "available_triggers": [
                    {
                        "keyword": t.get("keyword", ""),
                        "match_mode": t.get("match_mode", "starts_with"),
                        "agent_id": t.get("agent_id"),
                    }
                    for t in active_triggers[:20]
                ],
            }

        def _try_default_agent_fallback():
            default_agent = agent_repo.get_agent_by_name(self.default_agent_name)
            if not default_agent or not default_agent.get("active", False):
                return None
            mode = (default_agent.get("invoke_mode") or "always").strip().lower()
            if mode not in ("always", "new_only"):
                return None
            contact.set_current_agent(int(default_agent["id"]))
            contact.set_trigger_unlocked(True)
            allowed, policy = self._agent_allows_message(contact, default_agent, text, active_triggers)
            if not allowed:
                return None
            return (True, default_agent, {
                "mode": "default_agent_fallback",
                "agent": default_agent.get("name", ""),
                "policy": policy,
            })

        # 3) No active triggers: route by default agent policy only.
        fallback = _try_default_agent_fallback()
        if fallback:
            return fallback
        # If no default agent profile is available, keep permissive behavior.
        return True, None, {"mode": "no_agent_profile"}

    def _get_contact(self, phone: str) -> ContactMemory:
        if phone not in self._contacts:
            self._contacts[phone] = ContactMemory(phone, default_ai_enabled=self.default_ai_enabled)
        return self._contacts[phone]

    def _build_system_prompt(self, contact: ContactMemory, agent_profile: dict | None = None) -> str:
        """Build system prompt with contact info and current date/time injected."""
        prompt = (agent_profile or {}).get("system_prompt") or self.system_prompt
        if agent_profile:
            prompt += (
                f"\n\n--- Agente atual ---\n"
                f"Nome do agente/setor: {agent_profile.get('name', '')}\n"
                "Voce representa este setor durante esta conversa.\n"
                "--- Fim ---"
            )
        if contact.is_group:
            gname = f" chamado '{contact.group_name}'" if contact.group_name else ""
            prompt += (
                f"\n\n--- Contexto de grupo ---\n"
                f"Esta é uma conversa de grupo do WhatsApp{gname}.\n"
                "As mensagens de usuários estão no formato '[Nome]: mensagem'.\n"
                "Quando responder, leve em conta quem fez a pergunta e responda "
                "de forma natural ao grupo.\n"
                "--- Fim do contexto de grupo ---"
            )
        info_summary = contact.get_info_summary()
        if info_summary:
            prompt += (
                f"\n\n--- Informações já conhecidas sobre este contato ({contact.phone}) ---\n"
                f"{info_summary}\n"
                "IMPORTANTE: Use estas informações na conversa. "
                "NÃO pergunte dados que já estão listados acima (ex: nome, email, etc). "
                "NÃO chame save_contact_info para dados que já aparecem nesta seção — "
                "eles já estão salvos. Só use save_contact_info quando o usuário revelar "
                "informação NOVA na mensagem mais recente.\n"
                "--- Fim das informações ---"
            )
        prompt += (
            "\n\nMensagens marcadas com '[Mensagem do operador humano]' no histórico "
            "foram enviadas por um atendente real, não por você. Considere o contexto "
            "mas não imite o estilo do operador."
        )
        try:
            labels = [img.get("label", "") for img in image_repo.list_images()]
            labels = [lbl for lbl in labels if lbl]
            if labels:
                prompt += (
                    "\n\n--- Biblioteca de imagens ---\n"
                    "Voce pode enviar imagens usando a tool send_image_attachment.\n"
                    f"Labels disponiveis: {', '.join(labels[:50])}\n"
                    "Quando precisar enviar imagem, chame a tool com image_label e message.\n"
                    "--- Fim da biblioteca ---"
                )
        except Exception:
            pass
        try:
            active_agents = agent_repo.list_agents(active_only=True)
            current_name = (agent_profile or {}).get("name", "").strip().lower()
            transfer_targets = [
                a.get("name", "")
                for a in active_agents
                if a.get("name", "").strip() and a.get("name", "").strip().lower() != current_name
            ]
            if transfer_targets:
                prompt += (
                    "\n\n--- Transferencia entre agentes ---\n"
                    f"Se for necessario chamar outro agente ou transferir de setor, use a tool transfer_to_agent. "
                    f"Agentes disponiveis: {', '.join(transfer_targets[:50])}\n"
                    "Ao usar essa tool, a conversa muda automaticamente para o novo agente e ele passa a ser o responsavel.\n"
                    "--- Fim ---"
                )
        except Exception:
            pass
        try:
            prompt += (
                "\n\n--- Tags e pipeline ---\n"
                "Quando precisar mudar a etapa do lead ou ajustar etiquetas, use a tool set_contact_tags.\n"
                "Use pipeline_tag para mover o contato no Kanban e add_tags/remove_tags para etiquetas extras.\n"
                "Mantenha apenas uma tag de pipeline por vez. As etapas usam o produto atual do contato.\n"
                "Exemplos de pipeline: clube_novo_lead, clube_interessado, reset_negociacao.\n"
                "--- Fim ---"
            )
        except Exception:
            pass
        _BRT = timezone(timedelta(hours=-3))
        now = datetime.now(_BRT)
        dias = ["segunda-feira", "terça-feira", "quarta-feira",
                "quinta-feira", "sexta-feira", "sábado", "domingo"]
        prompt += (
            f"\n\n--- Data e hora atual ---\n"
            f"Data: {now.strftime('%d/%m/%Y')} ({dias[now.weekday()]})\n"
            f"Hora: {now.strftime('%H:%M')}\n"
            "--- Fim ---"
        )
        if self.split_messages:
            prompt += (
                "\n\n--- Formato de resposta ---\n"
                "IMPORTANTE: Você DEVE responder SEMPRE em formato JSON array de strings.\n"
                "Cada string é uma mensagem separada que será enviada no WhatsApp.\n"
                "Regras:\n"
                "- Seja DIRETO e CONCISO. Não enrole. Responda apenas o necessário.\n"
                "- Respostas curtas e simples: USE APENAS 1 MENSAGEM (array com 1 elemento)\n"
                "- Só divida em múltiplas mensagens quando a resposta total for LONGA (mais de 4-5 linhas)\n"
                "- Quando dividir: máximo 2 a 3 partes, cada uma com 1-3 linhas\n"
                "- NÃO separe saudação do conteúdo se a resposta for curta\n"
                "- NÃO use markdown nem formatação especial\n"
                "Exemplos:\n"
                'Resposta curta: [\"Ok, só um minuto!\"]\n'
                'Resposta longa: [\"Então, sobre o plano mensal...\", '
                '\"O valor é R$99 e inclui X, Y e Z\", \"Quer que eu te mande o link?\"]\n'
                "Retorne APENAS o JSON array, sem texto antes ou depois.\n"
                "--- Fim do formato ---"
            )
        return self._expand_prompt_macros(prompt, contact, agent_profile)

    def process_message(self, sender: str, text: str, *,
                        save_user_message: bool = True,
                        save_response: bool = True,
                        image_path: str | None = None,
                        audio_path: str | None = None) -> ProcessResult:
        """Process an incoming message and return the AI response."""
        if not self.api_key:
            return ProcessResult(reply="[WhatsBot] API key não configurada.")

        contact = self._get_contact(sender)
        allow_reply, active_agent, trigger_meta = self._resolve_agent_context(contact, text)

        # Check trigger filter before processing
        if not allow_reply:
            logger.debug("Message from %s ignored by routing policy (%s)", sender, trigger_meta.get("mode", "unknown"))
            track_step("message_ignored", {
                "reason": trigger_meta.get("mode", "trigger_not_found"),
                "trigger_keyword": trigger_meta.get("trigger_keyword", ""),
                "trigger_mode": trigger_meta.get("trigger_mode", ""),
                "trigger_unlocked": contact.trigger_unlocked,
                "trigger_meta": trigger_meta,
            })
            return ProcessResult(reply="", routing_meta=trigger_meta)

        media_type: str | None = None
        media_path: str | None = None
        if image_path:
            media_type = "image"
            media_path = image_path
        elif audio_path:
            media_type = "audio"
            media_path = audio_path

        if save_user_message:
            contact.add_message("user", text or "", media_type=media_type, media_path=media_path)

        context_messages = contact.get_context_messages(self.max_context_messages)
        run_model = (active_agent or {}).get("model") or self.model

        messages = [
            {"role": "system", "content": self._build_system_prompt(contact, active_agent)},
            *context_messages,
        ]

        try:
            client = self._get_client()
            track_step("llm_request", {
                "model": run_model,
                "context_messages": len(messages) - 1,
                "tools": [t["function"]["name"] for t in ALL_TOOLS],
                "agent": (active_agent or {}).get("name", ""),
            })
            response = client.chat.completions.create(
                model=run_model,
                messages=messages,
                tools=ALL_TOOLS,
                tool_choice="auto",
                max_tokens=1024,
            )

            self._record_usage(sender, "text", run_model, response)
            usage = response.usage
            track_step("llm_response", {
                "model": run_model,
                "prompt_tokens": usage.prompt_tokens if usage else 0,
                "completion_tokens": usage.completion_tokens if usage else 0,
                "has_tool_calls": bool(response.choices[0].message.tool_calls),
            })
            msg = response.choices[0].message

            # Handle tool calls generically
            executed_tools: list[dict] = []
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    tool_name = tc.function.name
                    try:
                        args = json.loads(tc.function.arguments)
                    except json.JSONDecodeError as e:
                        logger.warning("Failed to parse tool args for %s: %s", sender, e)
                        args = {}

                    # Dispatch tool execution
                    if tool_name == "save_contact_info":
                        try:
                            contact.update_info(**args)
                        except Exception as e:
                            logger.warning("Failed to execute %s for %s: %s", tool_name, sender, e)
                    elif tool_name == "send_image_attachment":
                        try:
                            label = str(args.get("image_label", "")).strip()
                            message = str(args.get("message", "")).strip()
                            if not label:
                                logger.warning("send_image_attachment called without image_label for %s", sender)
                                continue

                            # Buscar imagem na biblioteca
                            image_data = image_repo.get_image_by_label(label)
                            if not image_data:
                                logger.warning("send_image_attachment: image '%s' not found for %s", label, sender)
                                continue

                            # Preparar dados para envio (será processado na rota)
                            args["_image_data"] = image_data
                            args["_sender"] = sender
                            logger.info("send_image_attachment prepared for %s: label='%s'", sender, label)

                        except Exception as e:
                            logger.warning("Failed to execute %s for %s: %s", tool_name, sender, e)
                    elif tool_name == "set_contact_tags":
                        try:
                            result = self._apply_contact_tags(
                                contact,
                                add_tags=args.get("add_tags", []),
                                remove_tags=args.get("remove_tags", []),
                                pipeline_tag=str(args.get("pipeline_tag", "")).strip() or None,
                            )
                            args["_tag_result"] = result
                            logger.info(
                                "Tags updated for %s: scope=%s tags=%s",
                                sender,
                                result.get("scope", ""),
                                result.get("tags", []),
                            )
                        except Exception as e:
                            logger.warning("Failed to execute %s for %s: %s", tool_name, sender, e)
                    elif tool_name == "transfer_to_human":
                        try:
                            contact.set_ai_enabled(False)
                            self.tag_registry.create("transferido_atendente", "#ef4444")
                            contact.add_tag("transferido_atendente")
                            contact.save()
                            logger.info("Transfer to human for %s: %s", sender, args.get("reason", ""))
                        except Exception as e:
                            logger.warning("Failed to execute %s for %s: %s", tool_name, sender, e)
                    elif tool_name == "transfer_to_agent":
                        target_name = str(args.get("agent_name", "")).strip()
                        reason = str(args.get("reason", "")).strip()
                        transfer_result = {"ok": False, "error": "agent_name vazio"}
                        if target_name:
                            target_agent = agent_repo.get_agent_by_name(target_name)
                            if target_agent and target_agent.get("active", False):
                                contact.set_current_agent(int(target_agent["id"]))
                                contact.set_trigger_unlocked(True)
                                contact.set_ai_enabled(True)
                                transfer_result = {
                                    "ok": True,
                                    "agent_id": int(target_agent["id"]),
                                    "agent_name": target_agent.get("name", ""),
                                    "reason": reason,
                                }
                                logger.info("Transferred %s to agent %s", sender, target_agent.get("name", ""))
                            else:
                                transfer_result = {"ok": False, "error": f"agente '{target_name}' nao encontrado/ativo"}
                        args["_transfer_result"] = transfer_result

                    tool_payload = {"tool": tool_name, "args": args}
                    if "_transfer_result" in args:
                        tool_payload["result"] = args.pop("_transfer_result")
                    if "_tag_result" in args:
                        tool_payload["result"] = args.pop("_tag_result")
                    executed_tools.append(tool_payload)
                    track_step("tool_executed", {"tool": tool_name, "args": args})
                    logger.info("Tool call for %s: %s(%s)", sender, tool_name, args)

                # If model only called tools without text, do a follow-up call
                if not msg.content:
                    messages.append(msg.model_dump())
                    tool_results = {
                        "send_image_attachment": "Imagem enviada com sucesso. Responda com uma frase curta e natural.",
                        "set_contact_tags": "Tags atualizadas com sucesso. Continue o atendimento normalmente.",
                        "transfer_to_agent": "Transferencia de setor concluida. Continue o atendimento normalmente.",
                        "transfer_to_human": "Transferência realizada. Responda ao cliente de forma curta e natural, apenas confirmando que já vai ser atendido pela pessoa solicitada. NÃO mencione 'humano', 'atendente' nem 'transferência'.",
                    }
                    for tc in msg.tool_calls:
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": tool_results.get(tc.function.name, "Informações salvas com sucesso."),
                        })
                    track_step("llm_request", {"model": run_model, "type": "followup"})
                    follow_up = client.chat.completions.create(
                        model=run_model,
                        messages=messages,
                        max_tokens=1024,
                    )
                    self._record_usage(sender, "text", run_model, follow_up)
                    fu_usage = follow_up.usage
                    track_step("llm_response", {
                        "model": run_model,
                        "type": "followup",
                        "prompt_tokens": fu_usage.prompt_tokens if fu_usage else 0,
                        "completion_tokens": fu_usage.completion_tokens if fu_usage else 0,
                    })
                    reply = follow_up.choices[0].message.content.strip()
                else:
                    reply = msg.content.strip()
            else:
                reply = msg.content.strip()

            if save_response:
                contact.add_message("assistant", reply)
            logger.info("Processed message from %s", sender)

            # Snapshot contact info if any tool modified it
            updated_info = None
            if any(tc.get("tool") == "save_contact_info" for tc in executed_tools):
                updated_info = dict(contact.info)
                # Deep copy observations list
                updated_info["observations"] = list(updated_info.get("observations", []))

            return ProcessResult(reply=reply, tool_calls=executed_tools, contact_info=updated_info, routing_meta=trigger_meta)

        except Exception as e:
            logger.error("LLM error for %s: %s", sender, e)
            track_step("error", {"error": str(e), "phase": "llm_call"}, status="error")
            error_msg = str(e)
            if "401" in error_msg or "unauthorized" in error_msg.lower():
                return ProcessResult(reply="[WhatsBot] API key inválida. Verifique sua chave OpenRouter.", routing_meta=trigger_meta)
            if "429" in error_msg or "rate" in error_msg.lower():
                return ProcessResult(reply="[WhatsBot] Limite de requisições atingido. Tente novamente em instantes.", routing_meta=trigger_meta)
            return ProcessResult(reply="[WhatsBot] Erro ao processar mensagem. Tente novamente.", routing_meta=trigger_meta)

    def test_api_key(self, api_key: str) -> tuple[bool, str]:
        """Test if an API key is valid."""
        try:
            client = OpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=api_key,
            )
            client.chat.completions.create(
                model="openai/gpt-4o-mini",
                messages=[{"role": "user", "content": "test"}],
                max_tokens=5,
            )
            return True, "API key válida!"
        except Exception as e:
            return False, f"Erro: {e}"

    def save_assistant_message(self, phone: str, text: str, *,
                               msg_id: str | None = None,
                               status: str = "sent") -> dict:
        """Save an assistant (bot) message to contact memory after successful send."""
        contact = self._get_contact(phone)
        contact.add_message("assistant", text, msg_id=msg_id, status=status)
        return message_repo.get_last(contact.id) or {"role": "assistant", "content": text, "ts": time.time()}

    def save_operator_message(self, phone: str, text: str, *,
                              status: str | None = None,
                              msg_id: str | None = None) -> dict:
        """Save a manually sent message (from the operator) without LLM processing."""
        contact = self._get_contact(phone)
        contact.add_message("assistant", text, status=status, msg_id=msg_id)
        return message_repo.get_last(contact.id) or {"role": "assistant", "content": text, "ts": time.time()}

    def mark_message_sent(self, phone: str, content: str,
                          msg_id: str | None = None) -> dict | None:
        """Find the most recent failed message with matching content and mark as sent."""
        contact = self._get_contact(phone)
        message_repo.update_status(contact.id, content, "sent", msg_id=msg_id)
        return {"content": content}

    def update_last_user_message_content(self, phone: str, new_content: str) -> None:
        """Update the content of the last user message (e.g., with transcription)."""
        contact = self._get_contact(phone)
        msg = message_repo.get_last_user_message(contact.id)
        if msg and msg.get("_id"):
            message_repo.update_content(msg["_id"], new_content)

    def clear_conversation(self, sender: str):
        contact = self._get_contact(sender)
        message_repo.delete_all(contact.id)

    def clear_all_conversations(self):
        for contact in self._contacts.values():
            message_repo.delete_all(contact.id)
        self._contacts.clear()
