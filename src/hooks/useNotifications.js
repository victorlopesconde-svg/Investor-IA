import { useEffect, useRef } from 'react';
import { criarLeitorSSE } from '../lib/sse';
import { fetchWithAuth } from './useAuthRefresh';

const pausa = (ms, sinal) => new Promise((ok) => {
  const tempo = setTimeout(ok, ms);
  sinal.addEventListener('abort', () => { clearTimeout(tempo); ok(); }, { once: true });
});

/** Espera a pessoa voltar para esta aba. */
const voltarParaAba = (sinal) => new Promise((ok) => {
  const fim = () => {
    if (!sinal.aborted && document.visibilityState !== 'visible') return;
    window.removeEventListener('focus', fim);
    document.removeEventListener('visibilitychange', fim);
    ok();
  };
  window.addEventListener('focus', fim);
  document.addEventListener('visibilitychange', fim);
  sinal.addEventListener('abort', fim, { once: true });
});

/**
 * Mantém aberto o canal de alertas em tempo real e chama `onAlert(aviso)` a cada um.
 * O servidor encerra o canal a cada 14 minutos para conferir a sessão de novo; aqui ele é reaberto, e
 * `onReconnect()` serve para buscar o que chegou no intervalo.
 * Com abas demais, o servidor fecha a mais antiga: ela espera a pessoa voltar, senão uma derrubaria a outra sem parar.
 */
export function useNotifications(clientId, onAlert, onReconnect) {
  const ouvintes = useRef({});
  useEffect(() => { ouvintes.current = { onAlert, onReconnect }; });

  useEffect(() => {
    if (!clientId) return undefined;
    const controle = new AbortController();
    const { signal } = controle;

    (async () => {
      let espera = 1000;
      let conexoes = 0;
      while (!signal.aborted) {
        let substituido = false;
        try {
          const res = await fetchWithAuth(`/api/notificacoes/stream/${encodeURIComponent(clientId)}`, {
            signal, headers: { Accept: 'text/event-stream' },
          });
          if (res.status === 401 || res.status === 403) return; // a sessão acabou
          if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

          const ler = criarLeitorSSE((nome, dados) => {
            espera = 1000;
            if (nome === 'connected' && conexoes++) ouvintes.current.onReconnect?.();
            if (nome === 'substituido') substituido = true;
            if (nome !== 'alert') return;
            try { ouvintes.current.onAlert?.(JSON.parse(dados)); } catch { /* aviso malformado: ignora */ }
          });
          const leitor = res.body.pipeThrough(new TextDecoderStream()).getReader();
          for (let parte = await leitor.read(); !parte.done; parte = await leitor.read()) ler(parte.value);
        } catch {
          if (signal.aborted) return;
        }
        if (substituido) await voltarParaAba(signal);
        await pausa(espera, signal);
        espera = Math.min(espera * 2, 60_000); // servidor fora do ar: tenta cada vez menos
      }
    })();

    return () => controle.abort();
  }, [clientId]);
}
