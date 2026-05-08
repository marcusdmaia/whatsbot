import { h } from 'preact';
import htm from 'htm';

const html = htm.bind(h);

export function Header({ tab, onTabChange }) {
  const tabClass = (id) => `px-5 py-2 text-sm font-medium transition-colors ${
    tab === id
      ? id === 'dashboard' ? 'bg-gray-700 text-white' : 'bg-whatsapp/20 text-whatsapp'
      : 'text-gray-400 hover:text-gray-200 hover:bg-gray-700/50'
  } rounded-md`;

  return html`
    <header class="flex items-center gap-4 px-4 py-2 bg-gray-800 border-b border-gray-700">
      <div class="flex items-center gap-2 shrink-0">
        <img src="/static/img/shapehouse-logo.png" alt="ShapeHouse Clube" class="h-8 w-auto object-contain" />
        <h1 class="text-lg font-bold text-white">ShapeHouse Clube</h1>
        <span class="text-xs text-gray-500">v1.0</span>
      </div>
      <div class="flex gap-1 bg-gray-900/50 rounded-lg p-1 ml-4">
        <button onClick=${() => onTabChange('dashboard')} class=${tabClass('dashboard')}>\u2699 Painel</button>
        <button onClick=${() => onTabChange('contacts')} class=${tabClass('contacts')}>\uD83D\uDCCB Contatos</button>
        <button onClick=${() => onTabChange('sandbox')} class=${tabClass('sandbox')}>\uD83E\uDDEA Sandbox</button>
      </div>
    </header>
  `;
}
