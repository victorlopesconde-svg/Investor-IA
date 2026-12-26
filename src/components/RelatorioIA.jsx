import { Clock, RefreshCw, Sparkles } from 'lucide-react';
import { dataHora } from '../lib/formato';
import { Botao, Cartao } from './ui';
import './RelatorioIA.css';

/** Argumentos da IA, cada um com os números que o sustentam (o servidor descarta os que não têm). */
export function Argumentos({ itens, fatos }) {
  const texto = Object.fromEntries(fatos.map((f) => [f.id, f.texto]));
  return (
    <ul className="rel-argumentos">
      {itens.map((a) => (
        <li key={a.titulo}>
          <h3>{a.titulo}</h3>
          <p>{a.argumento}</p>
          <details>
            <summary>Números usados</summary>
            <ul>{a.fatos.map((id) => texto[id] && <li key={id}>{texto[id]}</li>)}</ul>
          </details>
        </li>
      ))}
    </ul>
  );
}

export function Frases({ titulo, itens, icone: Icone }) {
  if (!itens?.length) return null;
  return (
    <Cartao titulo={titulo}>
      <ul className="rel-frases">{itens.map((f) => <li key={f}>{Icone && <Icone size={17} aria-hidden="true" />}<span>{f}</span></li>)}</ul>
    </Cartao>
  );
}

export function EsperandoIA({ children }) {
  return (
    <div className="rel-espera" role="status">
      <span><Sparkles size={26} aria-hidden="true" /></span>
      <strong>{children}</strong>
      <p>Costuma levar menos de um minuto. Se você sair desta página, a análise fica guardada em &quot;Anteriores&quot;.</p>
    </div>
  );
}

export function RodapeDoRelatorio({ relatorio, refazer, isLoading }) {
  return (
    <footer className="rel-rodape">
      <span><Clock size={14} aria-hidden="true" /> Feito em {dataHora(relatorio.criado_em)}{relatorio.reaproveitado && '. Reaproveitamos esta análise e não gastamos sua cota'}</span>
      {refazer && <Botao tipo="texto" pequeno icone={RefreshCw} carregando={isLoading} onClick={refazer}>Refazer com dados de agora</Botao>}
      <p className="ui-nota">{relatorio.conteudo.aviso}</p>
    </footer>
  );
}

export function Anteriores({ itens, atual, abrir, nome }) {
  if (!itens.length) return null;
  return (
    <Cartao titulo="Anteriores" descricao="Reabrir não gasta sua cota">
      <ul className="rel-anteriores">
        {itens.slice(0, 12).map((r) => (
          <li key={r.id}>
            <button type="button" disabled={r.id === atual} onClick={() => abrir(r.id)}><strong>{nome ? nome(r) : r.ref}</strong><small>{dataHora(r.criado_em)}</small></button>
          </li>
        ))}
      </ul>
    </Cartao>
  );
}
