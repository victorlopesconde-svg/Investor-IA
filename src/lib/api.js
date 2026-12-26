/**
 * api.js — toda conversa com o servidor passa por aqui.
 * Os erros chegam às telas como ErroApi, com mensagem pronta para mostrar e um `codigo` estável
 * (ex.: 'assinatura_necessaria', 'cota_esgotada').
 */
import { fetchWithAuth } from '../hooks/useAuthRefresh.js';

export class ErroApi extends Error {
  constructor(mensagem, codigo = '', status = 0) {
    super(mensagem);
    this.name = 'ErroApi';
    this.codigo = codigo;
    this.status = status;
  }
}

const SEM_CONEXAO = 'Não conseguimos falar com o servidor. Confira sua internet e tente de novo.';
const ERRO_PADRAO = 'Algo deu errado do nosso lado. Tente de novo em instantes.';

/** Pede ao ContaContext para buscar de novo o plano e a cota. */
export function avisarMudancaNaConta() {
  window.dispatchEvent(new CustomEvent('investoria:conta'));
}

export async function api(rota, { metodo = 'GET', corpo, publico = false, sinal } = {}) {
  const opcoes = { method: metodo, signal: sinal, headers: {}, credentials: 'include' };
  if (corpo instanceof FormData) {
    opcoes.body = corpo;
  } else if (corpo !== undefined) {
    opcoes.headers['Content-Type'] = 'application/json';
    opcoes.body = JSON.stringify(corpo);
  }

  let resposta;
  try {
    resposta = await (publico ? fetch(rota, opcoes) : fetchWithAuth(rota, opcoes));
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    throw new ErroApi(SEM_CONEXAO, 'sem_conexao');
  }

  const dados = await resposta.json().catch(() => null);
  if (resposta.ok) return dados;

  const codigo = dados?.code || '';
  if (codigo === 'assinatura_necessaria' || codigo === 'cota_esgotada') avisarMudancaNaConta();
  throw new ErroApi(typeof dados?.detail === 'string' ? dados.detail : ERRO_PADRAO, codigo, resposta.status);
}

const esperar = (ms, sinal) => new Promise((resolver, rejeitar) => {
  const cancelar = () => {
    clearTimeout(tempo);
    rejeitar(new DOMException('cancelado', 'AbortError'));
  };
  const tempo = setTimeout(() => {
    sinal?.removeEventListener('abort', cancelar);
    resolver();
  }, ms);
  if (sinal?.aborted) cancelar();
  else sinal?.addEventListener('abort', cancelar, { once: true });
});

/**
 * Pergunta pelo resultado de uma tarefa de IA até ficar pronto. Uma queda curta de internet não perde a
 * resposta. O chat usa a rota de status própria.
 */
export async function aguardarIA(taskId, sinal, rotaDeStatus = '/api/ia/tarefa/') {
  const prazo = Date.now() + 3 * 60_000;
  let quedas = 0;

  while (Date.now() < prazo) {
    await esperar(1500, sinal);
    let tarefa;
    try {
      tarefa = await api(`${rotaDeStatus}${taskId}`, { sinal });
      quedas = 0;
    } catch (e) {
      if (e.codigo !== 'sem_conexao' || ++quedas > 5) throw e;
      continue;
    }
    if (tarefa.status === 'completed') {
      avisarMudancaNaConta(); // a cota mudou
      return tarefa.resultado ?? tarefa;
    }
    if (tarefa.status === 'error') throw new ErroApi(tarefa.error || ERRO_PADRAO, 'ia_indisponivel');
  }
  throw new ErroApi('A resposta está demorando mais que o normal. Tente de novo em alguns minutos.', 'demorou');
}

/** As respostas de IA demoram: o servidor devolve um `task_id` na hora e o resultado sai depois. */
export async function executarIA(rota, corpo, sinal) {
  const { task_id } = await api(rota, { metodo: 'POST', corpo, sinal });
  return aguardarIA(task_id, sinal);
}
