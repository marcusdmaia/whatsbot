import { h } from 'preact';
import htm from 'htm';

const html = htm.bind(h);

function InfoSection({ title, children }) {
  return html`
    <section class="bg-white border border-wa-border rounded-xl p-5 shadow-sm">
      <h2 class="text-sm font-semibold text-wa-text uppercase tracking-wider mb-3">${title}</h2>
      <div class="text-sm text-wa-text leading-relaxed space-y-3">
        ${children}
      </div>
    </section>
  `;
}

function TokenBadge({ token, hint }) {
  return html`
    <div class="flex flex-col gap-1 rounded-lg border border-wa-border bg-wa-panel px-3 py-2">
      <code class="text-xs font-mono text-wa-text">${token}</code>
      <span class="text-[11px] text-wa-secondary">${hint}</span>
    </div>
  `;
}

export function InfoPage() {
  return html`
    <div class="space-y-4">
      <section class="bg-white border border-wa-border rounded-xl p-5 shadow-sm">
        <div class="flex flex-col gap-2">
          <div class="text-xs font-semibold uppercase tracking-wider text-wa-secondary">Guia do sistema</div>
          <h1 class="text-2xl font-semibold text-wa-text">Informações</h1>
          <p class="text-sm text-wa-secondary max-w-4xl">
            Aqui fica o mapa de uso do WhatsBot: agentes, gatilhos, tags, Kanban, follow-up, campanhas, agendamento e os atalhos que você pode inserir no prompt para deixar tudo automático.
          </p>
        </div>
      </section>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <${InfoSection} title="Como o sistema trabalha">
          <p>
            O contato entra por gatilho ou por agente manual. Depois disso, a conversa fica sob responsabilidade daquele agente até uma nova transferência.
          </p>
          <p>
            Quando um humano responde, a IA daquele contato pode ser pausada. Quando uma campanha, follow-up ou transferência chama outro agente, a posse da conversa muda automaticamente.
          </p>
        <//>

        <${InfoSection} title="Kanban e tags">
          <p>
            Cada etapa do Kanban é uma tag de pipeline. A etapa oficial do lead muda junto com a tag, então o quadro é o estado real do contato.
          </p>
          <p>
            O sistema mantém apenas uma tag de pipeline por vez. Se você mover o lead de coluna manualmente, a tag troca sozinha.
          </p>
        <//>

        <${InfoSection} title="Etiquetas automáticas">
          <p>
            Use etiquetas extras para marcar interesse, urgência, compra, ausência de resposta ou qualquer outro detalhe útil.
          </p>
          <p>
            A IA pode aplicar essas etiquetas usando a ferramenta <code class="font-mono text-xs">set_contact_tags</code>.
            Para pipeline, use <code class="font-mono text-xs">pipeline_tag</code>. Para etiquetas extras, use <code class="font-mono text-xs">add_tags</code> e <code class="font-mono text-xs">remove_tags</code>.
          </p>
        <//>

        <${InfoSection} title="Agentes">
          <p>
            Cada agente pode ter prompt próprio, modo de acionamento, gatilhos e setor. Você pode criar um agente para vendas, outro para suporte e outro para financeiro.
          </p>
          <p>
            A própria IA também pode chamar outro agente usando <code class="font-mono text-xs">transfer_to_agent</code>.
          </p>
        <//>

        <${InfoSection} title="Agendamento e follow-up">
          <p>
            Você pode agendar uma mensagem única ou uma mensagem com agente vinculado. O mesmo vale para follow-up e campanhas por estágio.
          </p>
          <p>
            Se o envio tiver agente, a conversa continua com esse agente. Se for mensagem única, o sistema envia só a mensagem e para por ali.
          </p>
        <//>

        <${InfoSection} title="Biblioteca de imagens">
          <p>
            A biblioteca de imagens aceita label. A IA chama a tool <code class="font-mono text-xs">send_image_attachment</code> e o backend resolve o arquivo certo.
          </p>
          <p>
            Isso serve para imagem, áudio e PDF quando você precisar disparar mídia do servidor.
          </p>
        <//>
      </div>

      <${InfoSection} title="Atalhos de prompt">
        <p>
          Clique em um atalho para inserir a variável exatamente no ponto do cursor. No processamento da conversa, o sistema troca esses marcadores pelos dados reais do contato.
        </p>
        <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2">
          <${TokenBadge} token="{{primeiro_nome}}" hint="Primeiro nome do contato" />
          <${TokenBadge} token="{{nome_completo}}" hint="Nome completo do contato" />
          <${TokenBadge} token="{{telefone}}" hint="Telefone do contato" />
          <${TokenBadge} token="{{produto}}" hint="Nome do produto" />
          <${TokenBadge} token="{{produto_slug}}" hint="Produto em slug: clube ou reset" />
          <${TokenBadge} token="{{etapa}}" hint="Etapa atual do Kanban" />
          <${TokenBadge} token="{{etapa_slug}}" hint="Tag bruta da etapa" />
          <${TokenBadge} token="{{tags}}" hint="Tags do contato" />
          <${TokenBadge} token="{{agente_atual}}" hint="Agente responsável" />
          <${TokenBadge} token="{{data_atual}}" hint="Data atual" />
          <${TokenBadge} token="{{hora_atual}}" hint="Hora atual" />
          <${TokenBadge} token="{{dia_semana}}" hint="Dia da semana" />
        </div>
      <//>

      <${InfoSection} title="Exemplo rápido de uso">
        <p>Você pode escrever no prompt algo assim:</p>
        <pre class="bg-wa-panel border border-wa-border rounded-lg p-3 text-xs overflow-auto whitespace-pre-wrap">Olá {{primeiro_nome}}, tudo certo? Vi que você entrou na etapa {{etapa}} e estou te chamando pelo setor {{agente_atual}}.</pre>
        <p>
          O sistema vai trocar esses marcadores automaticamente quando a conversa acontecer.
        </p>
      <//>

      <${InfoSection} title="Regras importantes">
        <ul class="space-y-2 list-disc pl-5">
          <li>Uma conversa pode ficar com apenas um agente responsável por vez.</li>
          <li>Uma conversa pode ter apenas uma tag de pipeline ativa por vez.</li>
          <li>O Kanban é o estado oficial do lead.</li>
          <li>Follow-up e campanhas precisam escolher se vão enviar mensagem única ou com agente.</li>
          <li>Se precisar mover um lead de fase, use a tool <code class="font-mono text-xs">set_contact_tags</code>.</li>
        </ul>
      <//>
    </div>
  `;
}
