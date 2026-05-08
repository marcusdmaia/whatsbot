import { h } from 'preact';
import { useState } from 'preact/hooks';
import htm from 'htm';
import { login } from '../services/api.js';

const html = htm.bind(h);

export function LoginScreen({ onLogin }) {
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!password.trim()) return;

    setLoading(true);
    setError('');

    try {
      const res = await login(password);
      if (res.ok) {
        localStorage.setItem('whatsbot_token', res.data.token);
        onLogin();
      } else {
        setError(res.error || 'Senha incorreta.');
      }
    } catch {
      setError('Erro de conexão.');
    }

    setLoading(false);
  }

  return html`
    <div class="h-screen bg-wa-panel flex items-center justify-center">
      <div class="bg-white rounded-xl shadow-lg border border-wa-border p-8 w-full max-w-md">
        <div class="text-center mb-6">
          <img src="/static/img/shapehouse-logo.png" alt="ShapeHouse Clube" class="h-16 mx-auto mb-3 w-auto object-contain" />
          <h1 class="text-xl font-semibold text-wa-text">ShapeHouse Clube</h1>
          <p class="text-sm text-wa-secondary mt-1">Digite a senha para acessar o painel</p>
        </div>

        <form onSubmit=${handleSubmit}>
          <input
            type="password"
            value=${password}
            onInput=${(e) => setPassword(e.target.value)}
            placeholder="Senha"
            autofocus
            class="w-full bg-wa-panel text-wa-text px-4 py-3 rounded-lg text-sm border border-wa-border focus:border-wa-teal focus:outline-none mb-3"
          />

          ${error ? html`
            <p class="text-red-500 text-xs mb-3">${error}</p>
          ` : null}

          <button
            type="submit"
            disabled=${loading || !password.trim()}
            class="w-full py-3 bg-wa-teal hover:bg-wa-tealDark disabled:opacity-50 text-white font-medium rounded-lg transition-colors"
          >
            ${loading ? 'Entrando...' : 'Entrar'}
          </button>
        </form>
      </div>
    </div>
  `;
}
