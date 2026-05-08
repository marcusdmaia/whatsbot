/**
 * REST API client for WhatsBot backend.
 */

const BASE = '';

function _getToken() {
  return localStorage.getItem('whatsbot_token') || '';
}

function _authHeaders(headers = {}) {
  const token = _getToken();
  if (token) headers['Authorization'] = `Bearer ${token}`;
  return headers;
}

async function request(method, path, body) {
  const opts = {
    method,
    headers: _authHeaders({ 'Content-Type': 'application/json' }),
  };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(`${BASE}${path}`, opts);
  if (res.status === 401) {
    localStorage.removeItem('whatsbot_token');
    window.dispatchEvent(new Event('whatsbot:unauthorized'));
    return { ok: false, error: 'Não autenticado.' };
  }
  return res.json();
}

export async function getConfig() {
  return request('GET', '/api/config');
}

export async function saveConfig(config) {
  return request('PUT', '/api/config', config);
}

export async function testApiKey(apiKey) {
  return request('POST', '/api/config/test-key', { api_key: apiKey });
}

export async function getStatus() {
  return request('GET', '/api/status');
}

export async function reconnect() {
  return request('POST', '/api/whatsapp/reconnect');
}

export async function logout() {
  return request('POST', '/api/whatsapp/logout');
}

export async function fetchQrBlob() {
  const res = await fetch(`${BASE}/api/qr?t=${Date.now()}`, {
    headers: _authHeaders(),
  });
  if (!res.ok) return null;
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export async function refreshQr() {
  return request('POST', '/api/qr/refresh');
}

// ── Sandbox ────────────────────────────────────────────────────────

export async function sandboxSend(phone, message) {
  return request('POST', '/api/sandbox/send', { phone, message });
}

export async function sandboxClear(phone) {
  return request('POST', '/api/sandbox/clear', { phone: phone || '' });
}

// ── Contacts ──────────────────────────────────────────────────────

export async function getContacts(q = '', archived = false) {
  const params = [];
  if (archived) params.push('archived=true');
  if (q) params.push(`q=${encodeURIComponent(q)}`);
  const query = params.length ? `?${params.join('&')}` : '';
  return request('GET', `/api/contacts${query}`);
}

export async function getContact(phone, markRead = true) {
  const qs = markRead ? '' : '?mark_read=false';
  return request('GET', `/api/contacts/${encodeURIComponent(phone)}${qs}`);
}

export async function deleteContact(phone) {
  return request('DELETE', `/api/contacts/${encodeURIComponent(phone)}`);
}

export async function archiveContact(phone, archived) {
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/archive`, { archived });
}

export async function sendMessage(phone, message, options = {}) {
  const body = { message };
  if (options && options.agent_id != null && options.agent_id !== '') {
    body.agent_id = options.agent_id;
  }
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/send`, body);
}

export async function retrySend(phone, message) {
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/retry-send`, { message });
}

export async function markAsRead(phone) {
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/read`);
}

export async function updateContactInfo(phone, info) {
  return request('PUT', `/api/contacts/${encodeURIComponent(phone)}/info`, info);
}

export async function setContactAgent(phone, agentId) {
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/set-agent`, {
    agent_id: agentId,
  });
}

export async function setContactScope(phone, scope) {
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/set-scope`, {
    scope,
  });
}

export async function scheduleContactMessage(phone, data) {
  const form = new FormData();
  form.append('message', data.message || '');
  form.append('scheduled_at', data.scheduled_at || '');
  form.append('agent_id', data.agent_id || '');
  if (data.file) form.append('file', data.file);
  const res = await fetch(`${BASE}/api/contacts/${encodeURIComponent(phone)}/schedule-message`, {
    method: 'POST',
    headers: _authHeaders(),
    body: form,
  });
  if (res.status === 401) {
    localStorage.removeItem('whatsbot_token');
    window.dispatchEvent(new Event('whatsbot:unauthorized'));
    return { ok: false, error: 'Não autenticado.' };
  }
  return res.json();
}

export async function getContactScheduledMessages(phone, limit = 20) {
  return request('GET', `/api/contacts/${encodeURIComponent(phone)}/scheduled-messages?limit=${limit}`);
}

export async function toggleContactAI(phone, enabled) {
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/toggle-ai`, { enabled });
}

export async function sendImage(phone, file, caption = '') {
  const form = new FormData();
  form.append('image', file);
  form.append('caption', caption);
  const res = await fetch(`${BASE}/api/contacts/${encodeURIComponent(phone)}/send-image`, {
    method: 'POST',
    headers: _authHeaders(),
    body: form,
  });
  if (res.status === 401) {
    localStorage.removeItem('whatsbot_token');
    window.dispatchEvent(new Event('whatsbot:unauthorized'));
    return { ok: false, error: 'Não autenticado.' };
  }
  return res.json();
}

export async function sendAudio(phone, blob, filename = 'voice.ogg') {
  const form = new FormData();
  form.append('audio', blob, filename);
  const res = await fetch(`${BASE}/api/contacts/${encodeURIComponent(phone)}/send-audio`, {
    method: 'POST',
    headers: _authHeaders(),
    body: form,
  });
  if (res.status === 401) {
    localStorage.removeItem('whatsbot_token');
    window.dispatchEvent(new Event('whatsbot:unauthorized'));
    return { ok: false, error: 'Não autenticado.' };
  }
  return res.json();
}

export async function sendAttachment(phone, file, options = {}) {
  const form = new FormData();
  form.append('file', file);
  form.append('caption', options.caption || '');
  form.append('agent_id', options.agent_id != null ? options.agent_id : '');
  const res = await fetch(`${BASE}/api/contacts/${encodeURIComponent(phone)}/send-attachment`, {
    method: 'POST',
    headers: _authHeaders(),
    body: form,
  });
  if (res.status === 401) {
    localStorage.removeItem('whatsbot_token');
    window.dispatchEvent(new Event('whatsbot:unauthorized'));
    return { ok: false, error: 'Não autenticado.' };
  }
  return res.json();
}

export async function sendPresence(phone, action = 'start') {
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/presence`, { action });
}

export async function checkPhone(phone) {
  return request('POST', '/api/contacts/check-phone', { phone });
}

// ── Tags ─────────────────────────────────────────────────────────────

export async function getTags() {
  return request('GET', '/api/tags');
}

export async function createTag(name, color) {
  return request('POST', '/api/tags', { name, color });
}

export async function updateTag(name, data) {
  return request('PUT', `/api/tags/${encodeURIComponent(name)}`, data);
}

export async function deleteTag(name) {
  return request('DELETE', `/api/tags/${encodeURIComponent(name)}`);
}

export async function updateContactTags(phone, tags) {
  return request('PUT', `/api/contacts/${encodeURIComponent(phone)}/tags`, { tags });
}

// ── Models ──────────────────────────────────────────────────────────

export async function getModels() {
  return request('GET', '/api/models');
}

// ── Logs ───────────────────────────────────────────────────────────

export async function getLogs(limit = 200) {
  return request('GET', `/api/logs?limit=${limit}`);
}

export async function clearLogs() {
  return request('DELETE', '/api/logs');
}

// ── Executions ───────────────────────────────────────────────────

export async function getExecutions(params = {}) {
  const qs = new URLSearchParams(params).toString();
  return request('GET', `/api/executions${qs ? '?' + qs : ''}`);
}

export async function getExecution(id) {
  return request('GET', `/api/executions/${id}`);
}

// ── Usage / Costs ─────────────────────────────────────────────────

export async function getUsageSummary(params = {}) {
  const qs = new URLSearchParams(params).toString();
  return request('GET', `/api/usage/summary${qs ? '?' + qs : ''}`);
}

export async function getUsageByContact(params = {}) {
  const qs = new URLSearchParams(params).toString();
  return request('GET', `/api/usage/by-contact${qs ? '?' + qs : ''}`);
}

export async function getUsageContactDetail(phone, params = {}) {
  const qs = new URLSearchParams(params).toString();
  return request('GET', `/api/usage/contact/${encodeURIComponent(phone)}${qs ? '?' + qs : ''}`);
}

// ── Update ────────────────────────────────────────────────────────

export async function checkForUpdates() {
  return request('GET', '/api/update/check');
}

export async function performUpdate() {
  return request('POST', '/api/update');
}

export async function getLibraryImages() {
  return request('GET', '/api/library-images');
}

export async function uploadLibraryImage({ label, description = '', storageUrl = '', file = null }) {
  const form = new FormData();
  form.append('label', label);
  form.append('description', description);
  form.append('storage_url', storageUrl);
  if (file) form.append('file', file);

  const res = await fetch(`${BASE}/api/upload-library-image`, {
    method: 'POST',
    headers: _authHeaders(),
    body: form,
  });
  if (res.status === 401) {
    localStorage.removeItem('whatsbot_token');
    window.dispatchEvent(new Event('whatsbot:unauthorized'));
    return { ok: false, error: 'Não autenticado.' };
  }
  return res.json();
}

export async function sendLibraryImage(phone, imageLabel, message = '') {
  return request('POST', '/api/library-images/send', {
    phone,
    image_label: imageLabel,
    message,
  });
}

export async function deleteLibraryImage(label) {
  return request('DELETE', `/api/library-images/${encodeURIComponent(label)}`);
}

export async function getAgents() {
  return request('GET', '/api/agents');
}

export async function createAgent(data) {
  return request('POST', '/api/agents', data);
}

export async function updateAgent(agentId, data) {
  return request('PUT', `/api/agents/${agentId}`, data);
}

export async function deleteAgent(agentId) {
  return request('DELETE', `/api/agents/${agentId}`);
}

export async function getAgentTriggers() {
  return request('GET', '/api/agent-triggers');
}

export async function createAgentTrigger(data) {
  return request('POST', '/api/agent-triggers', data);
}

export async function updateAgentTrigger(triggerId, data) {
  return request('PUT', `/api/agent-triggers/${triggerId}`, data);
}

export async function deleteAgentTrigger(triggerId) {
  return request('DELETE', `/api/agent-triggers/${triggerId}`);
}

// â”€â”€ Stage Campaigns â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

export async function getStageCampaigns(limit = 100) {
  return request('GET', `/api/stage-campaigns?limit=${limit}`);
}

export async function createStageCampaign(data) {
  const form = new FormData();
  form.append('name', data.name || '');
  form.append('stage_tag', data.stage_tag || '');
  form.append('agent_id', data.agent_id || '');
  form.append('message', data.message || '');
  form.append('scheduled_at', data.scheduled_at || '');
  form.append('status', data.status || 'scheduled');
  form.append('batch_size', String(data.batch_size || 2));
  form.append('pause_seconds', String(data.pause_seconds || 40));
  form.append('max_batches', String(data.max_batches || 1));
  if (data.file) form.append('file', data.file);

  const res = await fetch(`${BASE}/api/stage-campaigns`, {
    method: 'POST',
    headers: _authHeaders(),
    body: form,
  });
  if (res.status === 401) {
    localStorage.removeItem('whatsbot_token');
    window.dispatchEvent(new Event('whatsbot:unauthorized'));
    return { ok: false, error: 'NÃ£o autenticado.' };
  }
  return res.json();
}

export async function runStageCampaign(campaignId) {
  return request('POST', `/api/stage-campaigns/${campaignId}/run`);
}

export async function cancelStageCampaign(campaignId) {
  return request('POST', `/api/stage-campaigns/${campaignId}/cancel`);
}

export async function deleteStageCampaign(campaignId) {
  return request('DELETE', `/api/stage-campaigns/${campaignId}`);
}

export async function cancelScheduledMessage(scheduleId) {
  return request('POST', `/api/scheduled-messages/${scheduleId}/cancel`);
}

export async function deleteScheduledMessage(scheduleId) {
  return request('DELETE', `/api/scheduled-messages/${scheduleId}`);
}

export async function triggerAgent(phone, agentId) {
  return request('POST', `/api/contacts/${encodeURIComponent(phone)}/trigger-agent`, { agent_id: agentId });
}

export async function transferToAgent(phone, agentId, reason = '') {
  return request('POST', `/api/contacts/${phone}/transfer-agent`, {
    agent_id: agentId,
    reason,
  });
}

// ── Auth ──────────────────────────────────────────────────────────

export async function login(password) {
  return request('POST', '/api/auth/login', { password });
}

export async function checkAuth() {
  // checkAuth needs to send token but not trigger unauthorized event on 401
  const opts = {
    method: 'GET',
    headers: _authHeaders({ 'Content-Type': 'application/json' }),
  };
  const res = await fetch(`${BASE}/api/auth/check`, opts);
  return res.json();
}
