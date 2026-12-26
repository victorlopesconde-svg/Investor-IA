import { Bot, History, MessageSquareText, Plus, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import CampoDePergunta from '../components/CampoDePergunta';
import FalhaDaIA from '../components/FalhaDaIA';
import StockModal from '../components/StockModal';
import TextoIA from '../components/TextoIA';
import { Botao, BotaoApagar, Carregando, Falha, Pagina } from '../components/ui';
import { useConta } from '../context/ContaContext';
import { useBusca } from '../hooks/useBusca';
import { aguardarIA, api } from '../lib/api';
import { haQuanto } from '../lib/formato';
import './Chat.css';

const SUGESTOES = [
  'Explique o que é P/L usando a WEG como exemplo',
  'Compare Itaú e Banco do Brasil em rentabilidade e dividendos',
  'Como está a minha carteira?',
  'O que dizem as notícias recentes sobre a Vale?',
];
const ROTA_DE_STATUS = '/api/chat/status/';

// A pergunta em andamento sobrevive a trocar de tela ou recarregar a página.
const PENDENTE = 'investoria_chat_pendente';
const lerPendente = (clientId) => {
  try {
    const p = JSON.parse(sessionStorage.getItem(PENDENTE));
    return p?.clientId === clientId && Date.now() - p.quando < 3 * 60_000 ? p : null;
  } catch { return null; }
};
const guardarPendente = (p) => (p ? sessionStorage.setItem(PENDENTE, JSON.stringify(p)) : sessionStorage.removeItem(PENDENTE));

function Mensagem({ role, text, tickers = [], abrirAtivo }) {
  if (role === 'user') return <div className="chat-msg chat-msg-pessoa"><p>{text}</p></div>;
  return (
    <div className="chat-msg chat-msg-ia">
      <span className="chat-avatar"><Bot size={18} aria-hidden="true" /></span>
      <div>
        <TextoIA>{text}</TextoIA>
        {tickers.length > 0 && (
          <div className="chat-ativos">
            Ver a ficha: {tickers.slice(0, 6).map((t) => <button key={t} type="button" onClick={() => abrirAtivo(t)}>{t}</button>)}
          </div>
        )}
      </div>
    </div>
  );
}

export default function Chat() {
  const { clientId } = useConta();
  const [pendente] = useState(() => lerPendente(clientId));
  const [conversaId, setConversaId] = useState(() => pendente?.conversaId || crypto.randomUUID());
  const [mensagens, setMensagens] = useState([]);
  const [noAr, setNoAr] = useState(() => (pendente ? { [pendente.conversaId]: pendente.pergunta } : {})); // conversa -> pergunta sem resposta
  const [falha, setFalha] = useState(null); // { erro, pergunta, conversaId }
  const [historicoAberto, setHistoricoAberto] = useState(false);
  const [ativo, setAtivo] = useState(null);
  const saida = useRef(null);
  const naTela = useRef(conversaId);
  const fim = useRef(null);
  const perguntaNoAr = noAr[conversaId];

  const lista = useBusca(async (sinal) => (await api(`/api/chat/conversas/${encodeURIComponent(clientId)}`, { sinal })).conversations);
  const { executar: recarregarLista } = lista;
  const aberta = useBusca((sinal, id) => api(`/api/chat/conversa/${encodeURIComponent(id)}`, { sinal }));

  useEffect(() => { naTela.current = conversaId; }, [conversaId]);
  useEffect(() => { recarregarLista(); }, [recarregarLista]);
  useEffect(() => { fim.current?.scrollIntoView({ block: 'end' }); }, [mensagens, perguntaNoAr, falha]);

  /** Espera a resposta e a mostra, se a conversa ainda estiver na tela. O servidor já a guardou. */
  const acompanhar = useCallback(async (iniciar, id, pergunta, nova) => {
    const sinal = saida.current.signal;
    const mostrar = (atualizar) => { if (naTela.current === id) setMensagens(atualizar); };
    try {
      const taskId = await iniciar(sinal);
      guardarPendente({ clientId, conversaId: id, taskId, pergunta, nova, quando: Date.now() });
      const { response, tickers } = await aguardarIA(taskId, sinal, ROTA_DE_STATUS);
      try {
        const conversa = await api(`/api/chat/conversa/${encodeURIComponent(id)}`, { sinal });
        mostrar(conversa.messages);
      } catch {
        mostrar((m) => [...m, { id: `${taskId}p`, role: 'user', text: pergunta }, { id: taskId, role: 'ai', text: response, tickers }]);
      }
    } catch (erro) {
      if (sinal.aborted) return; // saiu da tela: ao voltar, a espera continua
      setFalha({ erro, pergunta, conversaId: id });
    }
    if (sinal.aborted) return;
    guardarPendente(null);
    setNoAr((n) => Object.fromEntries(Object.entries(n).filter(([c]) => c !== id)));
    recarregarLista();
  }, [clientId, recarregarLista]);

  useEffect(() => {
    saida.current = new AbortController();
    if (pendente) {
      if (!pendente.nova) { // a conversa só é guardada quando chega a primeira resposta
        api(`/api/chat/conversa/${encodeURIComponent(pendente.conversaId)}`, { sinal: saida.current.signal }).then((c) => setMensagens(c.messages), () => {});
      }
      acompanhar(async () => pendente.taskId, pendente.conversaId, pendente.pergunta, pendente.nova);
    }
    return () => saida.current.abort();
  }, [pendente, acompanhar]);

  const perguntar = (texto) => {
    setFalha(null);
    setNoAr((n) => ({ ...n, [conversaId]: texto }));
    acompanhar(async (sinal) => (await api('/api/chat', { metodo: 'POST', corpo: { message: texto, session_id: conversaId }, sinal })).task_id, conversaId, texto, mensagens.length === 0);
  };

  const trocar = (id) => {
    setConversaId(id);
    setMensagens([]);
    setHistoricoAberto(false);
  };
  const nova = () => trocar(crypto.randomUUID());

  const abrir = async (id) => {
    trocar(id);
    const conversa = await aberta.executar(id);
    if (conversa) setMensagens(conversa.messages);
  };

  const apagar = async (id) => {
    try {
      await api(`/api/chat/conversa/${encodeURIComponent(id)}`, { metodo: 'DELETE' });
      if (id === conversaId) nova();
    } catch (erro) {
      setFalha({ erro, conversaId });
    }
    recarregarLista();
  };

  const conversas = lista.dados || [];
  const falhaAqui = falha?.conversaId === conversaId ? falha : null;
  const vazia = mensagens.length === 0 && !perguntaNoAr && !falhaAqui && !aberta.isLoading && !aberta.error;
  return (
    <Pagina
      icone={MessageSquareText} titulo="Chat com IA" resumo="Pergunte sobre empresas, indicadores, notícias e a sua carteira." largura="chat"
      acoes={(
        <>
          <Botao tipo="secundario" pequeno icone={History} className="chat-abrir-historico" onClick={() => setHistoricoAberto(true)}>Conversas</Botao>
          <Botao tipo="secundario" pequeno icone={Plus} onClick={nova}>Nova</Botao>
        </>
      )}
    >
      <div className="chat-tela">
        <aside className={`chat-historico ${historicoAberto ? 'aberto' : ''}`} aria-label="Conversas salvas">
          <div className="chat-historico-topo">
            <h2>Conversas</h2>
            <button type="button" onClick={() => setHistoricoAberto(false)} aria-label="Fechar conversas"><X size={18} /></button>
          </div>
          <Falha erro={lista.error} repetir={recarregarLista} />
          {!lista.dados && lista.isLoading && <Carregando linhas={3} />}
          {lista.dados && conversas.length === 0 && <p className="ui-nota">Suas conversas aparecem aqui.</p>}
          <ul>
            {conversas.map((c) => (
              <li key={c.id} className={c.id === conversaId ? 'ativa' : ''}>
                <button type="button" className="chat-conversa" onClick={() => abrir(c.id)}>
                  <span>{c.title}</span><small>{haQuanto(new Date(c.updatedAt).toISOString())}</small>
                </button>
                <BotaoApagar rotulo={`Apagar a conversa ${c.title}`} aoConfirmar={() => apagar(c.id)} />
              </li>
            ))}
          </ul>
        </aside>

        <div className="chat-conteudo">
          <div className="chat-mensagens">
            {aberta.isLoading && <Carregando texto="Abrindo a conversa…" />}
            <Falha erro={aberta.error} />
            {vazia && (
              <div className="chat-inicio">
                <span className="chat-avatar"><Bot size={26} aria-hidden="true" /></span>
                <h2>O que você quer entender hoje?</h2>
                <div className="chat-sugestoes">
                  {SUGESTOES.map((s) => <button key={s} type="button" onClick={() => perguntar(s)}>{s}</button>)}
                </div>
              </div>
            )}
            <div role="log" aria-live="polite" className="chat-lista">
              {mensagens.map((m) => <Mensagem key={m.id} {...m} abrirAtivo={setAtivo} />)}
              {perguntaNoAr && <Mensagem role="user" text={perguntaNoAr} />}
              {perguntaNoAr && <div className="chat-msg chat-msg-ia chat-pensando"><span className="chat-avatar"><Bot size={18} aria-hidden="true" /></span><p>Buscando os dados e escrevendo a resposta…</p></div>}
              {falhaAqui?.pergunta && <Mensagem role="user" text={falhaAqui.pergunta} />}
              {falhaAqui && <FalhaDaIA erro={falhaAqui.erro} repetir={falhaAqui.pergunta && (() => perguntar(falhaAqui.pergunta))} />}
            </div>
            <div ref={fim} />
          </div>
          <div className="chat-rodape">
            <CampoDePergunta rotulo="Sua pergunta" placeholder="Pergunte sobre um ativo, um termo ou a sua carteira" limite={4000} ocupado={Boolean(perguntaNoAr)} aoEnviar={perguntar} />
            <p>A IA pode errar. Confira números importantes na fonte. Conteúdo educativo, não é recomendação.</p>
          </div>
        </div>
      </div>
      {ativo && <StockModal ticker={ativo} onClose={() => setAtivo(null)} />}
    </Pagina>
  );
}
