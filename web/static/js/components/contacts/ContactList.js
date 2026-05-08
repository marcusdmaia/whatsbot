import { h } from 'preact';
import htm from 'htm';
import { SearchIcon, DefaultAvatar, GroupAvatar, SingleCheckIcon, DoubleCheckIcon, ClockIcon, ArchiveIcon } from './icons.js';
import { formatTime } from './utils.js';

const html = htm.bind(h);

function normalizePhone(input) {
  const digits = input.replace(/\D/g, '');
  if (digits.length < 10) return null;
  if (digits.startsWith('55')) return digits;
  return '55' + digits;
}

function looksLikePhone(input) {
  return input.replace(/\D/g, '').length >= 10;
}

function formatPhoneDisplay(phone) {
  if (!phone || phone.length < 12) return phone;
  // 55 85 97360559 → +55 (85) 97360-559
  return `+${phone.slice(0, 2)} (${phone.slice(2, 4)}) ${phone.slice(4, 9)}-${phone.slice(9)}`;
}

// ── Contact List (WhatsApp Web sidebar) ──────────────────────────

export function ContactList({ contacts, loading, search, onSearchChange, selected, onSelect, onContextMenu, typingState, showArchived, onToggleArchived, globalTags, onStartConversation, checkingPhone, checkPhoneError, wsConnected, autoReply, onToggleAutoReply, onScopeChange, onKanbanClick }) {
  const headerBg = wsConnected === false ? 'bg-[#6b2c2c]' : showArchived ? 'bg-[#2a3942]' : 'bg-wa-teal';
  return html`
    <div class="flex flex-col h-full bg-wa-bg">
      <!-- Green header bar -->
      <div class="h-[59px] flex items-center justify-between px-4 ${headerBg} shrink-0 transition-colors">
        <div class="flex items-center gap-3">
          ${onKanbanClick ? html`
            <button
              onClick=${onKanbanClick}
              class="w-[40px] h-[40px] rounded-full flex items-center justify-center hover:bg-white/10 transition-colors"
              title="Abrir Kanban"
            >
              <svg viewBox="0 0 24 24" width="20" height="20" fill="white"><path d="M3 3h8v8H3V3zm10 0h8v5h-8V3zM3 13h5v8H3v-8zm7 0h11v8H10v-8z"/></svg>
            </button>
          ` : null}
          <button
            onClick=${onToggleArchived}
            class="w-[40px] h-[40px] rounded-full flex items-center justify-center hover:bg-white/10 transition-colors ${showArchived ? 'bg-white/15' : ''}"
            title=${showArchived ? 'Voltar às conversas' : 'Ver arquivados'}
          >
            <span class="text-white"><${ArchiveIcon} /></span>
          </button>
          <button
            onClick=${() => {
              const msg = autoReply
                ? 'Deseja DESATIVAR a IA para responder mensagens?'
                : 'Deseja ATIVAR a IA para responder mensagens?';
              if (confirm(msg) && onToggleAutoReply) {
                onToggleAutoReply(!autoReply);
              }
            }}
            class="flex items-center gap-[5px] rounded-full px-[10px] py-[4px] text-[11px] font-semibold cursor-pointer transition-colors ${autoReply ? 'bg-green-500/25 text-green-300 hover:bg-green-500/35' : 'bg-red-500/25 text-red-300 hover:bg-red-500/35'}"
            title=${autoReply ? 'IA ativada globalmente — clique para desativar' : 'IA desativada globalmente — clique para ativar'}
          >
            <span class="inline-block w-[6px] h-[6px] rounded-full ${autoReply ? 'bg-green-400' : 'bg-red-400'}"></span>
            ${autoReply ? 'IA Ativada' : 'IA Desativada'}
          </button>
        </div>
        <div class="flex items-center gap-2">
          ${wsConnected === false ? html`
            <span class="text-white/80 text-[13px] animate-pulse">Sem conexão</span>
            <span class="inline-block w-2 h-2 rounded-full bg-red-400 animate-pulse" title="Offline"></span>
          ` : html`
            ${showArchived
              ? html`<span class="text-white text-[15px] font-medium opacity-90">Arquivados</span>`
              : html`<span class="bg-white/95 rounded-md px-2 py-1"><img src="/static/img/shapehouse-logo.png" alt="ShapeHouse Clube" class="h-[14px] w-auto object-contain" /></span>`
            }
            <span class="inline-block w-2 h-2 rounded-full bg-green-400" title="Online"></span>
          `}
        </div>
      </div>

      <!-- Search bar -->
      <div class="py-[6px] px-[12px] bg-wa-bg border-b border-wa-border">
        <div class="flex items-center bg-wa-panel rounded-lg h-[35px] px-[8px] gap-[20px]">
          <${SearchIcon} />
          <input
            type="text"
            placeholder="Pesquisar ou começar uma nova conversa"
            value=${search}
            onInput=${(e) => onSearchChange(e.target.value)}
            class="bg-transparent border-none outline-none text-wa-text text-[14px] w-full placeholder-wa-secondary"
          />
        </div>
      </div>

      <!-- Contact rows -->
      <div class="flex-1 overflow-y-auto wa-scrollbar bg-wa-bg">
        ${loading && contacts.length === 0
          ? html`<div class="text-center text-wa-secondary py-8 animate-pulse-slow text-[14px]">Carregando...</div>`
          : contacts.length === 0
            ? html`<div class="text-center py-8 px-4">
                <div class="text-wa-secondary text-[14px]">Nenhum contato encontrado</div>
                ${search && looksLikePhone(search) ? html`
                  <div class="mt-4">
                    ${checkingPhone
                      ? html`<div class="text-wa-secondary text-[13px] animate-pulse-slow">
                          Verificando se o número possui WhatsApp...
                        </div>`
                      : checkPhoneError
                        ? html`<div class="text-red-400 text-[13px] mb-2">${checkPhoneError}</div>
                               <button
                                 onClick=${() => onStartConversation(normalizePhone(search))}
                                 class="text-wa-teal text-[13px] hover:underline cursor-pointer"
                               >Tentar novamente</button>`
                        : html`<button
                            onClick=${() => onStartConversation(normalizePhone(search))}
                            class="mt-2 px-4 py-[6px] bg-wa-teal/10 text-wa-teal text-[13px] rounded-lg hover:bg-wa-teal/20 transition-colors cursor-pointer border border-wa-teal/30"
                          >
                            Iniciar conversa com ${formatPhoneDisplay(normalizePhone(search))}
                          </button>`
                    }
                  </div>
                ` : null}
              </div>`
            : contacts.map(c => html`
                <div
                  key=${c.phone}
                  onClick=${() => onSelect(c.phone)}
                  onContextMenu=${(e) => { e.preventDefault(); onContextMenu && onContextMenu({ x: e.clientX, y: e.clientY, phone: c.phone, aiEnabled: c.ai_enabled !== false, tags: c.tags || [], isArchived: !!c.is_archived }); }}
                  class="wa-contact-row flex items-center pl-[13px] pr-[15px] cursor-pointer ${
                    selected === c.phone ? 'bg-wa-selected' : 'hover:bg-wa-hover'
                  }"
                >
                  <!-- Avatar -->
                  <div class="w-[49px] h-[49px] rounded-full overflow-hidden shrink-0 mr-[13px]">
                    ${c.is_group
                      ? html`<${GroupAvatar} size=${49} avatarUrl=${"/statics/avatars/" + c.phone + ".jpg"} />`
                      : html`<${DefaultAvatar} size=${49} avatarUrl=${"/statics/avatars/" + c.phone + ".jpg"} />`
                    }
                  </div>

                  <!-- Text content with bottom border -->
                  <div class="flex-1 min-w-0 border-b border-wa-border py-[13px]">
                    <div class="flex justify-between items-baseline">
                      <span class="text-wa-text text-[17px] truncate leading-[21px]">
                        ${c.is_group ? (c.group_name || c.name || c.phone) : ((c.name || '').replace(/^~/, '') || c.phone)}
                        ${!c.is_group && c.name && c.name.startsWith('~')
                          ? html`<span class="ml-[6px] text-[10px] font-semibold text-orange-500 bg-orange-500/15 rounded px-[5px] py-[1px] align-middle" title="Nome obtido do WhatsApp">WA</span>`
                          : null
                        }
                        ${c.archived_by_app
                          ? html`<span class="ml-[6px] text-[10px] font-semibold text-amber-400 bg-amber-500/15 rounded px-[5px] py-[1px] align-middle" title="Arquivado pela aplicação">APP</span>`
                          : null
                        }
                        ${c.ai_enabled === false
                          ? html`<span class="ml-[6px] text-[10px] font-semibold text-red-400 bg-red-500/15 rounded px-[5px] py-[1px] align-middle">IA OFF</span>`
                          : html`<span class="ml-[6px] text-[10px] font-semibold text-green-400 bg-green-500/15 rounded px-[5px] py-[1px] align-middle">IA</span>`
                        }
                      </span>
                      <span class="text-wa-secondary text-[12px] ml-[6px] shrink-0 leading-[14px]">${formatTime(c.last_message_ts)}</span>
                    </div>
                    ${(c.tags && c.tags.length > 0) ? html`
                      <div class="flex items-center gap-[3px] mt-[2px] flex-wrap">
                        ${c.tags.slice(0, 3).map(tagName => {
                          const tagInfo = globalTags && globalTags[tagName];
                          const color = tagInfo ? tagInfo.color : '#6b7280';
                          return html`<span
                            class="text-[9px] font-semibold rounded px-[4px] py-[0.5px] max-w-[70px] truncate leading-[14px]"
                            style="background: ${color}20; color: ${color}; border: 1px solid ${color}40;"
                            title=${tagName}
                          >${tagName}</span>`;
                        })}
                        ${c.tags.length > 3 ? html`<span class="text-[9px] text-wa-secondary">+${c.tags.length - 3}</span>` : null}
                      </div>
                    ` : null}
                    <div class="flex justify-between items-center mt-[3px]">
                      ${typingState && typingState[c.phone]
                        ? html`<span class="text-[14px] truncate leading-[20px] text-wa-teal font-medium">
                            ${typingState[c.phone] === 'audio' ? 'gravando áudio...' : 'digitando...'}
                          </span>`
                        : html`<span class="text-wa-secondary text-[14px] truncate leading-[20px]">
                            ${c.last_message_role === 'assistant' ? (() => {
                              const st = c.last_message_status;
                              if (st === 'sent') return html`<${SingleCheckIcon} />`;
                              if (st === 'delivered' || st === 'operator') return html`<${DoubleCheckIcon} color="#92a58c" />`;
                              if (st === 'read') return html`<${DoubleCheckIcon} />`;
                              return html`<${DoubleCheckIcon} color="#92a58c" />`;
                            })() : ''}${c.last_message ? c.last_message.substring(0, 80) : ''}
                          </span>`
                      }
                      ${(c.unread_ai_count > 0 || c.unread_count > 0) ? html`
                        <div class="flex items-center gap-[4px] ml-auto pl-[6px] shrink-0">
                          ${c.unread_ai_count > 0 ? html`
                            <span class="bg-wa-accent text-white text-[11px] font-bold min-w-[20px] h-[20px] rounded-full flex items-center justify-center px-[3px]">
                              ${c.unread_ai_count}
                            </span>
                          ` : null}
                          ${c.unread_count > 0 ? html`
                            <span class="bg-wa-badge text-white text-[11px] font-bold min-w-[20px] h-[20px] rounded-full flex items-center justify-center px-[3px]">
                              ${c.unread_count}
                            </span>
                          ` : null}
                        </div>
                      ` : null}
                    </div>
                    ${onScopeChange ? html`
                      <div class="mt-[6px] flex items-center justify-between gap-2">
                        <span class="text-[10px] uppercase tracking-[0.14em] text-wa-secondary">Produto</span>
                        <select
                          value=${c.product_scope || 'clube'}
                          onClick=${(e) => e.stopPropagation()}
                          onChange=${(e) => onScopeChange(c.phone, e.target.value)}
                          class="max-w-[165px] bg-wa-panel text-wa-text text-[11px] rounded-full px-2 py-[4px] border border-wa-border outline-none focus:border-wa-iconActive transition-colors"
                        >
                          <option value="clube">ShapeHouse Clube</option>
                          <option value="reset">Protocolo Reset</option>
                          <option value="reengajamento">Reengajamento</option>
                        </select>
                      </div>
                    ` : null}
                  </div>
                </div>
              `)
        }
      </div>
    </div>
  `;
}
