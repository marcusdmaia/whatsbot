import { h } from 'preact';
import { useEffect, useMemo, useState } from 'preact/hooks';
import htm from 'htm';
import {
  createTag,
  getAgents,
  getContacts,
  getStageCampaigns,
  getTags,
  sendMessage,
  createStageCampaign,
  runStageCampaign,
  cancelStageCampaign,
  deleteStageCampaign,
  setContactScope,
  sendAttachment,
  updateContactTags,
  deleteContact,
} from '../services/api.js';

const html = htm.bind(h);

const PIPELINE_BASE_STAGES = [
  { key: 'novo_lead', label: 'Novo Lead', color: '#F08B32' },
  { key: 'aguardando_resposta', label: 'Aguardando Resposta', color: '#3E7A68' },
  { key: 'interessado', label: 'Interessado', color: '#E6A23C' },
  { key: 'negociacao', label: 'Negociacao', color: '#D97723' },
  { key: 'cliente', label: 'Cliente', color: '#315F52' },
  { key: 'sem_interesse', label: 'Sem Interesse', color: '#6B7280' },
];

const REENGAJAMENTO_STAGES = [
  { key: 'este_mes', label: 'Este Mês', color: '#10B981' },
  { key: 'dois_meses', label: '2 Meses', color: '#F59E0B' },
  { key: 'tres_meses', label: '3 Meses', color: '#EF4444' },
  { key: 'seis_meses', label: '6+ Meses', color: '#8B5CF6' },
];

const PIPELINE_SCOPES = [
  { key: 'clube', label: 'ShapeHouse Clube', accent: '#3E7A68' },
  { key: 'reset', label: 'Protocolo Reset', accent: '#F08B32' },
  { key: 'reengajamento', label: 'Reengajamento', accent: '#9333EA' },
];

const PIPELINE_TAG_SET = new Set(
  PIPELINE_SCOPES
    .filter((s) => s.key !== 'reengajamento')
    .flatMap((scope) => PIPELINE_BASE_STAGES.map((stage) => `${scope.key}_${stage.key}`))
    .concat(REENGAJAMENTO_STAGES.map((stage) => `reengajamento_${stage.key}`))
);

function stageTag(scope, baseKey) {
  return `${scope}_${baseKey}`;
}

function normalizeTagsForStage(tags, scope, stageKey) {
  const safe = Array.isArray(tags) ? tags : [];
  const others = safe.filter((t) => !PIPELINE_TAG_SET.has(t));
  return [...others, stageTag(scope, stageKey)];
}

function getStageTag(tags, scope) {
  if (!Array.isArray(tags)) return null;
  if (scope === 'reengajamento') {
    for (const s of REENGAJAMENTO_STAGES) {
      const tag = `reengajamento_${s.key}`;
      if (tags.includes(tag)) return tag;
    }
    return null;
  }
  for (const s of PIPELINE_BASE_STAGES) {
    const tag = stageTag(scope, s.key);
    if (tags.includes(tag)) return tag;
    if (scope === 'clube' && tags.includes(s.key)) return s.key;
  }
  return null;
}

function normalizeStageTagForScope(tag, scope) {
  if (!tag) return stageTag(scope, 'novo_lead');
  if (String(tag).startsWith(`${scope}_`)) return tag;
  if (scope === 'clube' && PIPELINE_BASE_STAGES.some((s) => s.key === tag)) {
    return stageTag(scope, tag);
  }
  return tag;
}

function getContactScope(contact) {
  const explicit = (contact?.product_scope || '').toLowerCase();
  if (explicit === 'clube' || explicit === 'reset' || explicit === 'reengajamento') return explicit;
  if (Array.isArray(contact?.tags)) {
    for (const scope of PIPELINE_SCOPES) {
      if (contact.tags.some((t) => String(t).startsWith(`${scope.key}_`))) return scope.key;
    }
  }
  return 'clube';
}

function calculateInactivityDays(lastMessageTs) {
  if (!lastMessageTs || lastMessageTs <= 0) return Infinity;
  const now = Math.floor(Date.now() / 1000);
  return (now - lastMessageTs) / 86400;
}

function getReengajamentoStage(lastMessageTs) {
  const days = calculateInactivityDays(lastMessageTs);
  if (days <= 30) return 'reengajamento_este_mes';
  if (days <= 60) return 'reengajamento_dois_meses';
  if (days <= 90) return 'reengajamento_tres_meses';
  return 'reengajamento_seis_meses';
}

function getScopeInfo(scope) {
  return PIPELINE_SCOPES.find((s) => s.key === scope) || PIPELINE_SCOPES[0];
}

function leadName(c) {
  return (c.name || '').replace(/^~/, '').trim() || c.phone;
}

function formatLastTs(ts) {
  if (!ts) return '-';
  return new Date(ts * 1000).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatDateTime(ts) {
  if (!ts) return '-';
  return new Date(ts * 1000).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function localDateTimeValue(date = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

async function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function KanbanBoard({ onNotify }) {
  const [contacts, setContacts] = useState([]);
  const [agents, setAgents] = useState([]);
  const [campaigns, setCampaigns] = useState([]);
  const [currentScope, setCurrentScope] = useState('clube');
  const [loading, setLoading] = useState(true);
  const [movingPhone, setMovingPhone] = useState('');
  const [dragPhone, setDragPhone] = useState('');
  const [sending, setSending] = useState(false);
  const [followupScope, setFollowupScope] = useState('clube');
  const [followupStage, setFollowupStage] = useState('');
  const [followupDaysInStage, setFollowupDaysInStage] = useState('3');
  const [followupSendMode, setFollowupSendMode] = useState('single');
  const [followupAgentId, setFollowupAgentId] = useState('');
  const [followupText, setFollowupText] = useState('Oi {nome}, passando para te ajudar a avancar no atendimento. Posso te chamar agora?');
  const [followupFile, setFollowupFile] = useState(null);
  const [followupFileKey, setFollowupFileKey] = useState(0);
  const [followupBatchSize, setFollowupBatchSize] = useState(5);
  const [followupPauseSeconds, setFollowupPauseSeconds] = useState(60);
  const [followupMaxBatches, setFollowupMaxBatches] = useState(0);
  const [sendingResult, setSendingResult] = useState('');
  const [showNewLeadModal, setShowNewLeadModal] = useState(false);
  const [newLeadPhone, setNewLeadPhone] = useState('');
  const [newLeadName, setNewLeadName] = useState('');
  const [newLeadScope, setNewLeadScope] = useState('clube');
  const [newLeadStage, setNewLeadStage] = useState('novo_lead');
  const [newLeadSaving, setNewLeadSaving] = useState(false);

  const [campaignName, setCampaignName] = useState('');
  const [campaignScope, setCampaignScope] = useState('clube');
  const [campaignStage, setCampaignStage] = useState('novo_lead');
  const [campaignSendMode, setCampaignSendMode] = useState('single');
  const [campaignAgentId, setCampaignAgentId] = useState('');
  const [campaignMessage, setCampaignMessage] = useState('');
  const [campaignScheduleAt, setCampaignScheduleAt] = useState('');
  const [campaignBatchSize, setCampaignBatchSize] = useState(2);
  const [campaignPauseSeconds, setCampaignPauseSeconds] = useState(40);
  const [campaignMaxBatches, setCampaignMaxBatches] = useState(1);
  const [campaignFile, setCampaignFile] = useState(null);
  const [campaignFileKey, setCampaignFileKey] = useState(0);
  const [campaignSaving, setCampaignSaving] = useState(false);
  const currentScopeInfo = getScopeInfo(currentScope);
  const currentStages = useMemo(() => {
    if (currentScope === 'reengajamento') {
      return REENGAJAMENTO_STAGES.map((stage) => ({
        ...stage,
        tag: `reengajamento_${stage.key}`,
      }));
    }
    return PIPELINE_BASE_STAGES.map((stage) => ({
      ...stage,
      tag: stageTag(currentScope, stage.key),
    }));
  }, [currentScope]);

  async function ensurePipelineTags() {
    const tagsRes = await getTags();
    const current = tagsRes.ok ? (tagsRes.data || {}) : {};
    // Tags para clube e reset
    for (const scope of PIPELINE_SCOPES) {
      if (scope.key === 'reengajamento') continue;
      for (const stage of PIPELINE_BASE_STAGES) {
        const tag = stageTag(scope.key, stage.key);
        if (current[tag]) continue;
        await createTag(tag, stage.color);
      }
    }
    // Tags para reengajamento
    for (const stage of REENGAJAMENTO_STAGES) {
      const tag = `reengajamento_${stage.key}`;
      if (current[tag]) continue;
      await createTag(tag, stage.color);
    }
  }

  async function loadData() {
    setLoading(true);
    try {
      await ensurePipelineTags();
      const [contactsRes, agentsRes, campaignsRes] = await Promise.all([
        getContacts('', false),
        getAgents(),
        getStageCampaigns(100),
      ]);
      if (contactsRes.ok) {
        setContacts(contactsRes.data || []);
      } else {
        onNotify?.(contactsRes.error || 'Falha ao carregar leads do Kanban.');
      }
      if (agentsRes.ok) {
        setAgents(agentsRes.data || []);
      } else {
        onNotify?.(agentsRes.error || 'Falha ao carregar agentes.');
      }
      if (campaignsRes.ok) {
        setCampaigns(campaignsRes.data || []);
      } else {
        onNotify?.(campaignsRes.error || 'Falha ao carregar campanhas.');
      }
    } catch (e) {
      onNotify?.('Erro ao carregar Kanban.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  const contactsByStage = useMemo(() => {
    const stages = currentScope === 'reengajamento'
      ? REENGAJAMENTO_STAGES.map((s) => ({ ...s, tag: `reengajamento_${s.key}` }))
      : PIPELINE_BASE_STAGES.map((s) => ({ ...s, tag: `${currentScope}_${s.key}` }));
    
    const map = {};
    for (const stage of stages) {
      map[stage.tag] = [];
    }
    
    for (const c of contacts) {
      if (currentScope === 'reengajamento') {
        const explicit = (c?.product_scope || '').toLowerCase();
        const reengTag = c.tags?.find((t) => t.startsWith('reengajamento_'));
        
        let stageTag;
        if (reengTag) {
          stageTag = reengTag;
        } else if (explicit === 'reengajamento') {
          stageTag = getReengajamentoStage(c.last_message_ts || 0);
        } else if (c.tags?.some((t) => t.endsWith('_cliente'))) {
          stageTag = getReengajamentoStage(c.last_message_ts || 0);
        } else {
          continue;
        }
        if (map[stageTag]) map[stageTag].push(c);
      } else {
        if (getContactScope(c) !== currentScope) continue;
        const selectedStageTag = normalizeStageTagForScope(
          getStageTag(c.tags, currentScope),
          currentScope,
        );
        if (map[selectedStageTag]) map[selectedStageTag].push(c);
      }
    }
    
    for (const stage of stages) {
      map[stage.tag].sort((a, b) => (b.last_message_ts || 0) - (a.last_message_ts || 0));
    }
    return map;
  }, [contacts, currentScope]);

  const followupTargets = useMemo(() => {
    const days = parseInt(followupDaysInStage, 10) || 3;
    const now = Math.floor(Date.now() / 1000);
    const minTs = now - (days * 86400);
    return contacts.filter((c) => {
      // Filtrar pelo escopo selecionado no follow-up
      if (getContactScope(c) !== followupScope) return false;
      
      // Se for reengajamento, mostrar apenas clientes
      if (followupScope === 'reengajamento') {
        const isCliente = c.tags?.some((t) => t.endsWith('_cliente'));
        if (!isCliente) return false;
        const explicit = (c?.product_scope || '').toLowerCase();
        if (explicit === 'reengajamento') return false;
        // Filtrar por dias na etapa (última mensagem)
        return (c.last_message_ts || 0) >= minTs;
      }
      
      // Para clube/reset: lógica normal com filtro de estágio
      const selectedStageTag = normalizeStageTagForScope(getStageTag(c.tags, followupScope), followupScope);
      if (selectedStageTag === stageTag(followupScope, 'cliente')) return false;
      if (followupStage && selectedStageTag !== stageTag(followupScope, followupStage)) return false;
      // Filtrar por dias na etapa (última mensagem)
      return (c.last_message_ts || 0) >= minTs;
    });
  }, [contacts, followupScope, followupStage, followupDaysInStage]);

  const currentCampaigns = useMemo(
    () => campaigns.filter((c) => {
      const stage = String(c.stage_tag || '');
      if (currentScope === 'reengajamento') {
        return stage.startsWith('reengajamento_');
      }
      return stage.startsWith(`${currentScope}_`) || (currentScope === 'clube' && PIPELINE_BASE_STAGES.some((s) => s.key === stage));
    }),
    [campaigns, currentScope],
  );

  const summaryStats = useMemo(() => {
    const activeCampaigns = currentCampaigns.filter((c) => ['scheduled', 'running'].includes((c.status || '').toLowerCase())).length;
    
    if (currentScope === 'reengajamento') {
      const total = Object.values(contactsByStage).reduce((sum, arr) => sum + arr.length, 0);
      const este_mes = contactsByStage['reengajamento_este_mes']?.length || 0;
      const inativo = total - este_mes;
      return [
        { label: 'Total de clientes', value: total, hint: 'Clientes inativos' },
        { label: 'Ativo este mês', value: este_mes, hint: 'Menos críticos' },
        { label: 'Reengajamento urgente', value: inativo, hint: '2+ meses inativo' },
        { label: 'Campanhas ativas', value: activeCampaigns, hint: 'Agendadas ou rodando' },
      ];
    }
    
    const customers = contactsByStage[stageTag(currentScope, 'cliente')]?.length || 0;
    const currentContacts = contacts.filter((c) => getContactScope(c) === currentScope);
    const inProgress = currentContacts.length - customers;
    const waiting = contactsByStage[stageTag(currentScope, 'aguardando_resposta')]?.length || 0;
    return [
      { label: 'Leads totais', value: currentContacts.length, hint: currentScopeInfo.label },
      { label: 'Em andamento', value: inProgress, hint: 'Ativos no funil' },
      { label: 'Aguardando resposta', value: waiting, hint: 'Sinal de follow-up' },
      { label: 'Campanhas ativas', value: activeCampaigns, hint: 'Agendadas ou rodando' },
    ];
  }, [currentCampaigns, contacts, contactsByStage, currentScope, currentScopeInfo.label]);

  async function moveContactToStage(contact, stageKey) {
    if (!contact || !contact.phone) return;
    if (movingPhone) return;
    setMovingPhone(contact.phone);
    try {
      // Garantir que o scope do contato seja o kanban atual
      const currentContactScope = getContactScope(contact);
      if (currentContactScope !== currentScope) {
        await setContactScope(contact.phone, currentScope);
      }
      
      const nextTags = normalizeTagsForStage(contact.tags, currentScope, stageKey);
      const res = await updateContactTags(contact.phone, nextTags);
      if (!res.ok) {
        onNotify?.(res.error || 'Falha ao mover lead.');
        return;
      }
      setContacts((prev) => prev.map((c) => (
        c.phone === contact.phone ? { ...c, tags: nextTags, product_scope: currentScope } : c
      )));
      const stage = currentScope === 'reengajamento'
        ? REENGAJAMENTO_STAGES.find((s) => s.key === stageKey)
        : PIPELINE_BASE_STAGES.find((s) => s.key === stageKey);
      onNotify?.(`Lead movido para: ${stage?.label || stageKey}`);
    } catch (e) {
      onNotify?.('Erro ao mover lead.');
    } finally {
      setMovingPhone('');
    }
  }

  async function moveContactScope(contact, scope) {
    if (!contact || !contact.phone) return;
    if (movingPhone) return;
    setMovingPhone(contact.phone);
    try {
      const res = await setContactScope(contact.phone, scope);
      if (!res.ok) {
        onNotify?.(res.error || 'Falha ao alterar produto.');
        return;
      }
      const nextScope = res.data?.scope || scope || 'clube';
      setContacts((prev) => prev.map((c) => (
        c.phone === contact.phone ? { ...c, product_scope: nextScope, tags: res.data?.tags || c.tags } : c
      )));
      onNotify?.(`Produto alterado para ${nextScope}.`);
    } catch (e) {
      onNotify?.('Erro ao alterar produto.');
    } finally {
      setMovingPhone('');
    }
  }

  async function handleCreateCampaign() {
    const name = campaignName.trim();
    const scopeKey = campaignScope.trim();
    const stageKey = campaignStage.trim();
    if (!name) {
      onNotify?.('Informe o nome da campanha.');
      return;
    }
    if (!scopeKey) {
      onNotify?.('Escolha o pipeline da campanha.');
      return;
    }
    if (!stageKey) {
      onNotify?.('Escolha o estagio da campanha.');
      return;
    }
    const campaignAgentValue = campaignSendMode === 'agent' ? campaignAgentId : '';
    if (campaignSendMode === 'agent' && !campaignAgentValue) {
      onNotify?.('Escolha o agente da campanha.');
      return;
    }
    setCampaignSaving(true);
    try {
      const res = await createStageCampaign({
        name,
        stage_tag: stageTag(campaignScope, stageKey),
        agent_id: campaignAgentValue,
        message: campaignMessage,
        scheduled_at: campaignScheduleAt,
        batch_size: campaignBatchSize,
        pause_seconds: campaignPauseSeconds,
        max_batches: campaignMaxBatches,
        file: campaignFile,
      });
      if (!res.ok) {
        onNotify?.(res.error || 'Falha ao criar campanha.');
        return;
      }
      onNotify?.('Campanha criada.');
      setCampaignName('');
      setCampaignScope('clube');
      setCampaignStage('novo_lead');
      setCampaignSendMode('single');
      setCampaignAgentId('');
      setCampaignMessage('');
      setCampaignScheduleAt('');
      setCampaignBatchSize(2);
      setCampaignPauseSeconds(40);
      setCampaignMaxBatches(1);
      setCampaignFile(null);
      setCampaignFileKey((k) => k + 1);
      await loadData();
    } catch (e) {
      onNotify?.('Erro ao criar campanha.');
    } finally {
      setCampaignSaving(false);
    }
  }

  async function handleRunCampaign(campaignId) {
    try {
      const res = await runStageCampaign(campaignId);
      if (!res.ok) {
        onNotify?.(res.error || 'Falha ao executar campanha.');
        return;
      }
      onNotify?.('Campanha executada.');
      await loadData();
    } catch (e) {
      onNotify?.('Erro ao executar campanha.');
    }
  }

  async function handleCancelCampaign(campaignId) {
    try {
      const res = await cancelStageCampaign(campaignId);
      if (!res.ok) {
        onNotify?.(res.error || 'Falha ao cancelar campanha.');
        return;
      }
      onNotify?.('Campanha cancelada.');
      await loadData();
    } catch (e) {
      onNotify?.('Erro ao cancelar campanha.');
    }
  }

  async function handleDeleteCampaign(campaignId) {
    if (!confirm('Remover esta campanha?')) return;
    try {
      const res = await deleteStageCampaign(campaignId);
      if (!res.ok) {
        onNotify?.(res.error || 'Falha ao remover campanha.');
        return;
      }
      onNotify?.('Campanha removida.');
      await loadData();
    } catch (e) {
      onNotify?.('Erro ao remover campanha.');
    }
  }

  async function sendFollowupBatch() {
    const msgTemplate = (followupText || '').trim();
    if (!msgTemplate) {
      onNotify?.('Digite a mensagem do follow-up.');
      return;
    }
    const followupAgentValue = followupSendMode === 'agent' ? followupAgentId : '';
    if (followupSendMode === 'agent' && !followupAgentValue) {
      onNotify?.('Escolha o agente do follow-up.');
      return;
    }
    if (followupTargets.length === 0) {
      onNotify?.('Nenhum lead encontrado para este filtro.');
      return;
    }
    setSending(true);
    setSendingResult('');
    let okCount = 0;
    let failCount = 0;
    
    // Rate limiting: dividir em lotes
    const batchSize = followupBatchSize || 5;
    const pauseSecs = followupPauseSeconds || 60;
    const maxBatches = followupMaxBatches || 0; // 0 = ilimitado
    const batches = [];
    for (let i = 0; i < followupTargets.length; i += batchSize) {
      batches.push(followupTargets.slice(i, i + batchSize));
    }
    const batchesToSend = maxBatches > 0 ? batches.slice(0, maxBatches) : batches;
    
    for (let batchIdx = 0; batchIdx < batchesToSend.length; batchIdx++) {
      const batch = batchesToSend[batchIdx];
      for (const c of batch) {
        const msg = msgTemplate.replaceAll('{nome}', (c.name || '').replace(/^~/, '').trim() || 'cliente');
        try {
          const res = followupFile
            ? await sendAttachment(c.phone, followupFile, {
                caption: msg,
                agent_id: followupAgentValue || '',
              })
            : await sendMessage(c.phone, msg, followupAgentValue ? { agent_id: followupAgentValue } : {});
          if (res.ok) okCount += 1;
          else failCount += 1;
        } catch {
          failCount += 1;
        }
        // Pequena pausa entre mensagens individuais
        await sleep(2000);
      }
      // Pausa entre lotes
      if (batchIdx < batchesToSend.length - 1 && pauseSecs > 0) {
        await sleep(pauseSecs * 1000);
      }
    }
    
    const txt = `Follow-up finalizado: ${okCount} enviados, ${failCount} falhas.`;
    setSendingResult(txt);
    onNotify?.(txt);
    setFollowupFile(null);
    setFollowupFileKey((k) => k + 1);
    setSending(false);
  }

  async function handleAddNewLead() {
    const phone = newLeadPhone.replace(/\D/g, '');
    if (!phone || phone.length < 10) {
      onNotify?.('Informe um telefone válido com DDD.');
      return;
    }
    const name = newLeadName.trim();
    const scope = newLeadScope.trim();
    setNewLeadSaving(true);
    try {
      // Criar contato via API de check-phone
      const checkRes = await fetch('/api/contacts/check-phone', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phone }),
      });
      const checkData = await checkRes.json();
      if (!checkData.ok) {
        onNotify?.(checkData.error || 'Erro ao verificar telefone.');
        return;
      }
      const canonicalPhone = checkData.data?.phone || phone;
      
      if (name) {
        await fetch(`/api/contacts/${encodeURIComponent(canonicalPhone)}/info`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name }),
        });
      }
      
      const stageTag = scope === 'reengajamento' ? `reengajamento_${newLeadStage}` : `${scope}_${newLeadStage}`;
      await updateContactTags(canonicalPhone, [stageTag]);
      await setContactScope(canonicalPhone, scope);
      
      onNotify?.(`Lead ${name || canonicalPhone} adicionado ao kanban ${scope}!`);
      setShowNewLeadModal(false);
      setNewLeadPhone('');
      setNewLeadName('');
      setNewLeadScope('clube');
      setNewLeadStage('novo_lead');
      await loadData();
    } catch (e) {
      onNotify?.('Erro ao adicionar lead.');
    } finally {
      setNewLeadSaving(false);
    }
  }

  return html`
    <div class="flex flex-col gap-5 text-wa-text">
      <div class="overflow-hidden rounded-[28px] border border-wa-border bg-[linear-gradient(180deg,rgba(255,255,255,0.98)_0%,rgba(240,242,245,0.94)_100%)] shadow-[0_24px_70px_-48px_rgba(17,27,33,0.62)]">
        <div class="px-6 py-5 border-b border-wa-border/70 bg-white/75 backdrop-blur-sm">
          <div class="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-4">
            <div>
              <div class="text-[11px] uppercase tracking-[0.28em] text-wa-secondary">Pipeline comercial</div>
              <h2 class="text-2xl lg:text-[28px] font-semibold text-wa-text mt-1">Kanban de Leads</h2>
              <p class="mt-2 max-w-3xl text-sm text-wa-secondary">
                Acompanhe cada etapa do funil do produto selecionado, arraste manualmente entre fases e mantenha campanhas sempre sob controle.
              </p>
            </div>
            <div class="flex flex-wrap gap-2">
              <button
                onClick=${() => setShowNewLeadModal(true)}
                class="px-3 py-2 rounded-full border border-wa-border bg-white text-sm text-wa-text hover:bg-wa-hover transition-colors"
              >
                + Novo Lead
              </button>
              <button
                onClick=${loadData}
                class="px-3 py-2 rounded-full border border-wa-border bg-white text-sm text-wa-text hover:bg-wa-hover transition-colors"
              >
                Atualizar
              </button>
              <button
                onClick=${sendFollowupBatch}
                disabled=${sending}
                class="px-4 py-2 rounded-full bg-wa-accent hover:bg-wa-accentDark disabled:opacity-50 text-white text-sm transition-colors"
              >
                ${sending ? 'Enviando...' : 'Disparar follow-up'}
              </button>
            </div>
          </div>

          <div class="mt-4 flex flex-wrap gap-2">
            ${PIPELINE_SCOPES.map((scope) => html`
              <button
                key=${scope.key}
                type="button"
                onClick=${() => setCurrentScope(scope.key)}
                class="px-4 py-2 rounded-full border text-sm transition-colors ${currentScope === scope.key ? 'bg-wa-teal text-white border-wa-teal' : 'bg-white text-wa-text border-wa-border hover:bg-wa-hover'}"
              >
                ${scope.label}
              </button>
            `)}
          </div>

          <div class="mt-5 grid grid-cols-2 lg:grid-cols-4 gap-3">
            ${summaryStats.map((item) => html`
              <div class="rounded-2xl border border-wa-border bg-white px-4 py-3 shadow-sm">
                <div class="text-[11px] uppercase tracking-[0.18em] text-wa-secondary">${item.label}</div>
                <div class="mt-1 text-2xl font-semibold text-wa-text">${item.value}</div>
                <div class="mt-1 text-xs text-wa-secondary">${item.hint}</div>
              </div>
            `)}
          </div>
        </div>

        <div class="p-4 lg:p-5">
          ${loading ? html`
            <div class="min-h-[60vh] flex items-center justify-center text-wa-secondary animate-pulse-slow">
              Carregando Kanban...
            </div>
          ` : html`
            <div class="overflow-x-auto">
              <div class="min-w-[1200px] grid grid-cols-6 gap-3 min-h-[58vh]">
                ${currentStages.map((stage) => html`
                  <div
                    key=${stage.tag}
                    class="rounded-[22px] border border-wa-border bg-white shadow-[0_14px_36px_-30px_rgba(17,27,33,0.55)] flex flex-col min-h-[58vh] overflow-hidden"
                    style=${`box-shadow: inset 0 3px 0 ${stage.color}, 0 14px 36px -30px rgba(17,27,33,0.55);`}
                    onDragOver=${(e) => e.preventDefault()}
                    onDrop=${(e) => {
                      e.preventDefault();
                      const phone = e.dataTransfer.getData('text/plain') || dragPhone;
                      const contact = contacts.find((c) => c.phone === phone);
                      if (contact) moveContactToStage(contact, stage.key);
                      setDragPhone('');
                    }}
                  >
                    <div class="px-4 py-3 border-b border-wa-border/70 bg-gradient-to-b from-white to-wa-panel flex items-center justify-between">
                      <div class="flex items-center gap-3 min-w-0">
                        <span class="w-2.5 h-2.5 rounded-full flex-none" style=${`background: ${stage.color};`}></span>
                        <div class="min-w-0">
                          <div class="text-[13px] font-semibold text-wa-text truncate">${stage.label}</div>
                          <div class="text-[11px] text-wa-secondary uppercase tracking-[0.16em]">Etapa do funil</div>
                        </div>
                      </div>
                      <span class="inline-flex items-center justify-center min-w-[2rem] h-6 px-2 rounded-full text-xs font-medium bg-wa-panel text-wa-text border border-wa-border">
                        ${(contactsByStage[stage.tag] || []).length}
                      </span>
                    </div>
                    <div class="flex-1 overflow-y-auto p-2 space-y-2 bg-wa-panel/40">
                      ${(contactsByStage[stage.tag] || []).length === 0 ? html`
                        <div class="text-xs text-wa-secondary px-3 py-3 border border-dashed border-wa-border rounded-2xl bg-white/80">
                          Sem leads nesta etapa.
                        </div>
                      ` : (contactsByStage[stage.tag] || []).map((c) => {
                        const currentStage = getStageTag(c.tags, currentScope);
                        return html`
                          <div
                            key=${c.phone}
                            draggable=${true}
                            onDragStart=${(e) => {
                              setDragPhone(c.phone);
                              e.dataTransfer.setData('text/plain', c.phone);
                            }}
                            class="rounded-2xl border border-wa-border bg-white p-3 shadow-sm transition-all hover:shadow-md hover:-translate-y-[1px]"
                            style=${`border-left: 4px solid ${stage.color};`}
                          >
                            <div class="flex items-start justify-between gap-2">
                              <div class="min-w-0">
                                <div class="text-sm font-semibold text-wa-text truncate">${leadName(c)}</div>
                                <div class="text-xs text-wa-secondary truncate mt-0.5">${c.phone}</div>
                              </div>
                              <span class="inline-flex items-center rounded-full px-2 py-1 text-[10px] font-medium uppercase tracking-[0.14em] bg-wa-panel text-wa-secondary border border-wa-border">
                                ${stage.label}
                              </span>
                            </div>
                            <div class="text-xs text-wa-secondary mt-2">
                              Última msg: ${formatLastTs(c.last_message_ts)}
                            </div>
                            ${!currentStage ? html`
                              <div class="mt-2 text-[11px] text-amber-700">
                                Sem tag pipeline, tratado como Novo Lead.
                              </div>
                            ` : null}
                            <select
                              value=${stage.key}
                              onChange=${(e) => moveContactToStage(c, e.target.value)}
                              disabled=${movingPhone === c.phone}
                              class="w-full mt-3 bg-wa-panel text-wa-text px-3 py-2 rounded-xl text-xs border border-wa-border focus:border-wa-teal focus:outline-none"
                            >
                              ${(currentScope === 'reengajamento' ? REENGAJAMENTO_STAGES : PIPELINE_BASE_STAGES).map((s) => html`<option key=${s.key} value=${s.key}>${s.label}</option>`)}
                            </select>
                            <select
                              value=${getContactScope(c)}
                              onChange=${(e) => moveContactScope(c, e.target.value)}
                              disabled=${movingPhone === c.phone}
                              class="w-full mt-2 bg-wa-panel text-wa-text px-3 py-2 rounded-xl text-xs border border-wa-border focus:border-wa-teal focus:outline-none"
                            >
                              ${PIPELINE_SCOPES.map((scope) => html`<option key=${scope.key} value=${scope.key}>${scope.label}</option>`)}
                            </select>
                            <button
                              onClick=${async () => {
                                if (confirm(`Excluir lead ${leadName(c)}?`)) {
                                  const res = await deleteContact(c.phone);
                                  if (res.ok) {
                                    setContacts((prev) => prev.filter((cont) => cont.phone !== c.phone));
                                    onNotify?.(`Lead ${leadName(c)} excluído.`);
                                  } else {
                                    onNotify?.(res.error || 'Erro ao excluir lead.');
                                  }
                                }
                              }}
                              class="w-full mt-2 px-3 py-2 rounded-xl text-xs bg-red-50 text-red-700 border border-red-200 hover:bg-red-100 transition-colors"
                            >
                              Excluir
                            </button>
                          </div>
                        `;
                      })}
                    </div>
                  </div>
                `)}
              </div>
            </div>
          `}
        </div>
      </div>

      <div class="grid gap-5 xl:grid-cols-[1.15fr_0.85fr]">
        <div class="rounded-[24px] border border-wa-border bg-white shadow-[0_20px_60px_-48px_rgba(17,27,33,0.55)] p-5">
          <div class="flex items-start justify-between gap-3">
            <div>
              <div class="text-xs uppercase tracking-[0.2em] text-wa-secondary">Campanhas</div>
              <h3 class="text-lg font-semibold text-wa-text mt-1">Campanha por estágio</h3>
              <p class="mt-1 text-sm text-wa-secondary">Crie campanhas com agente dedicado, agenda e anexo.</p>
            </div>
            <span class="text-xs rounded-full bg-wa-panel border border-wa-border px-3 py-1 text-wa-secondary">
              ${currentCampaigns.length} cadastradas
            </span>
          </div>

          <div class="grid grid-cols-1 lg:grid-cols-5 gap-3 mt-4">
            <input
              value=${campaignName}
              onInput=${(e) => setCampaignName(e.target.value)}
              placeholder="Nome da campanha"
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <select
              value=${campaignScope}
              onChange=${(e) => setCampaignScope(e.target.value)}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              ${PIPELINE_SCOPES.map((scope) => html`
                <option key=${scope.key} value=${scope.key}>${scope.label}</option>
              `)}
            </select>
            <select
              value=${campaignStage}
              onChange=${(e) => setCampaignStage(e.target.value)}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              ${(campaignScope === 'reengajamento' ? REENGAJAMENTO_STAGES : PIPELINE_BASE_STAGES).map((stage) => html`
                <option key=${stage.key} value=${stage.key}>${stage.label}</option>
              `)}
            </select>
            <select
              value=${campaignSendMode}
              onChange=${(e) => {
                setCampaignSendMode(e.target.value);
                if (e.target.value !== 'agent') setCampaignAgentId('');
              }}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              <option value="single">Mensagem unica</option>
              <option value="agent">Com agente</option>
            </select>
            <select
              value=${campaignAgentId}
              onChange=${(e) => setCampaignAgentId(e.target.value)}
              disabled=${campaignSendMode !== 'agent'}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              <option value="">Sem agente vinculado</option>
              ${agents.map((agent) => html`
                <option key=${agent.id} value=${agent.id}>${agent.name}</option>
              `)}
            </select>
          </div>

          <textarea
            value=${campaignMessage}
            onInput=${(e) => setCampaignMessage(e.target.value)}
            rows="3"
            placeholder="Mensagem da campanha"
            class="w-full mt-3 bg-wa-panel text-wa-text px-3 py-2.5 rounded-2xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none resize-none"
          ></textarea>

          <div class="grid grid-cols-1 lg:grid-cols-4 gap-3 mt-3">
            <input
              type="datetime-local"
              value=${campaignScheduleAt}
              onInput=${(e) => setCampaignScheduleAt(e.target.value)}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <input
              type="number"
              min="1"
              value=${campaignBatchSize}
              onInput=${(e) => setCampaignBatchSize(parseInt(e.target.value, 10) || 1)}
              placeholder="Mensagens por ciclo"
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <input
              type="number"
              min="0"
              value=${campaignPauseSeconds}
              onInput=${(e) => setCampaignPauseSeconds(parseInt(e.target.value, 10) || 0)}
              placeholder="Pausa entre ciclos"
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
            <input
              type="number"
              min="1"
              value=${campaignMaxBatches}
              onInput=${(e) => setCampaignMaxBatches(parseInt(e.target.value, 10) || 1)}
              placeholder="Quantidade de ciclos"
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            />
          </div>

          <div class="mt-3 flex flex-col lg:flex-row lg:items-center gap-3">
            <input
              key=${campaignFileKey}
              type="file"
              accept="image/*,audio/*,application/pdf"
              onChange=${(e) => setCampaignFile(e.target.files && e.target.files[0] ? e.target.files[0] : null)}
              class="w-full text-sm text-wa-secondary"
            />
            <button
              onClick=${handleCreateCampaign}
              disabled=${campaignSaving}
              class="px-5 py-2.5 rounded-xl bg-wa-accent hover:bg-wa-accentDark disabled:opacity-50 text-white text-sm font-medium transition-colors shadow-sm"
            >
              ${campaignSaving ? 'Salvando...' : 'Salvar campanha'}
            </button>
          </div>
          <div class="mt-2 text-xs text-wa-secondary">
            Deixe a data vazia para executar assim que o worker pegar a campanha. O anexo pode ser imagem, audio ou PDF.
          </div>

          <div class="mt-5 border-t border-wa-border pt-4">
            <div class="flex items-center justify-between gap-3 mb-3">
              <div>
                <div class="text-sm font-semibold text-wa-text">Campanhas agendadas</div>
                <div class="text-xs text-wa-secondary">Histórico e controle de disparos por estágio.</div>
              </div>
            </div>
            <div class="space-y-3">
              ${currentCampaigns.length === 0 ? html`
                <div class="text-sm text-wa-secondary rounded-2xl border border-dashed border-wa-border bg-wa-panel/60 px-4 py-4">
                  Nenhuma campanha cadastrada.
                </div>
              ` : currentCampaigns.map((campaign) => html`
                <div key=${campaign.id} class="rounded-2xl border border-wa-border bg-wa-panel/60 p-4">
                  <div class="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
                    <div class="min-w-0">
                      <div class="flex items-center gap-2 flex-wrap">
                        <div class="font-semibold text-wa-text">${campaign.name}</div>
                        <span class="text-[10px] uppercase tracking-[0.16em] px-2 py-1 rounded-full bg-white border border-wa-border text-wa-secondary">
                          ${campaign.status}
                        </span>
                      </div>
                      <div class="text-xs text-wa-secondary mt-2">
                        Estágio ${campaign.stage_tag} · Agente ${campaign.agent_name || '-'} · Agendado ${formatDateTime(campaign.scheduled_at)}
                      </div>
                      <div class="text-xs text-wa-secondary mt-1">
                        Lote ${campaign.batch_size} · Pausa ${campaign.pause_seconds}s · Ciclos ${campaign.max_batches} · Alvo ${campaign.target_count || 0}
                      </div>
                      ${campaign.attachment_kind !== 'none' ? html`
                        <div class="text-xs text-wa-secondary mt-1">
                          Anexo ${campaign.attachment_kind}${campaign.attachment_filename ? ` · ${campaign.attachment_filename}` : ''}
                          ${campaign.attachment_public_path ? html`
                            <a class="ml-2 text-wa-teal underline" href=${campaign.attachment_public_path} target="_blank" rel="noreferrer">abrir</a>
                          ` : null}
                        </div>
                      ` : null}
                      ${campaign.last_error ? html`<div class="text-xs text-red-600 mt-2">${campaign.last_error}</div>` : null}
                      <div class="text-xs text-wa-secondary mt-2">
                        Enviadas ${campaign.sent_count || 0} · Falhas ${campaign.failed_count || 0} · Processadas ${campaign.processed_count || 0}
                      </div>
                    </div>
                    <div class="flex flex-wrap gap-2">
                      <button
                        onClick=${() => handleRunCampaign(campaign.id)}
                        class="px-3 py-2 rounded-xl text-sm bg-white border border-wa-border text-wa-text hover:bg-wa-hover transition-colors"
                      >
                        Executar
                      </button>
                      <button
                        onClick=${() => handleCancelCampaign(campaign.id)}
                        class="px-3 py-2 rounded-xl text-sm bg-amber-100 text-amber-800 hover:bg-amber-200 transition-colors"
                      >
                        Cancelar
                      </button>
                      <button
                        onClick=${() => handleDeleteCampaign(campaign.id)}
                        class="px-3 py-2 rounded-xl text-sm bg-red-100 text-red-700 hover:bg-red-200 transition-colors"
                      >
                        Remover
                      </button>
                    </div>
                  </div>
                </div>
              `)}
            </div>
          </div>
        </div>

        <div class="rounded-[24px] border border-wa-border bg-white shadow-[0_20px_60px_-48px_rgba(17,27,33,0.55)] p-5">
          <div class="flex items-start justify-between gap-3">
            <div>
              <div class="text-xs uppercase tracking-[0.2em] text-wa-secondary">Follow-up</div>
              <h3 class="text-lg font-semibold text-wa-text mt-1">Disparo por etapa</h3>
              <p class="mt-1 text-sm text-wa-secondary">Filtre por estágio, janela de tempo e envie com ritmo controlado.</p>
            </div>
            <span class="text-xs rounded-full bg-wa-panel border border-wa-border px-3 py-1 text-wa-secondary">
              ${followupTargets.length} leads
            </span>
          </div>

          <div class="grid grid-cols-1 gap-3 mt-4">
            <!-- Seletor de Kanban (escopo) -->
            <select
              value=${followupScope}
              onChange=${(e) => {
                setFollowupScope(e.target.value);
                setFollowupStage('');
              }}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              ${PIPELINE_SCOPES.map((scope) => html`
                <option key=${scope.key} value=${scope.key}>${scope.label}</option>
              `)}
            </select>
            <!-- Seletor de estágio (muda conforme o kanban) -->
            <select
              value=${followupStage}
              onChange=${(e) => setFollowupStage(e.target.value)}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              <option value="">Todas as etapas</option>
              ${(followupScope === 'reengajamento' ? REENGAJAMENTO_STAGES : PIPELINE_BASE_STAGES.filter((s) => s.key !== 'cliente')).map((s) => html`
                <option key=${s.key} value=${s.key}>${s.label}</option>
              `)}
            </select>
            <!-- Dias na etapa -->
            <select
              value=${followupDaysInStage}
              onChange=${(e) => setFollowupDaysInStage(e.target.value)}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              <option value="1">Último 1 dia</option>
              <option value="3">Últimos 3 dias</option>
              <option value="7">Últimos 7 dias</option>
              <option value="15">Últimos 15 dias</option>
              <option value="30">Últimos 30 dias</option>
            </select>
            <!-- Modo de envio -->
            <select
              value=${followupSendMode}
              onChange=${(e) => {
                setFollowupSendMode(e.target.value);
                if (e.target.value !== 'agent') setFollowupAgentId('');
              }}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              <option value="single">Mensagem unica</option>
              <option value="agent">Com agente</option>
            </select>
            <select
              value=${followupAgentId}
              onChange=${(e) => setFollowupAgentId(e.target.value)}
              disabled=${followupSendMode !== 'agent'}
              class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
            >
              <option value="">Agente do follow-up</option>
              ${agents.map((agent) => html`
                <option key=${agent.id} value=${agent.id}>${agent.name}</option>
              `)}
            </select>
          </div>

          <!-- Rate limiting: X mensagens a cada Y minutos -->
          <div class="grid grid-cols-3 gap-3 mt-3">
            <div>
              <label class="text-[11px] text-wa-secondary block mb-1">Msgs por lote</label>
              <input
                type="number"
                min="1"
                value=${followupBatchSize}
                onInput=${(e) => setFollowupBatchSize(parseInt(e.target.value, 10) || 1)}
                class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
            </div>
            <div>
              <label class="text-[11px] text-wa-secondary block mb-1">Pausa entre lotes (s)</label>
              <input
                type="number"
                min="0"
                value=${followupPauseSeconds}
                onInput=${(e) => setFollowupPauseSeconds(parseInt(e.target.value, 10) || 0)}
                class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
            </div>
            <div>
              <label class="text-[11px] text-wa-secondary block mb-1">Máx. lotes (0=ilimitado)</label>
              <input
                type="number"
                min="0"
                value=${followupMaxBatches}
                onInput=${(e) => setFollowupMaxBatches(parseInt(e.target.value, 10) || 0)}
                class="w-full bg-wa-panel text-wa-text px-3 py-2 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
            </div>
          </div>

          <textarea
            value=${followupText}
            onInput=${(e) => setFollowupText(e.target.value)}
            rows="5"
            class="w-full mt-3 bg-wa-panel text-wa-text px-3 py-3 rounded-2xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none resize-none"
          ></textarea>
          <div class="mt-2 text-xs text-wa-secondary">
            Use <span class="font-mono">{nome}</span> para personalizar a mensagem.
          </div>
          <input
            key=${followupFileKey}
            type="file"
            accept="image/*,audio/*,application/pdf"
            onChange=${(e) => setFollowupFile(e.target.files && e.target.files[0] ? e.target.files[0] : null)}
            class="w-full mt-3 text-sm text-wa-secondary"
          />

          <button
            onClick=${sendFollowupBatch}
            disabled=${sending}
            class="w-full mt-4 px-4 py-2.5 rounded-xl bg-wa-accent hover:bg-wa-accentDark disabled:opacity-50 text-white text-sm font-medium transition-colors shadow-sm"
          >
            ${sending ? 'Enviando...' : 'Enviar Follow-up'}
          </button>

          ${sendingResult ? html`
            <div class="mt-3 text-xs text-wa-secondary rounded-2xl border border-wa-border bg-wa-panel/60 px-4 py-3">
              ${sendingResult}
            </div>
          ` : null}
        </div>
      </div>
    </div>

    <!-- Modal: Novo Lead -->
    ${showNewLeadModal ? html`
      <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick=${(e) => { if (e.target === e.currentTarget) setShowNewLeadModal(false); }}>
        <div class="bg-white rounded-[24px] shadow-xl w-full max-w-md mx-4 p-6">
          <div class="flex items-center justify-between mb-4">
            <h3 class="text-lg font-semibold text-wa-text">Novo Lead</h3>
            <button onClick=${() => setShowNewLeadModal(false)} class="text-wa-secondary hover:text-wa-text text-xl">&times;</button>
          </div>
          <div class="space-y-3">
            <div>
              <label class="text-[12px] text-wa-secondary block mb-1">Telefone (com DDD)</label>
              <input
                type="text"
                value=${newLeadPhone}
                onInput=${(e) => setNewLeadPhone(e.target.value)}
                placeholder="Ex: 11999999999"
                class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
            </div>
            <div>
              <label class="text-[12px] text-wa-secondary block mb-1">Nome (opcional)</label>
              <input
                type="text"
                value=${newLeadName}
                onInput=${(e) => setNewLeadName(e.target.value)}
                placeholder="Nome do contato"
                class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              />
            </div>
            <div>
              <label class="text-[12px] text-wa-secondary block mb-1">Kanban</label>
              <select
                value=${newLeadScope}
                onChange=${(e) => {
                  setNewLeadScope(e.target.value);
                  setNewLeadStage(e.target.value === 'reengajamento' ? 'seis_meses' : 'novo_lead');
                }}
                class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              >
                ${PIPELINE_SCOPES.map((s) => html`
                  <option key=${s.key} value=${s.key}>${s.label}</option>
                `)}
              </select>
            </div>
            <div>
              <label class="text-[12px] text-wa-secondary block mb-1">Estágio inicial</label>
              <select
                value=${newLeadStage}
                onChange=${(e) => setNewLeadStage(e.target.value)}
                class="w-full bg-wa-panel text-wa-text px-3 py-2.5 rounded-xl text-sm border border-wa-border focus:border-wa-teal focus:outline-none"
              >
                ${(newLeadScope === 'reengajamento' ? REENGAJAMENTO_STAGES : PIPELINE_BASE_STAGES).map((s) => html`
                  <option key=${s.key} value=${s.key}>${s.label}</option>
                `)}
              </select>
            </div>
          </div>
          <div class="flex gap-3 mt-6">
            <button
              onClick=${() => setShowNewLeadModal(false)}
              class="flex-1 px-4 py-2.5 rounded-xl border border-wa-border text-wa-text text-sm hover:bg-wa-hover transition-colors"
            >
              Cancelar
            </button>
            <button
              onClick=${handleAddNewLead}
              disabled=${newLeadSaving}
              class="flex-1 px-4 py-2.5 rounded-xl bg-wa-accent hover:bg-wa-accentDark disabled:opacity-50 text-white text-sm font-medium transition-colors"
            >
              ${newLeadSaving ? 'Adicionando...' : 'Adicionar'}
            </button>
          </div>
        </div>
      </div>
    ` : null}
  `;
}
