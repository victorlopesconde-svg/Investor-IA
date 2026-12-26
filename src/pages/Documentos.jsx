import { FileText, FileUp, Loader2 } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import CampoDePergunta from '../components/CampoDePergunta';
import FalhaDaIA from '../components/FalhaDaIA';
import TextoIA from '../components/TextoIA';
import { Aviso, Botao, BotaoApagar, Carregando, Cartao, Falha, Pagina } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import { useBusca } from '../hooks/useBusca';
import { api, executarIA } from '../lib/api';
import { dataHora } from '../lib/formato';
import './Documentos.css';

const TIPOS = ['pdf', 'docx', 'xlsx', 'pptx', 'csv', 'txt', 'md'];
const MAXIMO_MB = 15;
const SUGESTOES = ['Resuma os pontos principais', 'Quais riscos o documento cita?', 'Quais números mais mudaram e por quê?'];

function conferir(arquivo) {
  if (!TIPOS.includes(arquivo.name.split('.').pop().toLowerCase())) return 'Envie um arquivo PDF, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), CSV ou texto.';
  if (arquivo.size > MAXIMO_MB * 1024 * 1024) return `O arquivo passa de ${MAXIMO_MB} MB.`;
  return arquivo.size === 0 ? 'O arquivo está vazio.' : '';
}

function Envio({ aoEnviar }) {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [sobre, setSobre] = useState(false);
  const seletor = useRef(null);

  const enviar = async (arquivo) => {
    if (!arquivo || isLoading) return;
    const problema = conferir(arquivo);
    if (problema) { setError(new Error(problema)); return; }
    setIsLoading(true);
    setError(null);
    const corpo = new FormData();
    corpo.append('file', arquivo);
    try {
      aoEnviar(await api('/api/paginas/upload', { metodo: 'POST', corpo }));
    } catch (e) {
      setError(e);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="docs-envio-caixa">
      <button
        type="button" className={`docs-envio ${sobre ? 'docs-envio-sobre' : ''}`} disabled={isLoading} onClick={() => seletor.current.click()}
        onDragOver={(e) => { e.preventDefault(); setSobre(true); }} onDragLeave={() => setSobre(false)}
        onDrop={(e) => { e.preventDefault(); setSobre(false); enviar(e.dataTransfer.files[0]); }}
      >
        {isLoading ? <Loader2 size={26} className="ui-girando" aria-hidden="true" /> : <FileUp size={26} aria-hidden="true" />}
        <strong>{isLoading ? 'Lendo o arquivo…' : 'Enviar um arquivo'}</strong>
        <span>Clique ou arraste até aqui. PDF, Word, Excel, PowerPoint, CSV ou texto, até {MAXIMO_MB} MB.</span>
      </button>
      <input ref={seletor} type="file" hidden accept={TIPOS.map((t) => `.${t}`).join(',')} onChange={(e) => { const [arquivo] = e.target.files; e.target.value = ''; enviar(arquivo); }} />
      <FalhaDaIA erro={error} />
    </div>
  );
}

function Conversa({ documento }) {
  const [turnos, setTurnos] = useState([]);
  const [pergunta, setPergunta] = useState('');
  const { isLoading, error, executar } = useBusca((sinal, message, history) => executarIA('/api/paginas/chat', { session_id: documento.session_id, message, history }, sinal));
  const fim = useRef(null);
  useEffect(() => { if (turnos.length || pergunta) fim.current?.scrollIntoView({ block: 'nearest' }); }, [turnos, pergunta]);

  const perguntar = async (texto) => {
    setPergunta(texto);
    const historico = turnos.slice(-10).map((t) => ({ role: t.role, content: t.content.slice(0, 6000) }));
    const resposta = await executar(texto, historico);
    if (typeof resposta === 'string') {
      setTurnos((t) => [...t, { id: crypto.randomUUID(), role: 'user', content: texto }, { id: crypto.randomUUID(), role: 'assistant', content: resposta }]);
      setPergunta('');
    }
  };

  return (
    <Cartao titulo={documento.filename} descricao={documento.info} className="docs-conversa">
      {documento.cortado && <Aviso tipo="atencao">O arquivo é muito longo: a IA leu só a primeira parte.</Aviso>}
      <div className="docs-turnos" role="log" aria-live="polite">
        {turnos.map((t) => (t.role === 'user' ? <p key={t.id} className="docs-pergunta">{t.content}</p> : <TextoIA key={t.id}>{t.content}</TextoIA>))}
        {pergunta && <p className="docs-pergunta">{pergunta}</p>}
        {isLoading && <Carregando texto="Procurando no documento…" />}
        <FalhaDaIA erro={error} repetir={() => perguntar(pergunta)} />
        {!turnos.length && !pergunta && (
          <div className="docs-sugestoes">
            {SUGESTOES.map((s) => <Botao key={s} tipo="secundario" pequeno onClick={() => perguntar(s)}>{s}</Botao>)}
          </div>
        )}
        <div ref={fim} />
      </div>
      <CampoDePergunta rotulo="Pergunta sobre o documento" placeholder="Pergunte algo sobre este documento" limite={2000} ocupado={isLoading} aoEnviar={perguntar} />
      <p className="ui-nota">A IA pode errar: confira no arquivo. Esta conversa some ao sair da página; o documento continua guardado.</p>
    </Cartao>
  );
}

export default function Documentos() {
  const { clientId } = useConta();
  const { dados, error, executar } = useBusca(async (sinal) => (await api(`/api/paginas/cliente/${encodeURIComponent(clientId)}`, { sinal })).documents);
  const [aberto, setAberto] = useState(null);
  const [erroAoApagar, setErroAoApagar] = useState(null);
  useEffect(() => { executar(); }, [executar]);

  const apagar = async (id) => {
    setErroAoApagar(null);
    try {
      await api(`/api/paginas/sessao/${encodeURIComponent(id)}`, { metodo: 'DELETE' });
      if (aberto?.session_id === id) setAberto(null);
    } catch (e) {
      setErroAoApagar(e);
    }
    executar();
  };

  return (
    <Pagina icone={FileText} titulo="Documentos com IA" resumo={recursoDaRota('/documentos').resumo}>
      <div className="docs-colunas">
        <div className="docs-lado">
          <Envio aoEnviar={(doc) => { setAberto(doc); executar(); }} />
          <Falha erro={error || erroAoApagar} repetir={executar} />
          {!dados && !error && <Carregando linhas={2} />}
          {dados?.length > 0 && (
            <Cartao titulo="Seus documentos">
              <ul className="docs-lista">
                {dados.map((d) => (
                  <li key={d.session_id} className={d.session_id === aberto?.session_id ? 'ativo' : ''}>
                    <button type="button" onClick={() => setAberto(d)}><strong>{d.filename}</strong><small>{dataHora(d.uploaded_at)}</small></button>
                    <BotaoApagar rotulo={`Apagar ${d.filename}`} aoConfirmar={() => apagar(d.session_id)} />
                  </li>
                ))}
              </ul>
            </Cartao>
          )}
        </div>
        {aberto ? <Conversa key={aberto.session_id} documento={aberto} /> : (
          <Cartao className="docs-vazio">
            <FileText size={34} aria-hidden="true" />
            <p>Envie um balanço ou relatório, ou escolha um documento já enviado, e pergunte o que quiser sobre ele.</p>
          </Cartao>
        )}
      </div>
    </Pagina>
  );
}
