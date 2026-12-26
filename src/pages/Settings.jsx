import {
  Activity, BarChart2, Bell, Camera, Crown, Download, KeyRound, Moon, Plus, Settings as Engrenagem, ShieldAlert,
  Sun, Trash2, TrendingDown, TrendingUp, User,
} from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import CampoSenha from '../components/CampoSenha';
import ConfirmeSeuEmail from '../components/ConfirmeSeuEmail';
import DuasCobrancas from '../components/DuasCobrancas';
import { Aviso, Botao, BotaoApagar, Campo, Carregando, Cartao, Falha, Pagina } from '../components/ui';
import { useConta } from '../context/ContaContext';
import { useTheme } from '../context/ThemeContext';
import { useBusca } from '../hooks/useBusca';
import { api } from '../lib/api';
import { codigoDaB3 } from '../lib/ativo';
import { data, lerNumero, numero, pct } from '../lib/formato';
import './Settings.css';

const SECOES = [
  ['assinatura', 'Assinatura', Crown], ['perfil', 'Perfil', User], ['alertas', 'Alertas', Bell],
  ['senha', 'Senha', KeyRound], ['aparencia', 'Aparência', Sun], ['dados', 'Meus dados', ShieldAlert],
];

/** Guarda o resultado de um envio: `isLoading`, `error` e a mensagem de sucesso. */
function useEnvio() {
  const [estado, setEstado] = useState({ isLoading: false, error: null, sucesso: '' });
  const enviar = async (acao, sucesso) => {
    setEstado({ isLoading: true, error: null, sucesso: '' });
    try {
      const resposta = await acao();
      setEstado({ isLoading: false, error: null, sucesso: typeof sucesso === 'function' ? sucesso(resposta) : sucesso });
      return true;
    } catch (error) {
      setEstado({ isLoading: false, error, sucesso: '' });
      return false;
    }
  };
  return { ...estado, enviar };
}

function Retorno({ error, sucesso }) {
  if (error) return <Aviso tipo="erro">{error.message}</Aviso>;
  return sucesso ? <Aviso tipo="sucesso">{sucesso}</Aviso> : null;
}

// ── ASSINATURA ───────────────────────────────────────────────────────────────

function situacao({ assinante, status, origem, renova, acesso_ate: ate, plano }) {
  const dia = ate && data(ate);
  if (plano === 'admin') return 'Acesso de administrador, sem cobrança.';
  if (!assinante) {
    const motivo = {
      cancelada: 'Sua assinatura foi cancelada e o período pago terminou.',
      atrasada: 'O pagamento da renovação não foi confirmado e o acesso terminou.',
      reembolsada: 'Sua compra foi reembolsada.',
      contestada: 'O pagamento foi contestado no cartão.',
      teste: 'Seu período de teste terminou.',
    }[status];
    return motivo || (status ? 'Sua assinatura terminou.' : 'Todas as ferramentas sem IA, sem prazo.');
  }
  if (origem !== 'kiwify') return dia ? `Acesso de cortesia até ${dia}.` : 'Acesso de cortesia, sem prazo para acabar.';
  if (status === 'cancelada') return `Assinatura cancelada. Seu acesso continua até ${dia}, sem novas cobranças.`;
  if (status === 'atrasada') return `Não conseguimos confirmar o pagamento da renovação. Seu acesso vai até ${dia}. Atualize a forma de pagamento na Kiwify.`;
  if (status === 'teste') return `Período de teste até ${dia}.`;
  return renova && dia ? `Renova em ${dia}.` : dia ? `Acesso até ${dia}.` : 'Assinatura ativa.';
}

function Assinatura() {
  const { assinatura, assinante, erro, recarregar } = useConta();
  if (erro && !assinatura) return <Falha erro={erro} repetir={recarregar} />;
  if (!assinatura) return <Carregando />;
  const { cota } = assinatura;
  const ilimitada = assinatura.plano === 'admin';

  return (
    <div className="cfg-pilha">
      <div className="cfg-plano">
        <div>
          <strong>Plano {assinatura.nome_plano}</strong>
          <p>{situacao(assinatura)}</p>
        </div>
        {!assinante && !assinatura.confirmar_email && <Botao para="/planos">Ver planos</Botao>}
      </div>

      <ConfirmeSeuEmail />
      <DuasCobrancas />

      {assinante && !ilimitada && (
        <div className="cfg-cota">
          <div className="cfg-cota-topo">
            <span>Cota de IA usada</span>
            <strong>{pct(cota.percentual, { casas: cota.percentual < 10 ? 1 : 0 })}</strong>
          </div>
          <div className="cfg-barra" role="progressbar" aria-label="Cota de IA usada" aria-valuemin={0} aria-valuemax={100} aria-valuenow={cota.percentual}>
            <div className={cota.percentual >= 90 ? 'cfg-barra-fim' : ''} style={{ width: `${cota.percentual}%` }} />
          </div>
          <p className="ui-nota">
            {numero(cota.usados, 0)} de {numero(cota.limite, 0)} tokens.
            {' '}{cota.renova_em ? `A cota volta a ficar cheia em ${data(cota.renova_em)}.` : 'O ciclo de 30 dias começa na próxima pergunta.'}
          </p>
          {assinatura.plano === 'pro' && cota.percentual >= 80 && (
            <div><Botao tipo="secundario" pequeno para="/planos">Mudar para o Elite, com o triplo da cota</Botao></div>
          )}
        </div>
      )}

      {assinatura.origem === 'kiwify' && assinante && (
        <div className="cfg-linha-botoes">
          {assinatura.renova && <Botao tipo="secundario" pequeno href={assinatura.link_cancelar} target="_blank" rel="noopener noreferrer">Como cancelar</Botao>}
          <Botao tipo="secundario" pequeno href={assinatura.link_reembolso} target="_blank" rel="noopener noreferrer">Como pedir reembolso</Botao>
          <span className="ui-nota">Os dois são feitos na Kiwify, com o e-mail da compra.</span>
        </div>
      )}
    </div>
  );
}

// ── PERFIL ───────────────────────────────────────────────────────────────────

/** Corta a foto num quadrado de 256 px: fica leve e o servidor não recebe imagem gigante. */
async function reduzirFoto(arquivo) {
  const imagem = await createImageBitmap(arquivo).catch(() => { throw new Error('Não conseguimos abrir essa imagem. Use JPG, PNG ou WebP.'); });
  const lado = Math.min(imagem.width, imagem.height);
  const tela = document.createElement('canvas');
  tela.width = 256;
  tela.height = 256;
  tela.getContext('2d').drawImage(imagem, (imagem.width - lado) / 2, (imagem.height - lado) / 2, lado, lado, 0, 0, 256, 256);
  return tela.toDataURL('image/jpeg', 0.85);
}

function Perfil() {
  const { perfil, erro, recarregar } = useConta();
  if (erro && !perfil) return <Falha erro={erro} repetir={recarregar} />;
  return perfil ? <FormularioDePerfil key={perfil.client_id} perfil={perfil} /> : <Carregando />;
}

function FormularioDePerfil({ perfil }) {
  const { clientId, atualizarPerfil } = useConta();
  const [nome, setNome] = useState(perfil.name || '');
  const [foto, setFoto] = useState(perfil.photo_url || null);
  const [erroDaFoto, setErroDaFoto] = useState('');
  const seletor = useRef(null);
  const envio = useEnvio();
  const mudou = nome.trim() !== (perfil.name || '') || foto !== (perfil.photo_url || null);

  const escolher = async (e) => {
    const [arquivo] = e.target.files;
    e.target.value = '';
    if (!arquivo) return;
    setErroDaFoto('');
    try { setFoto(await reduzirFoto(arquivo)); } catch (err) { setErroDaFoto(err.message); }
  };

  const salvar = (e) => {
    e.preventDefault();
    const novo = { name: nome.trim(), photo_url: foto };
    envio.enviar(async () => {
      await api(`/api/perfil/${encodeURIComponent(clientId)}`, { metodo: 'POST', corpo: { ...novo, settings: perfil.settings || {} } });
      atualizarPerfil((p) => ({ ...p, ...novo }));
    }, 'Perfil salvo.');
  };

  return (
    <form className="cfg-pilha" onSubmit={salvar}>
      <div className="cfg-foto">
        <button type="button" className="cfg-avatar" onClick={() => seletor.current.click()} aria-label="Trocar foto">
          {foto ? <img src={foto} alt="" referrerPolicy="no-referrer" /> : <span>{(nome || 'U').slice(0, 1).toUpperCase()}</span>}
          <span className="cfg-avatar-icone"><Camera size={15} aria-hidden="true" /></span>
        </button>
        <input ref={seletor} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={escolher} />
        <div className="cfg-linha-botoes">
          <Botao tipo="secundario" pequeno onClick={() => seletor.current.click()}>{foto ? 'Trocar foto' : 'Escolher foto'}</Botao>
          {foto && <Botao tipo="texto" pequeno onClick={() => setFoto(null)}>Remover</Botao>}
        </div>
      </div>
      {erroDaFoto && <Aviso tipo="erro">{erroDaFoto}</Aviso>}
      <div className="ui-formulario">
        <Campo rotulo="Nome" value={nome} onChange={(e) => setNome(e.target.value)} required minLength={2} maxLength={80} autoComplete="name" />
        <Campo rotulo="E-mail" value={perfil.email || ''} readOnly dica="Para trocar o e-mail, fale com o suporte." />
      </div>
      <Retorno {...envio} />
      <div><Botao type="submit" carregando={envio.isLoading} disabled={!mudou}>Salvar perfil</Botao></div>
    </form>
  );
}

// ── ALERTAS ──────────────────────────────────────────────────────────────────

const CONDICOES = {
  price_drop: { nome: 'Queda no dia', frase: (v) => `Avisar quando cair ${v}% ou mais no dia`, icone: TrendingDown, sufixo: '%', padrao: '3', faixa: [0.1, 50] },
  price_rise: { nome: 'Alta no dia', frase: (v) => `Avisar quando subir ${v}% ou mais no dia`, icone: TrendingUp, sufixo: '%', padrao: '3', faixa: [0.1, 50] },
  volume_spike: { nome: 'Volume acima da média', frase: (v) => `Avisar quando negociar ${v} vezes o volume médio`, icone: BarChart2, sufixo: 'vezes', padrao: '2', faixa: [1, 50] },
  rsi_oversold: { nome: 'RSI baixo', frase: (v) => `Avisar quando o RSI ficar em ${v} ou menos`, icone: Activity, sufixo: '', padrao: '30', faixa: [1, 99] },
  rsi_overbought: { nome: 'RSI alto', frase: (v) => `Avisar quando o RSI ficar em ${v} ou mais`, icone: Activity, sufixo: '', padrao: '70', faixa: [1, 99] },
};

function Alertas() {
  const { clientId } = useConta();
  const { dados: alertas, isLoading, error, executar, definir } = useBusca(async (sinal) => (await api('/api/alertas', { sinal })).alerts);
  const [novo, setNovo] = useState({ ticker: '', condition: 'price_drop', threshold: '3' });
  const [invalido, setInvalido] = useState('');
  const envio = useEnvio();
  const regra = CONDICOES[novo.condition];
  useEffect(() => { executar(); }, [executar]);

  const gravar = (lista, sucesso) => envio.enviar(async () => {
    const enviados = lista.map(({ id, ticker, condition, threshold, active }) => ({ id, ticker, condition, threshold, active: Boolean(active) }));
    await api('/api/alertas/sync', { metodo: 'POST', corpo: { client_id: clientId, alerts: enviados } });
    definir(enviados); // só muda a tela depois que o servidor aceitou
  }, sucesso);

  const adicionar = async (e) => {
    e.preventDefault();
    const ticker = codigoDaB3(novo.ticker);
    const threshold = lerNumero(novo.threshold);
    const [minimo, maximo] = regra.faixa;
    if (!ticker) return setInvalido('Use o código da B3, como PETR4 ou HGLG11.');
    if (!(threshold >= minimo && threshold <= maximo)) return setInvalido(`O valor deve ficar entre ${numero(minimo, minimo < 1 ? 1 : 0)} e ${maximo}.`);
    if (alertas.some((a) => a.ticker === ticker && a.condition === novo.condition && a.threshold === threshold)) return setInvalido('Você já tem esse alerta.');
    setInvalido('');
    if (await gravar([...alertas, { id: crypto.randomUUID(), ticker, condition: novo.condition, threshold, active: true }], `Alerta de ${ticker} criado.`)) {
      setNovo((n) => ({ ...n, ticker: '' }));
    }
    return undefined;
  };

  if (error) return <Falha erro={error} repetir={executar} />;
  if (!alertas) return <Carregando linhas={isLoading ? 2 : 0} />;
  return (
    <div className="cfg-pilha">
      <form className="cfg-alerta-form" onSubmit={adicionar}>
        <Campo rotulo="Ativo" placeholder="PETR4" value={novo.ticker} maxLength={8} autoCapitalize="characters" required
          onChange={(e) => { setNovo({ ...novo, ticker: e.target.value.toUpperCase() }); setInvalido(''); }} />
        <Campo rotulo="Avisar sobre">
          {(atributos) => (
            <select {...atributos} value={novo.condition} onChange={(e) => { setNovo({ ...novo, condition: e.target.value, threshold: CONDICOES[e.target.value].padrao }); setInvalido(''); }}>
              {Object.entries(CONDICOES).map(([id, c]) => <option key={id} value={id}>{c.nome}</option>)}
            </select>
          )}
        </Campo>
        <Campo rotulo="Limite" sufixo={regra.sufixo} inputMode="decimal" value={novo.threshold} maxLength={6} required
          onChange={(e) => { setNovo({ ...novo, threshold: e.target.value }); setInvalido(''); }} />
        <Botao type="submit" icone={Plus} carregando={envio.isLoading}>Criar</Botao>
      </form>
      {invalido ? <Aviso tipo="erro">{invalido}</Aviso> : <Retorno {...envio} />}

      {alertas.length === 0
        ? <p className="cfg-vazio">Nenhum alerta ainda. Crie o primeiro acima.</p>
        : (
          <ul className="ui-lista">
            {alertas.map((a) => {
              const c = CONDICOES[a.condition];
              const Icone = c.icone;
              return (
                <li key={a.id} className={`cfg-alerta ${a.active ? '' : 'cfg-pausado'}`}>
                  <Icone size={18} aria-hidden="true" />
                  <div><strong>{a.ticker}</strong><span>{c.frase(numero(a.threshold, a.threshold % 1 ? 1 : 0))}</span></div>
                  <button type="button" role="switch" aria-checked={Boolean(a.active)} aria-label={`Alerta de ${a.ticker} ligado`} className={`cfg-toggle ${a.active ? 'on' : ''}`}
                    disabled={envio.isLoading} onClick={() => gravar(alertas.map((x) => (x.id === a.id ? { ...x, active: !x.active } : x)), '')} />
                  <BotaoApagar rotulo={`Apagar alerta de ${a.ticker}`} disabled={envio.isLoading} aoConfirmar={() => gravar(alertas.filter((x) => x.id !== a.id), 'Alerta apagado.')} />
                </li>
              );
            })}
          </ul>
        )}
      <p className="ui-nota">
        Conferimos os alertas a cada 15 minutos nos dias de pregão, e cada um avisa no máximo uma vez por dia. O aviso aparece no sino, na hora
        se o site estiver aberto ou na próxima visita. As cotações podem ter atraso.
      </p>
    </div>
  );
}

// ── SENHA ────────────────────────────────────────────────────────────────────

function Senha() {
  const { perfil, entrar } = useConta();
  const [campos, setCampos] = useState({ atual: '', nova: '', repetida: '' });
  const envio = useEnvio();
  const mudar = (chave) => (e) => setCampos((c) => ({ ...c, [chave]: e.target.value }));
  const diferente = campos.repetida && campos.nova !== campos.repetida ? 'As senhas não são iguais.' : '';

  if (!perfil) return <Carregando />;
  if (!perfil.tem_senha) {
    return <Aviso tipo="info">Você entra pelo Google e não precisa de senha.</Aviso>;
  }

  const salvar = async (e) => {
    e.preventDefault();
    if (campos.nova !== campos.repetida) return;
    const certo = await envio.enviar(async () => {
      const sessao = await api('/api/auth/alterar-senha', { metodo: 'POST', corpo: { senha_atual: campos.atual, senha_nova: campos.nova } });
      entrar(sessao);
    }, 'Senha alterada. As sessões em outros aparelhos foram encerradas.');
    if (certo) setCampos({ atual: '', nova: '', repetida: '' });
  };

  return (
    <form className="cfg-pilha" onSubmit={salvar}>
      <div className="ui-formulario">
        <CampoSenha rotulo="Senha atual" value={campos.atual} onChange={mudar('atual')} required autoComplete="current-password" />
        <CampoSenha rotulo="Nova senha" value={campos.nova} onChange={mudar('nova')} required minLength={8} autoComplete="new-password" dica="Pelo menos 8 caracteres, com letra e número." />
        <CampoSenha rotulo="Repita a nova senha" value={campos.repetida} onChange={mudar('repetida')} required autoComplete="new-password" erro={diferente} />
      </div>
      <Retorno {...envio} />
      <div><Botao type="submit" carregando={envio.isLoading} disabled={Boolean(diferente)}>Trocar senha</Botao></div>
    </form>
  );
}

// ── APARÊNCIA ────────────────────────────────────────────────────────────────

function Aparencia() {
  const { theme, setTheme } = useTheme();
  return (
    <div className="cfg-temas" role="radiogroup" aria-label="Tema">
      {[['dark', 'Escuro', Moon], ['light', 'Claro', Sun]].map(([id, nome, Icone]) => (
        <button key={id} type="button" role="radio" aria-checked={theme === id} className={`cfg-tema ${theme === id ? 'active' : ''}`} onClick={() => setTheme(id)}>
          <span className={`cfg-amostra cfg-amostra-${id}`}><i /><i /><i /></span>
          <span className="cfg-tema-nome"><Icone size={16} aria-hidden="true" /> {nome}</span>
        </button>
      ))}
    </div>
  );
}

// ── MEUS DADOS ───────────────────────────────────────────────────────────────

function MeusDados() {
  const { perfil, assinatura, sair } = useConta();
  const navegar = useNavigate();
  const exportacao = useEnvio();
  const exclusao = useEnvio();
  const [aberto, setAberto] = useState(false);
  const [confirmacao, setConfirmacao] = useState('');
  const [ciente, setCiente] = useState(false);
  const temSenha = perfil?.tem_senha;

  const baixar = () => exportacao.enviar(async () => {
    const dados = await api('/api/conta/exportar');
    const url = URL.createObjectURL(new Blob([JSON.stringify(dados, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'meus-dados-investoria.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, 'Arquivo baixado.');

  const excluir = async (e) => {
    e.preventDefault();
    const certo = await exclusao.enviar(() => api('/api/conta/excluir', {
      metodo: 'POST',
      corpo: { senha: temSenha ? confirmacao : '', email: temSenha ? '' : confirmacao, ciente_da_assinatura: ciente },
    }), '');
    if (certo) {
      await sair();
      navegar('/landing', { replace: true });
    }
  };

  return (
    <div className="cfg-pilha">
      <div className="cfg-plano">
        <div><strong>Baixar meus dados</strong><p>Um arquivo com perfil, carteira, alertas, conversas, análises e documentos.</p></div>
        <Botao tipo="secundario" icone={Download} carregando={exportacao.isLoading} onClick={baixar}>Baixar</Botao>
      </div>
      <Retorno {...exportacao} />

      <div className="cfg-plano">
        <div><strong>Excluir conta</strong><p>Apaga tudo de forma definitiva. Não dá para desfazer.</p></div>
        {!aberto && <Botao tipo="perigo" icone={Trash2} onClick={() => setAberto(true)}>Excluir conta</Botao>}
      </div>
      {aberto && (
        <form className="cfg-excluir" onSubmit={excluir}>
          {assinatura?.renova && (
            <>
              <Aviso tipo="atencao" titulo="Sua assinatura continua sendo cobrada">
                Excluir a conta não cancela a cobrança. <a href={assinatura.link_cancelar} target="_blank" rel="noopener noreferrer">Cancele na Kiwify</a> antes.
              </Aviso>
              <label className="ui-marcar">
                <input type="checkbox" checked={ciente} onChange={(e) => setCiente(e.target.checked)} required />
                <span>Já cancelei, ou entendo que a cobrança continua.</span>
              </label>
            </>
          )}
          {temSenha
            ? <CampoSenha rotulo="Digite sua senha para confirmar" value={confirmacao} onChange={(e) => setConfirmacao(e.target.value)} required autoComplete="current-password" />
            : <Campo rotulo={`Digite ${perfil?.email} para confirmar`} type="email" value={confirmacao} onChange={(e) => setConfirmacao(e.target.value)} required autoComplete="off" />}
          <Retorno {...exclusao} />
          <div className="cfg-linha-botoes">
            <Botao type="submit" tipo="perigo" carregando={exclusao.isLoading}>Excluir para sempre</Botao>
            <Botao tipo="texto" onClick={() => { setAberto(false); setConfirmacao(''); }}>Desistir</Botao>
          </div>
        </form>
      )}
    </div>
  );
}

// ── PÁGINA ───────────────────────────────────────────────────────────────────

const CONTEUDO = {
  assinatura: ['Assinatura', 'Seu plano, a renovação e quanto da IA você já usou.', Assinatura],
  perfil: ['Perfil', null, Perfil],
  alertas: ['Alertas', 'Seja avisado quando um ativo se mexer.', Alertas],
  senha: ['Senha', null, Senha],
  aparencia: ['Aparência', null, Aparencia],
  dados: ['Meus dados', 'Leve seus dados com você ou apague a conta.', MeusDados],
};

export default function Settings() {
  const { hash } = useLocation();
  useEffect(() => { document.getElementById(hash.slice(1))?.scrollIntoView(); }, [hash]);

  return (
    <Pagina icone={Engrenagem} titulo="Configurações">
      <div className="cfg-layout">
        <nav className="cfg-nav" aria-label="Seções">
          {SECOES.map(([id, nome, Icone]) => <a key={id} href={`#${id}`}><Icone size={16} aria-hidden="true" /> {nome}</a>)}
        </nav>
        <div className="cfg-secoes">
          {SECOES.map(([id]) => {
            const [titulo, descricao, Conteudo] = CONTEUDO[id];
            return <Cartao key={id} id={id} titulo={titulo} descricao={descricao}><Conteudo /></Cartao>;
          })}
        </div>
      </div>
    </Pagina>
  );
}
