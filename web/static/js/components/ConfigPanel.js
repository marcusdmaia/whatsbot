import { h } from 'preact';
import { useState, useEffect, useRef } from 'preact/hooks';
import htm from 'htm';
import {
  testApiKey,
  checkForUpdates,
  performUpdate,
  getLibraryImages,
  uploadLibraryImage,
  sendLibraryImage,
  deleteLibraryImage,
  getAgents,
  createAgent,
  updateAgent,
  deleteAgent,
  getAgentTriggers,
  createAgentTrigger,
  updateAgentTrigger,
  deleteAgentTrigger,
} from '../services/api.js';
import { ModelSelect } from './ModelSelect.js';

const html = htm.bind(h);

const PROMPT_SNIPPETS = [
  { label: 'Primeiro nome', token: '{{primeiro_nome}}' },
  { label: 'Nome completo', token: '{{nome_completo}}' },
  { label: 'Telefone', token: '{{telefone}}' },
  { label: 'Produto', token: '{{produto}}' },
  { label: 'Produto slug', token: '{{produto_slug}}' },
  { label: 'Etapa', token: '{{etapa}}' },
  { label: 'Etapa slug', token: '{{etapa_slug}}' },
  { label: 'Tags', token: '{{tags}}' },
  { label: 'Agente atual', token: '{{agente_atual}}' },
  { label: 'Data', token: '{{data_atual}}' },
  { label: 'Hora', token: '{{hora_atual}}' },
  { label: 'Dia da semana', token: '{{dia_semana}}' },
];

function Section({ title, children }) {
  return html`
    <div class="bg-white rounded-xl p-5 border border-wa-border shadow-sm">
      ${title ? html`
        <h3 class="text-xs font-semibold text-wa-secondary uppercase tracking-wider mb-4">${title}</h3>
      ` : null}
      <div class="flex flex-col gap-4">
        ${children}
      </div>
    </div>
  `;
}

function PromptShortcutBar({ onInsert }) {
  return html`
    <div class="flex flex-wrap gap-2">
      ${PROMPT_SNIPPETS.map((item) => html`
        <button
          type="button"
          onMouseDown=${(e) => e.preventDefault()}
          onClick=${() => onInsert(item.token)}
          title=${item.token}
          class="px-3 py-1.5 rounded-full text-xs font-medium border border-wa-border bg-wa-panel hover:bg-wa-hover text-wa-text transition-colors"
        >
          ${item.label}
        </button>
      `)}
    </div>
  `;
}

export function ConfigPanel({ config, saving, onSave, onNotify }) {
  const [apiKey, setApiKey] = useState('');
  const [model, setModel] = useState('');
  const [audioModel, setAudioModel] = useState('');
  const [imageModel, setImageModel] = useState('');
  const [systemPrompt, setSystemPrompt] = useState('');
  const [autoReply, setAutoReply] = useState(true);
  const [maxContext, setMaxContext] = useState(10);
  const [batchDelay, setBatchDelay] = useState(3);
  const [splitMessages, setSplitMessages] = useState(true);
  const [splitDelay, setSplitDelay] = useState(2);
  const [audioTranscriptionEnabled, setAudioTranscriptionEnabled] = useState(true);
  const [imageTranscriptionEnabled, setImageTranscriptionEnabled] = useState(true);
  const [transferAlertEnabled, setTransferAlertEnabled] = useState(true);
  const [transferAlertDuration, setTransferAlertDuration] = useState(5);
  const [maxExecutions, setMaxExecutions] = useState(200);
  const [defaultAiEnabled, setDefaultAiEnabled] = useState(true);
  const [testing, setTesting] = useState(false);
  const [webPassword, setWebPassword] = useState('');
  const [webPasswordConfirm, setWebPasswordConfirm] = useState('');
  const [removePassword, setRemovePassword] = useState(false);

  const [saveSuccess, setSaveSuccess] = useState(false);
  const [promptFullscreen, setPromptFullscreen] = useState(false);
  const [updating, setUpdating] = useState(false);
  const [currentVersion, setCurrentVersion] = useState('');
  const [latestVersion, setLatestVersion] = useState('');
  const [updateAvailable, setUpdateAvailable] = useState(false);
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [libraryImages, setLibraryImages] = useState([]);
  const [libraryLoading, setLibraryLoading] = useState(false);
  const [libraryUploading, setLibraryUploading] = useState(false);
  const [libraryLabel, setLibraryLabel] = useState('');
  const [libraryDescription, setLibraryDescription] = useState('');
  const [libraryStorageUrl, setLibraryStorageUrl] = useState('');
  const [libraryFile, setLibraryFile] = useState(null);
  const [testPhone, setTestPhone] = useState('');
  const [testImageLabel, setTestImageLabel] = useState('');
  const [testImageMessage, setTestImageMessage] = useState('');
  const [agents, setAgents] = useState([]);
  const [agentTriggers, setAgentTriggers] = useState([]);
  const [agentsLoading, setAgentsLoading] = useState(false);
  const [agentName, setAgentName] = useState('');
  const [agentDescription, setAgentDescription] = useState('');
  const [agentPrompt, setAgentPrompt] = useState('');
  const [agentModel, setAgentModel] = useState('');
  const [agentInvokeMode, setAgentInvokeMode] = useState('always');
  const [agentTriggerText, setAgentTriggerText] = useState('');
  const [agentTriggerMode, setAgentTriggerMode] = useState('starts_with');
  const [agentTriggerPriority, setAgentTriggerPriority] = useState(100);
  const [editingAgentId, setEditingAgentId] = useState(null);
  const [editAgentName, setEditAgentName] = useState('');
  const [editAgentDescription, setEditAgentDescription] = useState('');
  const [editAgentPrompt, setEditAgentPrompt] = useState('');
  const [editAgentModel, setEditAgentModel] = useState('');
  const [editAgentInvokeMode, setEditAgentInvokeMode] = useState('always');
  const [editTriggerText, setEditTriggerText] = useState('');
  const [editTriggerMode, setEditTriggerMode] = useState('starts_with');
  const [editTriggerPriority, setEditTriggerPriority] = useState(100);

  const systemPromptRef = useRef(null);
  const fullscreenPromptRef = useRef(null);
  const agentPromptRef = useRef(null);
  const editAgentPromptRef = useRef(null);

  // Check for updates on mount
  useEffect(() => {
    fetchVersionInfo();
    loadLibraryImages();
    loadAgentsAndTriggers();
  }, []);

  async function fetchVersionInfo() {
    setCheckingUpdate(true);
    try {
      const res = await checkForUpdates();
      if (res.ok) {
        setCurrentVersion(res.data.current_version || '');
        setLatestVersion(res.data.latest_version || '');
        setUpdateAvailable(res.data.update_available || false);
      }
    } catch (e) {}
    setCheckingUpdate(false);
  }

  async function loadLibraryImages() {
    setLibraryLoading(true);
    try {
      const res = await getLibraryImages();
      if (res.ok) {
        setLibraryImages(res.data || []);
      } else {
        onNotify(res.error || 'Falha ao carregar biblioteca.');
      }
    } catch (e) {
      onNotify('Erro ao carregar biblioteca.');
    } finally {
      setLibraryLoading(false);
    }
  }

  async function handleUploadLibraryImage() {
    const label = libraryLabel.trim();
    if (!label) {
      onNotify('Informe um label para a imagem.');
      return;
    }
    if (!libraryFile && !libraryStorageUrl.trim()) {
      onNotify('Envie um arquivo ou informe uma URL externa.');
      return;
    }

    setLibraryUploading(true);
    try {
      const res = await uploadLibraryImage({
        label,
        description: libraryDescription,
        storageUrl: libraryStorageUrl,
        file: libraryFile,
      });
      if (res.ok) {
        onNotify('Imagem salva na biblioteca.');
        setLibraryLabel('');
        setLibraryDescription('');
        setLibraryStorageUrl('');
        setLibraryFile(null);
        await loadLibraryImages();
      } else {
        onNotify(res.error || 'Falha no upload da imagem.');
      }
    } catch (e) {
      onNotify('Erro no upload da imagem.');
    } finally {
      setLibraryUploading(false);
    }
  }

  async function handleTestSendLibraryImage() {
    const phone = testPhone.trim();
    const label = testImageLabel.trim();
    if (!phone || !label) {
      onNotify('Informe telefone e label para testar envio.');
      return;
    }
    try {
      const res = await sendLibraryImage(phone, label, testImageMessage.trim());
      if (res.ok) {
        onNotify('Imagem enviada para teste.');
      } else {
        onNotify(res.error || 'Falha ao enviar imagem de teste.');
      }
    } catch (e) {
      onNotify('Erro no teste de envio.');
    }
  }

  function openKanban() {
    window.history.pushState(null, '', '/kanban');
    window.dispatchEvent(new PopStateEvent('popstate'));
  }

  function insertTextAtCursor(ref, value, setValue, snippet) {
    const textarea = ref?.current;
    if (!textarea) {
      setValue(`${value}${snippet}`);
      return;
    }
    const start = textarea.selectionStart ?? value.length;
    const end = textarea.selectionEnd ?? value.length;
    const next = `${value.slice(0, start)}${snippet}${value.slice(end)}`;
    setValue(next);
    requestAnimationFrame(() => {
      textarea.focus();
      const pos = start + snippet.length;
      try {
        textarea.setSelectionRange(pos, pos);
      } catch (e) {}
    });
  }

  function insertSystemPrompt(snippet) {
    const ref = promptFullscreen ? fullscreenPromptRef : systemPromptRef;
    insertTextAtCursor(ref, systemPrompt, setSystemPrompt, snippet);
  }

  function insertAgentPrompt(snippet) {
    insertTextAtCursor(agentPromptRef, agentPrompt, setAgentPrompt, snippet);
  }

  function insertEditAgentPrompt(snippet) {
    insertTextAtCursor(editAgentPromptRef, editAgentPrompt, setEditAgentPrompt, snippet);
  }

  async function loadAgentsAndTriggers() {
    setAgentsLoading(true);
    try {
      const [agentsRes, triggersRes] = await Promise.all([
        getAgents(),
        getAgentTriggers(),
      ]);
      if (agentsRes.ok) {
        setAgents(agentsRes.data || []);
      } else {
        onNotify(agentsRes.error || 'Falha ao carregar agentes.');
      }
      if (triggersRes.ok) {
        setAgentTriggers(triggersRes.data || []);
      } else {
        onNotify(triggersRes.error || 'Falha ao carregar gatilhos.');
      }
    } catch (e) {
      onNotify('Erro ao carregar agentes/gatilhos.');
    } finally {
      setAgentsLoading(false);
    }
  }

  async function handleCreateAgent() {
    const name = agentName.trim();
    if (!name) {
      onNotify('Informe o nome do agente.');
      return;
    }
    const triggerText = agentTriggerText.trim();
    if (agentInvokeMode === 'trigger_only' && !triggerText) {
      onNotify('Este agente está em "só com gatilho". Informe o gatilho do agente.');
      return;
    }
    try {
      const res = await createAgent({
        name,
        description: agentDescription.trim(),
        system_prompt: agentPrompt,
        model: agentModel.trim(),
        invoke_mode: agentInvokeMode,
      });
      if (!res.ok) {
        onNotify(res.error || 'Falha ao criar agente.');
        return;
      }
      const createdAgent = res.data || {};
      if (triggerText && createdAgent.id) {
        const triggerRes = await createAgentTrigger({
          keyword: triggerText,
          match_mode: agentTriggerMode,
          agent_id: parseInt(createdAgent.id, 10),
          priority: parseInt(agentTriggerPriority, 10) || 100,
          active: true,
        });
        if (!triggerRes.ok) {
          onNotify(`Agente criado, mas falhou ao criar gatilho: ${triggerRes.error || 'erro desconhecido'}`);
        } else {
          const modeLabel = agentTriggerMode === 'contains'
            ? 'contém na frase'
            : agentTriggerMode === 'exact'
              ? 'frase exata'
              : 'início da frase';
          onNotify(`Agente criado com gatilho: "${triggerText}" (${modeLabel}).`);
        }
      } else {
        onNotify('Agente criado.');
      }
      setAgentName('');
      setAgentDescription('');
      setAgentPrompt('');
      setAgentModel('');
      setAgentInvokeMode('always');
      setAgentTriggerText('');
      setAgentTriggerMode('starts_with');
      setAgentTriggerPriority(100);
      await loadAgentsAndTriggers();
    } catch (e) {
      onNotify('Erro ao criar agente.');
    }
  }

  async function handleDeleteAgent(agentId) {
    if (!confirm('Remover este agente?')) return;
    try {
      const res = await deleteAgent(agentId);
      if (!res.ok) {
        console.error('Erro ao remover agente:', res.error);
        onNotify(res.error || 'Falha ao remover agente.');
        return;
      }
      onNotify('Agente removido.');
      await loadAgentsAndTriggers();
    } catch (e) {
      console.error('Erro ao remover agente:', e);
      onNotify('Erro ao remover agente.');
    }
  }

  async function handleToggleAgent(agent) {
    try {
      const res = await updateAgent(agent.id, { active: !agent.active });
      if (!res.ok) {
        onNotify(res.error || 'Falha ao atualizar agente.');
        return;
      }
      await loadAgentsAndTriggers();
    } catch (e) {
      onNotify('Erro ao atualizar agente.');
    }
  }

  function startEditAgent(agent) {
    setEditingAgentId(agent.id);
    setEditAgentName(agent.name || '');
    setEditAgentDescription(agent.description || '');
    setEditAgentPrompt(agent.system_prompt || '');
    setEditAgentModel(agent.model || '');
    setEditAgentInvokeMode(agent.invoke_mode || 'always');
    setEditTriggerText('');
    setEditTriggerMode('starts_with');
    setEditTriggerPriority(100);
  }

  function cancelEditAgent() {
    setEditingAgentId(null);
    setEditAgentName('');
    setEditAgentDescription('');
    setEditAgentPrompt('');
    setEditAgentModel('');
    setEditAgentInvokeMode('always');
    setEditTriggerText('');
    setEditTriggerMode('starts_with');
    setEditTriggerPriority(100);
  }

  async function handleSaveAgentEdit() {
    if (!editingAgentId) return;
    const name = editAgentName.trim();
    if (!name) {
      onNotify('Nome do agente é obrigatório.');
      return;
    }
    try {
      const res = await updateAgent(editingAgentId, {
        name,
        description: editAgentDescription.trim(),
        system_prompt: editAgentPrompt,
        model: editAgentModel.trim(),
        invoke_mode: editAgentInvokeMode,
      });
      if (!res.ok) {
        onNotify(res.error || 'Falha ao salvar agente.');
        return;
      }
      onNotify('Agente atualizado.');
      cancelEditAgent();
      await loadAgentsAndTriggers();
    } catch (e) {
      onNotify('Erro ao salvar agente.');
    }
  }

  function getTriggersForAgent(agentId) {
    return (agentTriggers || []).filter((t) => String(t.agent_id) === String(agentId));
  }

  function getTriggerModeLabel(mode) {
    if (mode === 'contains') return 'contém na frase';
    if (mode === 'exact') return 'frase exata';
    return 'início da frase';
  }

  async function handleCreateTrigger(agentId) {
    const keyword = editTriggerText.trim();
    if (!keyword) {
      onNotify('Informe o gatilho.');
      return;
    }
    if (!agentId) {
      onNotify('Agente inválido para o gatilho.');
      return;
    }
    try {
      const res = await createAgentTrigger({
        keyword,
        match_mode: editTriggerMode,
        agent_id: parseInt(agentId, 10),
        priority: parseInt(editTriggerPriority, 10) || 100,
        active: true,
      });
      if (!res.ok) {
        onNotify(res.error || 'Falha ao criar gatilho.');
        return;
      }
      onNotify('Gatilho criado.');
      setEditTriggerText('');
      setEditTriggerPriority(100);
      setEditTriggerMode('starts_with');
      await loadAgentsAndTriggers();
    } catch (e) {
      onNotify('Erro ao criar gatilho.');
    }
  }

  async function handleDeleteTrigger(triggerId) {
    if (!confirm('Remover este gatilho?')) return;
    try {
      const res = await deleteAgentTrigger(triggerId);
      if (!res.ok) {
        onNotify(res.error || 'Falha ao remover gatilho.');
        return;
      }
      onNotify('Gatilho removido.');
      await loadAgentsAndTriggers();
    } catch (e) {
      onNotify('Erro ao remover gatilho.');
    }
  }

  async function handleToggleTrigger(trigger) {
    try {
      const res = await updateAgentTrigger(trigger.id, { active: !trigger.active });
      if (!res.ok) {
        onNotify(res.error || 'Falha ao atualizar gatilho.');
        return;
      }
      await loadAgentsAndTriggers();
    } catch (e) {
      onNotify('Erro ao atualizar gatilho.');
    }
  }

  // Populate form when config loads
  useEffect(() => {
    if (config) {
      setApiKey(''); // Don't show masked key in input
      setModel(config.model || '');
      setAudioModel(config.audio_model || '');
      setImageModel(config.image_model || '');
      setSystemPrompt(config.system_prompt || '');
      setAutoReply(config.auto_reply ?? true);
      setMaxContext(config.max_context_messages ?? 10);
      setBatchDelay(config.message_batch_delay ?? 3);
      setSplitMessages(config.split_messages ?? true);
      setSplitDelay(config.split_message_delay ?? 2);
      setAudioTranscriptionEnabled(config.audio_transcription_enabled ?? true);
      setImageTranscriptionEnabled(config.image_transcription_enabled ?? true);
      setTransferAlertEnabled(config.transfer_alert_enabled ?? true);
      setTransferAlertDuration(config.transfer_alert_duration ?? 5);
      setMaxExecutions(config.max_executions ?? 200);
      setDefaultAiEnabled(config.default_ai_enabled ?? true);
    }
  }, [config]);

  const [testResult, setTestResult] = useState(null); // {ok, message}

  async function handleTestKey() {
    const key = apiKey.trim();
    if (!key) {
      onNotify('Insira uma API key primeiro.');
      return;
    }
    setTesting(true);
    setTestResult(null);
    try {
      const res = await testApiKey(key);
      if (res.ok) {
        setTestResult({ ok: res.data.valid, message: res.data.message });
        onNotify(res.data.message);
        // Auto-save when key is valid
        if (res.data.valid) {
          await onSave({ openrouter_api_key: key });
        }
      } else {
        setTestResult({ ok: false, message: res.error || 'Erro ao testar.' });
        onNotify(res.error || 'Erro ao testar.');
      }
    } catch {
      setTestResult({ ok: false, message: 'Erro de conexão.' });
      onNotify('Erro de conexão.');
    }
    setTesting(false);
  }

  const handleUpdate = async () => {
    if (!confirm('Deseja atualizar o WhatsBot para a versão mais recente?\nO servidor precisará ser reiniciado após a atualização.')) return;
    setUpdating(true);
    try {
      const res = await performUpdate();
      if (res.ok) {
        onNotify(res.data?.message || 'Atualização concluída! Reinicie o servidor.');
        await fetchVersionInfo();
      } else {
        onNotify(res.error || 'Erro ao atualizar.');
      }
    } catch (e) {
      onNotify('Erro de conexão ao atualizar.');
    } finally {
      setUpdating(false);
    }
  };

  async function handleSave() {
    const data = {
      model: model.trim() || 'openai/gpt-4o-mini',
      audio_model: audioModel.trim() || 'google/gemini-2.0-flash-001',
      image_model: imageModel.trim() || 'google/gemini-2.0-flash-001',
      system_prompt: systemPrompt,
      auto_reply: autoReply,
      max_context_messages: parseInt(maxContext, 10) || 10,
      message_batch_delay: isNaN(parseFloat(batchDelay)) ? 0 : parseFloat(batchDelay),
      split_messages: splitMessages,
      split_message_delay: isNaN(parseFloat(splitDelay)) ? 0 : parseFloat(splitDelay),
      audio_transcription_enabled: audioTranscriptionEnabled,
      image_transcription_enabled: imageTranscriptionEnabled,
      transfer_alert_enabled: transferAlertEnabled,
      transfer_alert_duration: parseInt(transferAlertDuration, 10) || 5,
      max_executions: parseInt(maxExecutions, 10) || 200,
      default_ai_enabled: defaultAiEnabled,
    };
    // Only include api_key if user typed a new one
    if (apiKey.trim()) {
      data.openrouter_api_key = apiKey.trim();
    }
    // Handle password change/removal
    if (removePassword) {
      data.web_password = '';
    } else if (webPassword.trim()) {
      if (webPassword !== webPasswordConfirm) {
        onNotify('As senhas não coincidem.');
        return;
      }
      data.web_password = webPassword;
    }
    setSaveSuccess(false);
    const result = await onSave(data);
    if (result !== false) {
      setSaveSuccess(true);
      setWebPassword('');
      setWebPasswordConfirm('');
      setRemovePassword(false);
      setTimeout(() => setSaveSuccess(false), 3000);
    }
  }

  if (!config) {
    return html`<div class="bg-white rounded-xl p-5 animate-pulse-slow text-wa-secondary border border-wa-border">Carregando...</div>`;
  }

  return html`
    <div class="flex flex-col gap-4 flex-1">

      <!-- Section: API e Modelos -->
      <${Section} title="API e Modelos">
        <!-- API Key -->
        <div>
          <label class="block text-sm font-semibold text-wa-text mb-1">API Key OpenRouter</label>
          <div class="flex gap-2">
            <input
              type="password"
              value=${apiKey}
              onInput=${(e) => setApiKey(e.target.value)}
              placeholder=${config.openrouter_api_key || 'sk-or-...'}
              class="flex-1 bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <button
              onClick=${handleTestKey}
              disabled=${testing}
              class="px-4 py-2 bg-wa-panel hover:bg-wa-hover disabled:opacity-50 text-wa-text text-sm rounded-lg transition-colors whitespace-nowrap border border-wa-border"
            >
              ${testing ? '...' : 'Testar'}
            </button>
          </div>
          ${testResult ? html`
            <p class="text-xs mt-1 ${testResult.ok ? 'text-green-600' : 'text-red-500'}">
              ${testResult.ok ? '\u2713' : '\u2717'} ${testResult.message}
            </p>
          ` : config.openrouter_api_key ? html`
            <p class="text-xs mt-1 text-wa-secondary">Chave salva: ${config.openrouter_api_key}</p>
          ` : null}
        </div>

        <!-- Model -->
        <div>
          <label class="block text-sm font-semibold text-wa-text mb-1">Modelo de IA (chat)</label>
          <${ModelSelect}
            value=${model}
            onChange=${setModel}
            placeholder="openai/gpt-4o-mini"
          />
        </div>

        <!-- Audio & Image models -->
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Modelo transcrição áudio</label>
            <${ModelSelect}
              value=${audioModel}
              onChange=${setAudioModel}
              filterModality="audio"
              placeholder="google/gemini-2.0-flash-001"
            />
            <span class="text-xs text-wa-secondary">Modelo com suporte a áudio</span>
            <label class="flex items-center gap-2 mt-2 cursor-pointer">
              <input
                type="checkbox"
                checked=${audioTranscriptionEnabled}
                onChange=${(e) => setAudioTranscriptionEnabled(e.target.checked)}
                class="accent-wa-teal w-4 h-4"
              />
              <span class="text-sm text-wa-text">Ativar transcrição de áudio</span>
            </label>
          </div>
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Modelo descrição imagem</label>
            <${ModelSelect}
              value=${imageModel}
              onChange=${setImageModel}
              filterModality="image"
              placeholder="google/gemini-2.0-flash-001"
            />
            <span class="text-xs text-wa-secondary">Modelo com suporte a visão</span>
            <label class="flex items-center gap-2 mt-2 cursor-pointer">
              <input
                type="checkbox"
                checked=${imageTranscriptionEnabled}
                onChange=${(e) => setImageTranscriptionEnabled(e.target.checked)}
                class="accent-wa-teal w-4 h-4"
              />
              <span class="text-sm text-wa-text">Ativar transcrição de imagem</span>
            </label>
          </div>
        </div>
      <//>

      <!-- Section: System Prompt -->
      <${Section} title="System Prompt">
        <div class="flex-1 flex flex-col">
          <div class="flex items-center justify-between mb-1">
            <label class="block text-sm font-semibold text-wa-text">Prompt</label>
            <button
              type="button"
              onClick=${() => setPromptFullscreen(true)}
              class="text-wa-secondary hover:text-wa-teal transition-colors p-1 rounded"
              title="Abrir editor em tela cheia"
            >
              <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/></svg>
            </button>
          </div>
          <div class="mb-2">
            <div class="text-[11px] font-semibold text-wa-secondary uppercase tracking-wider mb-2">Atalhos do prompt</div>
            <${PromptShortcutBar} onInsert=${insertSystemPrompt} />
          </div>
          <textarea
            ref=${systemPromptRef}
            value=${systemPrompt}
            onInput=${(e) => setSystemPrompt(e.target.value)}
            rows="4"
            class="w-full flex-1 bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none resize-none"
          ></textarea>
        </div>
      <//>

      <!-- Fullscreen Prompt Editor -->
      ${promptFullscreen ? html`
        <div class="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick=${(e) => { if (e.target === e.currentTarget) setPromptFullscreen(false); }}>
          <div class="bg-white w-full h-full rounded-xl flex flex-col shadow-2xl overflow-hidden">
            <div class="flex items-center justify-between px-5 py-3 border-b border-wa-border">
              <h2 class="text-sm font-semibold text-wa-text">System Prompt</h2>
              <button
                type="button"
                onClick=${() => setPromptFullscreen(false)}
                class="text-wa-secondary hover:text-wa-text transition-colors p-1 rounded"
                title="Fechar"
              >
                <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
              </button>
            </div>
            <textarea
              ref=${fullscreenPromptRef}
              value=${systemPrompt}
              onInput=${(e) => setSystemPrompt(e.target.value)}
              class="flex-1 w-full bg-white text-wa-text px-5 py-4 text-sm leading-relaxed focus:outline-none resize-none"
              autofocus
            ></textarea>
            <div class="px-5 py-3 border-t border-wa-border bg-wa-panel/40">
              <div class="text-[11px] font-semibold text-wa-secondary uppercase tracking-wider mb-2">Atalhos do prompt</div>
              <${PromptShortcutBar} onInsert=${insertSystemPrompt} />
            </div>
          </div>
        </div>
      ` : null}

      <!-- Section: Comportamento -->
      <${Section} title="Comportamento">
        <label class="flex items-center gap-3 text-sm font-semibold text-wa-text cursor-pointer p-3 rounded-lg border ${autoReply ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}">
          <input
            type="checkbox"
            checked=${autoReply}
            onChange=${(e) => setAutoReply(e.target.checked)}
            class="w-4 h-4 rounded border-wa-border accent-wa-teal"
          />
          Ativar agente de IA para responder mensagens
        </label>

        <label class="flex items-center gap-3 text-sm font-semibold text-wa-text cursor-pointer p-3 rounded-lg border ${defaultAiEnabled ? 'bg-green-50 border-green-200' : 'bg-red-50 border-red-200'}">
          <input
            type="checkbox"
            checked=${defaultAiEnabled}
            onChange=${(e) => setDefaultAiEnabled(e.target.checked)}
            class="w-4 h-4 rounded border-wa-border accent-wa-teal"
          />
          IA ativada por padrão para novos contatos
        </label>

        <!-- Context & Batch Settings -->
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Mensagens de contexto</label>
            <input
              type="number"
              min="2"
              max="100"
              value=${maxContext}
              onInput=${(e) => setMaxContext(e.target.value)}
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <span class="text-xs text-wa-secondary">Qtd de msgs enviadas ao LLM</span>
          </div>
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Agrupar mensagens (s)</label>
            <input
              type="number"
              min="0"
              max="30"
              step="0.5"
              value=${batchDelay}
              onInput=${(e) => setBatchDelay(e.target.value)}
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <span class="text-xs text-wa-secondary">Espera antes de responder</span>
          </div>
        </div>

        <!-- Split Messages -->
        <div class="flex flex-col gap-2 p-3 bg-wa-panel rounded-lg border border-wa-border">
          <label class="flex items-center gap-2 text-sm font-semibold text-wa-text cursor-pointer">
            <input
              type="checkbox"
              checked=${splitMessages}
              onChange=${(e) => setSplitMessages(e.target.checked)}
              class="w-4 h-4 rounded border-wa-border accent-wa-teal"
            />
            Mensagens picadas (dividir resposta)
          </label>
          <span class="text-xs text-wa-secondary">Divide a resposta da IA em várias mensagens curtas, como uma conversa natural</span>
          ${splitMessages ? html`
            <div class="mt-1">
              <label class="block text-xs font-medium text-wa-text mb-1">Intervalo entre mensagens (s)</label>
              <input
                type="number"
                min="0"
                max="10"
                step="0.5"
                value=${splitDelay}
                onInput=${(e) => setSplitDelay(e.target.value)}
                class="w-32 bg-white text-wa-text px-3 py-1.5 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
            </div>
          ` : null}
        </div>

        <!-- Transfer Alert -->
        <div class="flex flex-col gap-2 p-3 bg-wa-panel rounded-lg border border-wa-border">
          <label class="flex items-center gap-2 text-sm font-semibold text-wa-text cursor-pointer">
            <input
              type="checkbox"
              checked=${transferAlertEnabled}
              onChange=${(e) => setTransferAlertEnabled(e.target.checked)}
              class="w-4 h-4 rounded border-wa-border accent-wa-teal"
            />
            Alerta sonoro ao transferir para humano
          </label>
          <span class="text-xs text-wa-secondary">Emite um alerta sonoro quando a IA transfere o atendimento para um humano</span>
          ${transferAlertEnabled ? html`
            <div class="mt-1">
              <label class="block text-xs font-medium text-wa-text mb-1">Duração do alerta (segundos)</label>
              <input
                type="number"
                min="1"
                max="30"
                step="1"
                value=${transferAlertDuration}
                onInput=${(e) => setTransferAlertDuration(e.target.value)}
                class="w-32 bg-white text-wa-text px-3 py-1.5 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
            </div>
          ` : null}
        </div>
      <//>

      <!-- Section: Avancado -->
      <${Section} title="Avançado">
        <!-- Max Executions -->
        <div>
          <label class="block text-sm font-semibold text-wa-text mb-1">Execuções salvas</label>
          <input
            type="number"
            min="10"
            max="10000"
            step="10"
            value=${maxExecutions}
            onInput=${(e) => setMaxExecutions(e.target.value)}
            class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
          />
          <span class="text-xs text-wa-secondary">Quantidade máxima de execuções e payloads mantidos no banco</span>
        </div>

        <div class="flex flex-col gap-2 p-3 bg-wa-panel rounded-lg border border-wa-border">
          <div class="flex items-center justify-between gap-3">
            <label class="text-sm font-semibold text-wa-text">Kanban de Leads</label>
            <span class="text-xs bg-wa-accent/10 text-wa-accent px-2 py-0.5 rounded-full">Ativo</span>
          </div>
          <span class="text-xs text-wa-secondary">
            Acompanha etapas, campanhas por estagio, agente vinculado e follow-up em massa.
          </span>
          <button
            type="button"
            onClick=${openKanban}
            class="self-start px-3 py-2 rounded-lg text-sm bg-wa-teal text-white hover:bg-wa-tealDark transition-colors"
          >
            Abrir Kanban
          </button>
        </div>

        <!-- Panel Password -->
        <div class="flex flex-col gap-2 p-3 bg-wa-panel rounded-lg border border-wa-border">
          <div class="flex items-center justify-between">
            <label class="text-sm font-semibold text-wa-text">Senha do Painel</label>
            ${config.has_password ? html`
              <span class="text-xs bg-wa-teal text-white px-2 py-0.5 rounded-full">Ativa</span>
            ` : html`
              <span class="text-xs bg-wa-secondary/20 text-wa-secondary px-2 py-0.5 rounded-full">Desativada</span>
            `}
          </div>
          <span class="text-xs text-wa-secondary">Protege o acesso ao painel web com senha</span>
          ${!removePassword ? html`
            <input
              type="password"
              value=${webPassword}
              onInput=${(e) => setWebPassword(e.target.value)}
              placeholder=${config.has_password ? 'Nova senha (deixe vazio para manter)' : 'Definir senha'}
              class="w-full bg-white text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            ${webPassword ? html`
              <input
                type="password"
                value=${webPasswordConfirm}
                onInput=${(e) => setWebPasswordConfirm(e.target.value)}
                placeholder="Confirmar senha"
                class="w-full bg-white text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none ${webPassword && webPasswordConfirm && webPassword !== webPasswordConfirm ? 'border-red-400' : ''}"
              />
              ${webPassword && webPasswordConfirm && webPassword !== webPasswordConfirm ? html`
                <span class="text-xs text-red-500">As senhas não coincidem</span>
              ` : null}
            ` : null}
          ` : null}
          ${config.has_password ? html`
            <label class="flex items-center gap-2 text-sm text-red-600 cursor-pointer mt-1">
              <input
                type="checkbox"
                checked=${removePassword}
                onChange=${(e) => { setRemovePassword(e.target.checked); if (e.target.checked) { setWebPassword(''); setWebPasswordConfirm(''); } }}
                class="w-4 h-4 rounded border-wa-border accent-red-600"
              />
              Remover senha
            </label>
          ` : null}
        </div>

        <!-- Update -->
        <div class="p-3 bg-wa-panel rounded-lg border border-wa-border">
          <div class="flex items-center justify-between">
            <div>
              <label class="text-sm font-semibold text-wa-text">Atualizar WhatsBot</label>
              <div class="flex items-center gap-3 mt-1.5">
                <span class="text-xs text-wa-secondary">
                  Atual: <span class="font-mono font-semibold text-wa-text">${currentVersion || '...'}</span>
                </span>
                ${latestVersion ? html`
                  <span class="text-xs text-wa-secondary">
                    Última: <span class="font-mono font-semibold ${updateAvailable ? 'text-wa-accent' : 'text-green-600'}">${latestVersion}</span>
                  </span>
                ` : null}
                ${!checkingUpdate && !updateAvailable && latestVersion ? html`
                  <span class="text-xs text-green-600 font-medium">Atualizado</span>
                ` : null}
                ${updateAvailable ? html`
                  <span class="text-xs text-wa-accent font-medium">Nova versão disponível</span>
                ` : null}
              </div>
            </div>
            <div class="flex items-center gap-2 ml-4">
              <button
                onClick=${fetchVersionInfo}
                disabled=${checkingUpdate || updating}
                class="px-3 py-2 bg-gray-100 hover:bg-gray-200 disabled:opacity-50 text-wa-text text-sm rounded-lg transition-colors"
                title="Verificar atualizações"
              >
                ${checkingUpdate ? '...' : 'Verificar'}
              </button>
              ${updateAvailable ? html`
                <button
                  onClick=${handleUpdate}
                  disabled=${updating}
                  class="px-4 py-2 bg-wa-accent hover:bg-wa-accentDark disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors whitespace-nowrap"
                >
                  ${updating ? 'Atualizando...' : 'Atualizar'}
                </button>
              ` : null}
            </div>
          </div>
        </div>
      <//>

      <${Section} title="Biblioteca de Imagens">
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Label</label>
            <input
              type="text"
              value=${libraryLabel}
              onInput=${(e) => setLibraryLabel(e.target.value)}
              placeholder="ex.: combo-premium"
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Descrição (opcional)</label>
            <input
              type="text"
              value=${libraryDescription}
              onInput=${(e) => setLibraryDescription(e.target.value)}
              placeholder="ex.: oferta principal"
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Arquivo de imagem</label>
            <input
              type="file"
              accept="image/*"
              onChange=${(e) => setLibraryFile(e.target.files && e.target.files[0] ? e.target.files[0] : null)}
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">URL externa (opcional)</label>
            <input
              type="text"
              value=${libraryStorageUrl}
              onInput=${(e) => setLibraryStorageUrl(e.target.value)}
              placeholder="https://..."
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>
        </div>

        <div class="flex gap-2">
          <button
            onClick=${handleUploadLibraryImage}
            disabled=${libraryUploading}
            class="px-4 py-2 bg-wa-teal hover:bg-wa-tealDark disabled:opacity-50 text-white text-sm rounded-lg transition-colors"
          >
            ${libraryUploading ? 'Enviando...' : 'Salvar na Biblioteca'}
          </button>
          <button
            onClick=${loadLibraryImages}
            disabled=${libraryLoading}
            class="px-4 py-2 bg-wa-panel hover:bg-wa-hover disabled:opacity-50 text-wa-text text-sm rounded-lg transition-colors border border-wa-border"
          >
            ${libraryLoading ? 'Atualizando...' : 'Atualizar Lista'}
          </button>
        </div>

        <div class="border border-wa-border rounded-lg overflow-hidden">
          <div class="px-3 py-2 text-xs font-semibold text-wa-secondary bg-wa-panel">Labels Cadastrados</div>
          <div class="max-h-48 overflow-auto divide-y divide-wa-border bg-white">
            ${libraryImages.length === 0 ? html`
              <div class="px-3 py-2 text-sm text-wa-secondary">Nenhuma imagem cadastrada.</div>
            ` : libraryImages.map((img) => html`
              <div class="px-3 py-2 text-sm flex items-center justify-between gap-2">
                <div class="min-w-0">
                  <div class="font-medium text-wa-text truncate">${img.label}</div>
                  <div class="text-xs text-wa-secondary truncate">${img.filename || img.storage_url || ''}</div>
                </div>
                <div class="flex gap-1 shrink-0">
                  <button
                    onClick=${() => {
                      const newLabel = prompt('Novo label:', img.label);
                      if (newLabel && newLabel.trim() && newLabel.trim() !== img.label) {
                        fetch(`/api/library-images/${encodeURIComponent(img.label)}`, {
                          method: 'PUT',
                          headers: { 'Content-Type': 'application/json' },
                          body: JSON.stringify({ new_label: newLabel.trim() }),
                        }).then(r => r.json()).then(data => {
                          if (data.ok) {
                            setLibraryImages((prev) => prev.map((i) => i.label === img.label ? { ...i, label: newLabel.trim() } : i));
                            onNotify(`Label alterado para "${newLabel.trim()}"`);
                          } else {
                            onNotify(data.error || 'Erro ao editar.');
                          }
                        });
                      }
                    }}
                    class="px-2 py-1 text-[11px] rounded-lg bg-blue-50 text-blue-600 border border-blue-200 hover:bg-blue-100 transition-colors"
                  >
                    Editar
                  </button>
                  <button
                    onClick=${async () => {
                      if (confirm(`Excluir label "${img.label}"?`)) {
                        const res = await deleteLibraryImage(img.label);
                        if (res.ok) {
                          setLibraryImages((prev) => prev.filter((i) => i.label !== img.label));
                        } else {
                          onNotify(res.error || 'Erro ao excluir.');
                        }
                      }
                    }}
                    class="px-2 py-1 text-[11px] rounded-lg bg-red-50 text-red-600 border border-red-200 hover:bg-red-100 transition-colors"
                  >
                    Excluir
                  </button>
                </div>
              </div>
            `)}
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Telefone (teste)</label>
            <input
              type="text"
              value=${testPhone}
              onInput=${(e) => setTestPhone(e.target.value)}
              placeholder="5511999999999"
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Label para envio</label>
            <input
              type="text"
              value=${testImageLabel}
              onInput=${(e) => setTestImageLabel(e.target.value)}
              placeholder="combo-premium"
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>
          <div>
            <label class="block text-sm font-semibold text-wa-text mb-1">Legenda (opcional)</label>
            <input
              type="text"
              value=${testImageMessage}
              onInput=${(e) => setTestImageMessage(e.target.value)}
              placeholder="Mensagem junto com a imagem"
              class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>
        </div>

        <button
          onClick=${handleTestSendLibraryImage}
          class="px-4 py-2 bg-wa-accent hover:bg-wa-accentDark text-white text-sm rounded-lg transition-colors"
        >
          Testar Envio por Label
        </button>
      <//>

      <${Section} title="Roteamento por Setor">
        <div class="text-xs text-wa-secondary">
          Cada agente tem sua própria configuração e seus próprios gatilhos. Depois que um gatilho aciona, o contato fica no agente/setor até nova transferência.
        </div>

        <div class="border border-wa-border rounded-lg p-3 bg-wa-panel">
          <div class="text-sm font-semibold text-wa-text mb-2">Novo Agente</div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="text"
              value=${agentName}
              onInput=${(e) => setAgentName(e.target.value)}
              placeholder="Nome do agente (ex.: vendas)"
              class="w-full bg-white text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <input
              type="text"
              value=${agentDescription}
              onInput=${(e) => setAgentDescription(e.target.value)}
              placeholder="Descrição curta (opcional)"
              class="w-full bg-white text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3">
            <input
              type="text"
              value=${agentModel}
              onInput=${(e) => setAgentModel(e.target.value)}
              placeholder="Modelo opcional (usa padrão se vazio)"
              class="w-full bg-white text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <select
              value=${agentInvokeMode}
              onChange=${(e) => setAgentInvokeMode(e.target.value)}
              class="w-full bg-white text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              <option value="always">Responder em qualquer mensagem</option>
              <option value="new_only">Responder só no início da conversa</option>
              <option value="trigger_only">Responder só com gatilho</option>
            </select>
          </div>
          <div class="mt-3">
            <button
              onClick=${handleCreateAgent}
              class="w-full sm:w-auto px-4 py-2 bg-wa-teal hover:bg-wa-tealDark text-white text-sm rounded-lg transition-colors"
            >
              Criar Agente
            </button>
          </div>
          <div class="mt-3 border border-wa-border rounded-lg p-2 bg-white">
            <div class="text-xs font-semibold text-wa-text mb-2">Gatilho inicial do agente (opcional)</div>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                type="text"
                value=${agentTriggerText}
                onInput=${(e) => setAgentTriggerText(e.target.value)}
                placeholder="palavra ou frase"
                class="sm:col-span-2 w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
              <select
                value=${agentTriggerMode}
                onChange=${(e) => setAgentTriggerMode(e.target.value)}
                class="w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              >
                <option value="starts_with">Início da frase</option>
                <option value="contains">Contém na frase</option>
                <option value="exact">Frase exata</option>
              </select>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-2">
              <input
                type="number"
                min="1"
                value=${agentTriggerPriority}
                onInput=${(e) => setAgentTriggerPriority(e.target.value)}
                placeholder="Prioridade"
                class="w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
              <button
                onClick=${() => handleCreateTrigger(null)}
                class="sm:col-span-2 px-3 py-2 rounded text-sm bg-wa-accent text-white hover:bg-wa-accentDark"
              >
                Adicionar Gatilho
              </button>
            </div>
          </div>
          <div class="mt-3">
            <div class="text-[11px] font-semibold text-wa-secondary uppercase tracking-wider mb-2">Atalhos do prompt do agente</div>
            <${PromptShortcutBar} onInsert=${insertAgentPrompt} />
          </div>
          <textarea
            ref=${agentPromptRef}
            value=${agentPrompt}
            onInput=${(e) => setAgentPrompt(e.target.value)}
            rows="3"
            placeholder="Prompt específico do agente (opcional)"
            class="w-full mt-3 bg-white text-wa-text px-3 py-2 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none resize-none"
          ></textarea>
        </div>

        <div class="border border-wa-border rounded-lg overflow-hidden">
          <div class="px-3 py-2 text-xs font-semibold text-wa-secondary bg-wa-panel">Agentes</div>
          <div class="divide-y divide-wa-border bg-white">
            ${agentsLoading ? html`<div class="px-3 py-2 text-sm text-wa-secondary">Carregando...</div>` : null}
            ${!agentsLoading && agents.length === 0 ? html`<div class="px-3 py-2 text-sm text-wa-secondary">Nenhum agente cadastrado.</div>` : null}
            ${agents.map((a) => html`
              <div class="px-3 py-2">
                <div class="flex items-center justify-between gap-3">
                  <div>
                    <div class="text-sm font-medium text-wa-text">${a.name}</div>
                    <div class="text-xs text-wa-secondary">${a.description || 'Sem descrição'}</div>
                    <div class="text-xs text-wa-secondary mt-0.5">Modo: ${a.invoke_mode || 'always'}</div>
                    <div class="text-xs text-wa-secondary mt-0.5">
                      Gatilhos: ${getTriggersForAgent(a.id).length === 0
                        ? 'nenhum'
                        : getTriggersForAgent(a.id)
                            .slice(0, 3)
                            .map((t) => `"${t.keyword}" (${getTriggerModeLabel(t.match_mode)})`)
                            .join(' | ')}
                    </div>
                  </div>
                  <div class="flex items-center gap-2">
                    <button
                      onClick=${() => handleToggleAgent(a)}
                      class="px-2 py-1 rounded text-xs ${a.active ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-600'}"
                    >
                      ${a.active ? 'Ativo' : 'Inativo'}
                    </button>
                    <button
                      onClick=${() => startEditAgent(a)}
                      class="px-2 py-1 rounded text-xs bg-orange-100 text-orange-700"
                    >
                      Editar
                    </button>
                    <button
                      onClick=${() => handleDeleteAgent(a.id)}
                      class="px-2 py-1 rounded text-xs bg-red-100 text-red-700"
                    >
                      Remover
                    </button>
                  </div>
                </div>
                ${editingAgentId === a.id ? html`
                  <div class="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <input
                      type="text"
                      value=${editAgentName}
                      onInput=${(e) => setEditAgentName(e.target.value)}
                      class="w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
                      placeholder="Nome"
                    />
                    <input
                      type="text"
                      value=${editAgentDescription}
                      onInput=${(e) => setEditAgentDescription(e.target.value)}
                      class="w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
                      placeholder="Descrição"
                    />
                    <input
                      type="text"
                      value=${editAgentModel}
                      onInput=${(e) => setEditAgentModel(e.target.value)}
                      class="w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
                      placeholder="Modelo (opcional)"
                    />
                    <select
                      value=${editAgentInvokeMode}
                      onChange=${(e) => setEditAgentInvokeMode(e.target.value)}
                      class="w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
                    >
                      <option value="always">Responder em qualquer mensagem</option>
                      <option value="new_only">Responder só no início da conversa</option>
                      <option value="trigger_only">Responder só com gatilho</option>
                    </select>
                  </div>
                  <textarea
                    ref=${editAgentPromptRef}
                    value=${editAgentPrompt}
                    onInput=${(e) => setEditAgentPrompt(e.target.value)}
                    rows="3"
                    class="w-full mt-2 bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none resize-none"
                    placeholder="Prompt do agente"
                  ></textarea>
                  <div class="mt-2">
                    <div class="text-[11px] font-semibold text-wa-secondary uppercase tracking-wider mb-2">Atalhos do prompt</div>
                    <${PromptShortcutBar} onInsert=${insertEditAgentPrompt} />
                  </div>
                  <div class="mt-2 flex gap-2 justify-end">
                    <button
                      onClick=${cancelEditAgent}
                      class="px-3 py-1.5 rounded text-xs bg-gray-100 text-gray-700"
                    >
                      Cancelar
                    </button>
                    <button
                      onClick=${handleSaveAgentEdit}
                      class="px-3 py-1.5 rounded text-xs bg-wa-teal text-white"
                    >
                      Salvar Agente
                    </button>
                  </div>
                  <div class="mt-3 border border-wa-border rounded-lg p-2 bg-wa-panel">
                    <div class="text-xs font-semibold text-wa-text mb-2">Gatilhos do agente</div>
                    ${editAgentInvokeMode === 'trigger_only' && getTriggersForAgent(a.id).length === 0 ? html`
                      <div class="mb-2 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-2 py-1">
                        Este agente está em "só com gatilho", mas ainda não tem gatilho ativo.
                      </div>
                    ` : null}
                    <div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      <input
                        type="text"
                        value=${editTriggerText}
                        onInput=${(e) => setEditTriggerText(e.target.value)}
                        placeholder="palavra ou frase"
                        class="sm:col-span-2 w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
                      />
                      <select
                        value=${editTriggerMode}
                        onChange=${(e) => setEditTriggerMode(e.target.value)}
                        class="w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
                      >
                        <option value="starts_with">Início da frase</option>
                        <option value="contains">Contém na frase</option>
                        <option value="exact">Frase exata</option>
                      </select>
                    </div>
                    <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-2">
                      <input
                        type="number"
                        min="1"
                        value=${editTriggerPriority}
                        onInput=${(e) => setEditTriggerPriority(e.target.value)}
                        placeholder="Prioridade"
                        class="w-full bg-white text-wa-text px-3 py-2 rounded text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
                      />
                      <button
                        onClick=${() => handleCreateTrigger(a.id)}
                        class="sm:col-span-2 px-3 py-2 rounded text-sm bg-wa-accent text-white hover:bg-wa-accentDark"
                      >
                        Adicionar Gatilho
                      </button>
                    </div>
                    <div class="mt-2 divide-y divide-wa-border bg-white rounded border border-wa-border">
                      ${getTriggersForAgent(a.id).length === 0 ? html`
                        <div class="px-2 py-2 text-xs text-wa-secondary">Nenhum gatilho neste agente.</div>
                      ` : getTriggersForAgent(a.id).map((t) => html`
                        <div class="px-2 py-2 flex items-center justify-between gap-2">
                          <div>
                            <div class="text-xs font-medium text-wa-text">${t.keyword}</div>
                            <div class="text-xs text-wa-secondary">${getTriggerModeLabel(t.match_mode)} (prio ${t.priority})</div>
                          </div>
                          <div class="flex gap-1">
                            <button
                              onClick=${() => handleToggleTrigger(t)}
                              class="px-2 py-1 rounded text-xs ${t.active ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-600'}"
                            >
                              ${t.active ? 'Ativo' : 'Inativo'}
                            </button>
                            <button
                              onClick=${() => handleDeleteTrigger(t.id)}
                              class="px-2 py-1 rounded text-xs bg-red-100 text-red-700"
                            >
                              Remover
                            </button>
                          </div>
                        </div>
                      `)}
                    </div>
                  </div>
                ` : null}
              </div>
            `)}
          </div>
        </div>
      <//>

      <!-- Save Button (sticky) -->
      <div class="sticky bottom-0 z-10 bg-wa-panel pt-2 pb-1">
        <button
          onClick=${handleSave}
          disabled=${saving}
          class="w-full py-2.5 ${saveSuccess ? 'bg-green-600' : 'bg-wa-teal hover:bg-wa-tealDark'} disabled:opacity-50 text-white font-medium rounded-lg transition-colors shadow-sm"
        >
          ${saving ? 'Salvando...' : saveSuccess ? '\u2713 Salvo!' : 'Salvar Configurações'}
        </button>
      </div>
    </div>
  `;
}
