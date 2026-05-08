import { h } from 'preact';
import { useState } from 'preact/hooks';
import htm from 'htm';

const html = htm.bind(h);

export function PromptAssistant({ onNotify }) {
  const [input, setInput] = useState('');
  const [changeRequest, setChangeRequest] = useState('');
  const [result, setResult] = useState('');
  const [changes, setChanges] = useState('');
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  async function handleRefine() {
    const text = input.trim();
    if (!text) {
      onNotify?.('Cole o prompt para refinar.');
      return;
    }
    setLoading(true);
    setResult('');
    setChanges('');
    try {
      const res = await fetch('/api/prompt-assistant/refine', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: text, change_request: changeRequest.trim() }),
      });
      const data = await res.json();
      if (data.ok) {
        setResult(data.data.refined);
        setChanges(data.data.changes || '');
      } else {
        onNotify?.(data.error || 'Erro ao refinar prompt.');
      }
    } catch (e) {
      onNotify?.('Erro de conexao.');
    } finally {
      setLoading(false);
    }
  }

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(result);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      onNotify?.('Erro ao copiar.');
    }
  }

  return html`
    <div class="max-w-5xl mx-auto p-4">
      <div class="rounded-[24px] border border-wa-border bg-white shadow-[0_20px_60px_-48px_rgba(17,27,33,0.55)] p-6">
        <div class="mb-6">
          <div class="text-[11px] uppercase tracking-[0.28em] text-wa-secondary">Ferramenta</div>
          <h2 class="text-2xl font-semibold text-wa-text mt-1">Assistente de Prompt</h2>
          <p class="mt-2 text-sm text-wa-secondary">
            Cole o prompt do agente. Opcional: descreva o que não está funcionando para o assistente corrigir.
          </p>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <!-- Input -->
          <div class="flex flex-col">
            <label class="text-[13px] font-medium text-wa-text block mb-2">Prompt original</label>
            <textarea
              value=${input}
              onInput=${(e) => setInput(e.target.value)}
              rows="14"
              placeholder="Cole aqui o prompt do agente..."
              class="w-full bg-wa-panel text-wa-text px-4 py-3 rounded-2xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none resize-none font-mono leading-relaxed"
            ></textarea>
            <div class="mt-3">
              <label class="text-[13px] font-medium text-wa-text block mb-2">
                Solicitação de mudança <span class="text-wa-secondary text-[11px] font-normal">(opcional)</span>
              </label>
              <textarea
                value=${changeRequest}
                onInput=${(e) => setChangeRequest(e.target.value)}
                rows="4"
                placeholder="Ex: as imagens não estão sendo enviadas, corrigir labels..."
                class="w-full bg-wa-panel text-wa-text px-4 py-3 rounded-2xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none resize-none leading-relaxed"
              ></textarea>
            </div>
            <button
              onClick=${handleRefine}
              disabled=${loading || !input.trim()}
              class="mt-3 w-full px-4 py-2.5 rounded-xl bg-wa-accent hover:bg-wa-accentDark disabled:opacity-50 text-white text-sm font-medium transition-colors"
            >
              ${loading ? 'Refinando...' : 'Refinar Prompt'}
            </button>
          </div>

          <!-- Output -->
          <div class="flex flex-col">
            <label class="text-[13px] font-medium text-wa-text block mb-2">Prompt refinado</label>
            <textarea
              value=${result}
              readonly=${true}
              rows="20"
              placeholder="O prompt refinado aparecera aqui..."
              class="w-full bg-wa-panel text-wa-text px-4 py-3 rounded-2xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none resize-none font-mono leading-relaxed"
            ></textarea>
            <div class="flex gap-2 mt-3">
              ${result ? html`
                <button
                  onClick=${handleCopy}
                  class="flex-1 px-4 py-2.5 rounded-xl bg-wa-teal hover:opacity-90 text-white text-sm font-medium transition-colors"
                >
                  ${copied ? 'Copiado!' : 'Copiar Prompt'}
                </button>
              ` : null}
            </div>
          </div>
        </div>

        <!-- Changes List -->
        ${changes ? html`
          <div class="mt-6 border-t border-wa-border pt-4">
            <div class="text-[13px] font-semibold text-wa-text mb-3">Mudanças aplicadas</div>
            <div class="bg-wa-panel rounded-2xl p-4 text-sm text-wa-text leading-relaxed whitespace-pre-wrap font-mono text-[12px]">
              ${changes}
            </div>
          </div>
        ` : null}

        <div class="mt-6 border-t border-wa-border pt-4">
          <div class="text-xs text-wa-secondary">
            <strong>Dica:</strong> Se não funcionar como esperado, descreva o problema na "Solicitação de mudança" e refine novamente.
          </div>
        </div>
      </div>
    </div>
  `;
}
