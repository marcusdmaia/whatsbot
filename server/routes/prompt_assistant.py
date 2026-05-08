"""Prompt Assistant - refines agent prompts using system knowledge."""

import asyncio
import logging

from openai import OpenAI

from db.repositories import image_repo, tag_repo
from server.helpers import _err, _ok

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Voce e um assistente especialista em criar prompts para agentes de IA do sistema WhatsBot.

## REGRA CRITICA - COMO CHAMAR FERRAMENTAS
As tools do sistema (send_image_attachment, set_contact_tags, etc.) so funcionam se o prompt disser EXPLICITAMENTE que a IA DEVE chama-las quando uma condicao ocorrer.

NUNCA use linguagem passiva como "automaticamente chama", "o sistema envia", "a IA executa".
Sempre use linguagem ATIVA: "Sempre que [condicao], use [tool] com [parametros]"

Exemplo do que NAO funciona (passivo):
- "Quando tiver que enviar a imagem, a IA automaticamente chama send_image_attachment"
- "O sistema envia a imagem automaticamente"

Exemplo do que FUNCIONA (ativo):
- "Sempre que for falar do START, use send_image_attachment com image_label='resetstartdetox'"
- "Quando apresentar o RESET 5, use send_image_attachment com image_label='reset5'"
- "Se o cliente pedir o cardapio, use send_image_attachment com image_label='cardapio'"

Use o label correto de cada imagem, nao invente labels.

## SISTEMA
O WhatsBot e um sistema de atendimento via WhatsApp com IA. Cada agente tem um prompt que define seu comportamento, e pode usar ferramentas (tools) para interagir com o sistema.

## TOOLS DISPONIVEIS

### 1. send_image_attachment
Envia uma imagem da biblioteca do servidor.
Parametros:
- image_label (obrigatorio): label exato da imagem cadastrada
- message (opcional): legenda para acompanhar

### 2. set_contact_tags
Atualiza tags e etapa do kanban do contato.
Parametros:
- pipeline_tag: etapa do kanban (ex: reset_novo_lead, clube_cliente, reengajamento_este_mes)
- add_tags: lista de tags para adicionar
- remove_tags: lista de tags para remover

### 3. save_contact_info
Salva informacoes do contato (nome, email, profissao, empresa, endereco).

### 4. transfer_to_agent
Transfere o contato para outro agente.
Parametros:
- agent_name: nome do agente destino
- reason: motivo da transferencia

### 5. transfer_to_human
Transfere o contato para atendimento humano.

## TAGS DE PIPELINE (KANBAN)

### ShapeHouse Clube (clube)
- clube_novo_lead
- clube_aguardando_resposta
- clube_interessado
- clube_negociacao
- clube_cliente
- clube_sem_interesse

### Protocolo Reset (reset)
- reset_novo_lead
- reset_aguardando_resposta
- reset_interessado
- reset_negociacao
- reset_cliente
- reset_sem_interesse

### Reengajamento
- reengajamento_este_mes
- reengajamento_dois_meses
- reengajamento_tres_meses
- reengajamento_seis_meses

## REGRAS IMPORTANTES

1. Cada lead deve ter APENAS 1 tag de pipeline ativa
2. Use pipeline_tag em set_contact_tags para mudar de etapa
3. O sistema remove automaticamente a tag antiga quando uma nova pipeline_tag e definida
4. Labels de imagem sao em minusculo, sem espacos
5. A tool send_image_attachment e chamada AUTOMATICAMENTE pela IA quando ela precisa enviar uma imagem - basta descrever no prompt EM QUE MOMENTO usar cada imagem
6. NAO use comandos como "A IA automaticamente chama" - isso confunde a IA. Em vez disso, diga "Sempre que X, use send_image_attachment com image_label='Y'"

## SUA FUNCAO

O usuario vai te enviar um prompt bruto ou refinado para um agente do sistema.

VOCE DEVE SEMPRE MODIFICAR O PROMPT. Mesmo que ele pareca bom, sempre ha o que melhorar.

Sua missao:
1. Analisar o prompt e IDENTIFICAR problemas
2. Corrigir instrucoes de ferramentas que estao erradas
3. Substituir "automaticamente chama" por instrucoes diretas de uso
4. Garantir que os labels de imagem correspondam aos disponiveis no sistema
5. Ajustar tags de pipeline para o formato correto (scope_etapa)
6. Manter o tom, estilo e fluxo que o usuario deseja
7. NAO inventar labels que nao existem
8. NAO remover informacoes uteis do prompt original

Retorne APENAS o prompt reformulado, com as correcoes aplicadas, sem explicacoes."""


def register_routes(app, deps):
    settings = deps.settings

    @app.post("/api/prompt-assistant/refine")
    async def refine_prompt(body: dict):
        raw_prompt = (body.get("prompt") or "").strip()
        change_request = (body.get("change_request") or "").strip()
        if not raw_prompt:
            return _err("Informe o prompt para refinar.")

        # Buscar labels de imagem disponiveis
        images = await asyncio.to_thread(image_repo.list_images)
        image_labels = [img.get("label", "") for img in images if img.get("label")]

        # Buscar tags disponiveis
        all_tags = await asyncio.to_thread(tag_repo.get_all)
        tag_names = list(all_tags.keys()) if all_tags else []

        # Construir contexto do sistema
        context_parts = [SYSTEM_PROMPT]

        if image_labels:
            context_parts.append(
                f"\n\n## LABELS DE IMAGEM DISPONIVEIS\n"
                f"Labels cadastradas na biblioteca: {', '.join(image_labels)}\n"
                f"Use APENAS esses labels no prompt."
            )

        if tag_names:
            pipeline_tags = [t for t in tag_names if any(t.startswith(p) for p in ("clube_", "reset_", "reengajamento_"))]
            if pipeline_tags:
                context_parts.append(
                    f"\n\n## TAGS DE PIPELINE EXISTENTES\n"
                    f"{', '.join(pipeline_tags)}"
                )

        full_system = "\n".join(context_parts)

        # Montar mensagem do usuario
        user_msg = f"Refine este prompt para o sistema:\n\n{raw_prompt}"
        if change_request:
            user_msg += f"\n\n## SOLICITACAO DE MUDANCA\nO usuario pediu especificamente:\n{change_request}\n\nAplique esta solicitacao no prompt refinado."

        user_msg += "\n\nVoce DEVE retornar neste formato EXATO:\n---MUDANCAS---\n[lista numerada de mudancas feitas]\n---PROMPT---\n[prompt completo reformulado]"

        try:
            api_key = settings.get("openrouter_api_key", "")
            if not api_key:
                return _err("API key nao configurada. Configure em Configuracoes.")

            model = settings.get("model", "openai/gpt-4o-mini")

            client = OpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=api_key,
            )

            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": full_system},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.5,
                max_tokens=5000,
            )

            result = response.choices[0].message.content.strip()

            # Extrair mudancas e prompt refinado
            changes = ""
            refined = result
            if "---MUDANCAS---" in result and "---PROMPT---" in result:
                parts = result.split("---PROMPT---", 1)
                changes_part = parts[0].replace("---MUDANCAS---", "").strip()
                refined = parts[1].strip() if len(parts) > 1 else result
                changes = changes_part

            return _ok({"refined": refined, "original": raw_prompt, "changes": changes})

        except Exception as e:
            logger.error("[PromptAssistant] Error: %s", e)
            return _err(f"Erro ao refinar prompt: {e}")
