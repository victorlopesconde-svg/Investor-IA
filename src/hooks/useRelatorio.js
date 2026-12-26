import { useEffect } from 'react';
import { api, executarIA } from '../lib/api';
import { useBusca } from './useBusca';

/**
 * Relatórios de IA (Raio-X, Os Dois Lados, comparação): gerar um novo, reabrir um antigo e listar os
 * anteriores. O servidor guarda todos: sair da página no meio não perde nada, e reabrir não gasta cota.
 */
export function useRelatorio(tipo, rota) {
  const lista = useBusca(async (sinal) => (await api(`/api/ia/relatorios?tipo=${tipo}`, { sinal })).relatorios);
  const { executar: listar } = lista;
  const relatorio = useBusca(async (sinal, acao, valor) => {
    if (acao === 'abrir') return api(`/api/ia/relatorios/${encodeURIComponent(valor)}`, { sinal });
    const pronto = await executarIA(rota, valor, sinal);
    listar();
    return pronto;
  });
  const { executar } = relatorio;
  useEffect(() => { listar(); }, [listar]);

  return {
    ...relatorio,
    anteriores: lista.dados || [],
    gerar: (corpo) => { relatorio.definir(null); return executar('gerar', corpo); },
    abrir: (id) => { relatorio.definir(null); return executar('abrir', id); },
  };
}
