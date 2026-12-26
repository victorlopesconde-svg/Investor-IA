import { ResponsiveContainer } from 'recharts';
import './Grafico.css';

/** Eixos, grade e cursor iguais em todos os gráficos. */
/* eslint-disable react-refresh/only-export-components */
export const EIXO = { stroke: 'var(--text-muted)', tick: { fill: 'var(--text-secondary)', fontSize: 12 }, tickLine: false, axisLine: false };
export const GRADE = { stroke: 'var(--chart-grid)', vertical: false };
export const CURSOR = { stroke: 'var(--border-light)', strokeWidth: 1 };
/* eslint-enable react-refresh/only-export-components */

/** Risquinho da cor da série. O nome ao lado fica na cor do texto, para ser legível em qualquer tema. */
export function Amostra({ cor, tracejada, barra }) {
  return (
    <svg className="gr-amostra" viewBox="0 0 16 10" width="16" height="10" aria-hidden="true">
      {barra
        ? <rect x="3" width="10" height="10" rx="2" fill={cor} />
        : <line x1="0" y1="5" x2="16" y2="5" stroke={cor} strokeWidth="2.5" strokeDasharray={tracejada ? '4 3' : undefined} />}
    </svg>
  );
}

/**
 * Moldura de gráfico: legenda, desenho e a mesma informação em tabela.
 * `series`: [{ nome, cor, valor?, tracejada?, barra? }] — `tabela`: { colunas: [], linhas: [[]] }
 */
export default function Grafico({ descricao, series = [], tamanho = 'normal', tabela, children }) {
  return (
    <figure className="gr-figura">
      {series.length > 0 && (
        <ul className="gr-legenda">
          {series.map((s) => (
            <li key={s.nome}><Amostra {...s} /> {s.nome}{s.valor && <strong>{s.valor}</strong>}</li>
          ))}
        </ul>
      )}
      <div className={`gr-area gr-area-${tamanho}`} role="group" aria-label={descricao}>
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 320, height: 200 }}>{children}</ResponsiveContainer>
      </div>
      {tabela && (
        <details className="gr-tabela">
          <summary>Ver os números em tabela</summary>
          <div className="ui-tabela-caixa">
            <table className="ui-tabela">
              <thead><tr>{tabela.colunas.map((c) => <th key={c}>{c}</th>)}</tr></thead>
              <tbody>{tabela.linhas.map((l) => <tr key={l[0]}>{l.map((c, i) => <td key={tabela.colunas[i]}>{c}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </details>
      )}
    </figure>
  );
}

/** Caixa que segue o mouse. `linhas(ponto)` devolve [{ nome, valor, cor? }]. */
export function Dica({ active, payload, label, titulo, linhas }) {
  const ponto = payload?.[0]?.payload;
  if (!active || !ponto) return null;
  return (
    <div className="gr-dica">
      <strong>{titulo ? titulo(ponto) : label}</strong>
      {linhas(ponto).filter(Boolean).map((l) => (
        <div key={l.nome}>{l.cor && <Amostra {...l} />}<span>{l.nome}</span><b>{l.valor}</b></div>
      ))}
    </div>
  );
}
