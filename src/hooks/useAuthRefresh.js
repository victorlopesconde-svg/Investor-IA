/**
 * useAuthRefresh.js
 * Sessão no navegador e renovação automática do token (Pilar 3 — Ciber).
 *
 * O Access Token (15 min) fica no localStorage. O Refresh Token chega num cookie httpOnly, que nem este
 * código nem um eventual XSS conseguem ler: o navegador o envia sozinho com `credentials: 'include'`.
 */
const TOKEN_KEY = 'investoria_token';
const CLIENT_ID_KEY = 'investoria_client_id';

// Dados que versões antigas guardavam no navegador. Num computador compartilhado, não podem sobrar
// para a próxima pessoa.
const DADOS_LOCAIS = [
  'investoria_conversations', 'investoria-profile', 'investoria-alerts', 'investoria-notif', 'investoria-client-id',
];

let renovacao = null;

async function pedirNovoToken() {
  const res = await fetch('/api/auth/refresh', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: '{}',
  });
  if (res.status === 401 || res.status === 403) return null; // sessão terminou de verdade
  if (!res.ok) throw new TypeError('servidor indisponível'); // instabilidade não desloga ninguém
  const { access_token } = await res.json();
  localStorage.setItem(TOKEN_KEY, access_token);
  return access_token;
}

/** Renova o token uma vez só, mesmo que várias chamadas recebam 401 ao mesmo tempo. */
function renovarToken() {
  renovacao ??= pedirNovoToken().finally(() => { renovacao = null; });
  return renovacao;
}

/**
 * Igual ao fetch, mas envia o token e, se ele tiver vencido, renova e repete a chamada.
 * Se a sessão acabou, limpa os dados locais e avisa o app com o evento `investoria:logout`.
 */
export async function fetchWithAuth(url, options = {}) {
  const enviar = (token) => fetch(url, {
    ...options,
    headers: { ...options.headers, ...(token ? { Authorization: `Bearer ${token}` } : {}) },
  });

  const resposta = await enviar(localStorage.getItem(TOKEN_KEY));
  if (resposta.status !== 401) return resposta;

  const novoToken = await renovarToken();
  if (novoToken) return enviar(novoToken);

  if (localStorage.getItem(TOKEN_KEY)) {
    clearAuthTokens();
    window.dispatchEvent(new CustomEvent('investoria:logout', { detail: { motivo: 'expirou' } }));
  }
  return resposta;
}

/** Revoga a sessão no servidor. Sem isso, um cookie copiado valeria por até 7 dias. */
export async function logoutRequest() {
  try {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'include' });
  } catch {
    // Sem rede, os dados locais são limpos mesmo assim e o cookie vence sozinho.
  }
}

export function saveAuthTokens({ access_token, client_id }) {
  if (access_token) localStorage.setItem(TOKEN_KEY, access_token);
  if (client_id) localStorage.setItem(CLIENT_ID_KEY, client_id);
}

export function clearAuthTokens() {
  sessionStorage.clear(); // pergunta do chat em andamento
  [TOKEN_KEY, CLIENT_ID_KEY, ...DADOS_LOCAIS].forEach((chave) => localStorage.removeItem(chave));
}

/** client_id da sessão atual, ou null para quem não entrou. */
export function sessaoSalva() {
  return localStorage.getItem(TOKEN_KEY) ? localStorage.getItem(CLIENT_ID_KEY) : null;
}
