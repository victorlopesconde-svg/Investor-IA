import { AlertTriangle, CheckCircle2, Info, Loader2, Minus, RefreshCw, Trash2, TrendingDown, TrendingUp } from 'lucide-react';
import { useEffect, useId, useState } from 'react';
import { Link } from 'react-router-dom';
import { comSinal, pct } from '../lib/formato';

/** Moldura de toda tela: cabeçalho fixo e conteúdo com rolagem. */
export function Pagina({ icone: Icone, titulo, resumo, acoes, largura = 'normal', children }) {
  useEffect(() => { document.title = `${titulo} · InvestorIA`; }, [titulo]);
  return (
    <div className="ui-pagina">
      <header className="ui-cabecalho">
        {Icone && <span className="ui-cabecalho-icone"><Icone size={22} aria-hidden="true" /></span>}
        <div className="ui-cabecalho-texto">
          <h1>{titulo}</h1>
          {resumo && <p>{resumo}</p>}
        </div>
        {acoes && <div className="ui-cabecalho-acoes">{acoes}</div>}
      </header>
      <div className="ui-rolagem">
        <div className={`ui-conteudo ui-conteudo-${largura}`}>{children}</div>
      </div>
    </div>
  );
}

export function Cartao({ titulo, descricao, acoes, className = '', children, ...props }) {
  return (
    <section className={`ui-cartao ${className}`} {...props}>
      {(titulo || acoes) && (
        <div className="ui-cartao-topo">
          <div>
            {titulo && <h2>{titulo}</h2>}
            {descricao && <p>{descricao}</p>}
          </div>
          {acoes && <div className="ui-cartao-acoes">{acoes}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

/** `tipo`: primario | secundario | perigo | texto. Com `para`, vira link. */
export function Botao({ tipo = 'primario', carregando = false, icone: Icone, para, href, pequeno, disabled, children, className = '', ...props }) {
  const classes = `ui-botao ui-botao-${tipo} ${pequeno ? 'ui-botao-pequeno' : ''} ${className}`;
  const dentro = (
    <>
      {carregando ? <Loader2 size={16} className="ui-girando" aria-hidden="true" /> : Icone && <Icone size={16} aria-hidden="true" />}
      {children}
    </>
  );
  if (para) return <Link to={para} className={classes} {...props}>{dentro}</Link>;
  if (href) return <a href={href} className={classes} {...props}>{dentro}</a>;
  return <button type="button" className={classes} disabled={carregando || disabled} {...props}>{dentro}</button>;
}

/** Lixeira que pede um segundo clique: apagar não tem volta. */
export function BotaoApagar({ rotulo, disabled, aoConfirmar }) {
  const [confirmando, setConfirmando] = useState(false);
  useEffect(() => {
    if (!confirmando) return undefined;
    const tempo = setTimeout(() => setConfirmando(false), 4000);
    return () => clearTimeout(tempo);
  }, [confirmando]);
  return (
    <button
      type="button" className={`ui-apagar ${confirmando ? 'ui-apagar-confirmar' : ''}`} disabled={disabled}
      aria-label={confirmando ? `Confirmar: ${rotulo}` : rotulo}
      onBlur={() => setConfirmando(false)}
      onClick={() => { if (confirmando) aoConfirmar(); setConfirmando(!confirmando); }}
    >
      {confirmando ? 'Apagar?' : <Trash2 size={16} aria-hidden="true" />}
    </button>
  );
}

/** Campo com rótulo ligado ao input e mensagem de erro lida por leitores de tela. */
export function Campo({ rotulo, dica, erro, prefixo, sufixo, className = '', children, ...props }) {
  const id = useId();
  const descricao = erro || dica;
  const atributos = { id, 'aria-invalid': erro ? true : undefined, 'aria-describedby': descricao ? `${id}-d` : undefined };
  return (
    <div className={`ui-campo ${className}`}>
      <label htmlFor={id}>{rotulo}</label>
      <div className={`ui-entrada ${erro ? 'ui-entrada-erro' : ''}`}>
        {prefixo && <span className="ui-afixo">{prefixo}</span>}
        {children ? children(atributos) : <input {...atributos} {...props} />}
        {sufixo && <span className="ui-afixo">{sufixo}</span>}
      </div>
      {descricao && <span id={`${id}-d`} className={erro ? 'ui-campo-erro' : 'ui-campo-dica'}>{descricao}</span>}
    </div>
  );
}

const ICONE_DO_AVISO = { erro: AlertTriangle, atencao: AlertTriangle, sucesso: CheckCircle2, info: Info };

/** `tipo`: erro | atencao | sucesso | info. */
export function Aviso({ tipo = 'info', titulo, children, acoes }) {
  const Icone = ICONE_DO_AVISO[tipo];
  return (
    <div className={`ui-aviso ui-aviso-${tipo}`} role={tipo === 'erro' ? 'alert' : 'status'}>
      <Icone size={18} aria-hidden="true" />
      <div className="ui-aviso-texto">
        {titulo && <strong>{titulo}</strong>}
        <div>{children}</div>
      </div>
      {acoes && <div className="ui-aviso-acoes">{acoes}</div>}
    </div>
  );
}

/** Erro de uma busca, com botão para repetir. */
export function Falha({ erro, repetir }) {
  if (!erro) return null;
  return (
    <Aviso tipo="erro" acoes={repetir && <Botao tipo="secundario" pequeno icone={RefreshCw} onClick={repetir}>Tentar de novo</Botao>}>
      {erro.message}
    </Aviso>
  );
}

export function Vazio({ icone: Icone, titulo, children, acoes }) {
  return (
    <div className="ui-vazio">
      {Icone && <Icone size={36} aria-hidden="true" />}
      <h2>{titulo}</h2>
      {children && <p>{children}</p>}
      {acoes && <div className="ui-vazio-acoes">{acoes}</div>}
    </div>
  );
}

export function Carregando({ texto = 'Carregando…', linhas = 0 }) {
  if (!linhas) return <div className="ui-carregando" role="status"><Loader2 size={20} className="ui-girando" aria-hidden="true" /> {texto}</div>;
  return (
    <div className="ui-esqueleto" role="status" aria-label={texto}>
      {Array.from({ length: linhas }, (_, i) => <div key={i} className="ui-esqueleto-linha" />)}
    </div>
  );
}

/** Ganho ou perda: cor, sinal e seta juntos, porque só a cor não basta para quem é daltônico. */
export function Variacao({ valor, formatar = (v) => pct(v), icone = true }) {
  if (typeof valor !== 'number' || !Number.isFinite(valor)) return <span className="ui-neutro">—</span>;
  const Icone = valor > 0 ? TrendingUp : valor < 0 ? TrendingDown : Minus;
  return (
    <span className={`ui-variacao ${valor > 0 ? 'ui-lucro' : valor < 0 ? 'ui-perda' : 'ui-neutro'}`}>
      {icone && <Icone size={14} aria-hidden="true" />}
      {comSinal(valor, formatar)}
    </span>
  );
}

/** Um número em destaque. */
export function Indicador({ rotulo, valor, detalhe, dica }) {
  return (
    <div className="ui-indicador" title={dica}>
      <span className="ui-indicador-rotulo">{rotulo}</span>
      <span className="ui-indicador-valor">{valor}</span>
      {detalhe && <span className="ui-indicador-detalhe">{detalhe}</span>}
    </div>
  );
}

/** Escolha única entre poucas opções (período, mensal/anual, abas). */
export function Segmentos({ rotulo, opcoes, valor, aoMudar }) {
  return (
    <div className="ui-segmentos" role="radiogroup" aria-label={rotulo}>
      {opcoes.map((o) => (
        <button
          key={o.id} type="button" role="radio" aria-checked={valor === o.id}
          className={valor === o.id ? 'ui-segmento-ativo' : ''} onClick={() => aoMudar(o.id)}
        >
          {o.nome}
        </button>
      ))}
    </div>
  );
}
