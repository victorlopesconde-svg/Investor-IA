import './Barras.css';

/**
 * Barras horizontais com nome e valor escritos ao lado. Uma cor só: o que se compara é o tamanho.
 * `itens`: [{ nome, valor, texto, detalhe?, destaque? }]
 * `total`: use quando os valores são partes de um todo. A barra cheia passa a valer esse total e o
 * trilho aparece; sem ele, a barra mais comprida é a do maior valor.
 */
export default function Barras({ rotulo, itens, total }) {
  const cheia = total ?? Math.max(0, ...itens.map((i) => i.valor || 0));
  return (
    <ul className={`barras ${total ? 'barras-com-trilho' : ''}`} aria-label={rotulo}>
      {itens.map((i) => (
        <li key={i.id ?? i.nome} className={i.destaque ? 'barras-destaque' : ''}>
          <span className="barras-nome">{i.nome}</span>
          <span className="barras-valor">{i.texto}</span>
          <span className="barras-trilho" aria-hidden="true">
            <span style={{ width: `${cheia ? Math.min(100, (Math.max(0, i.valor || 0) / cheia) * 100) : 0}%` }} />
          </span>
          {i.detalhe && <span className="barras-detalhe">{i.detalhe}</span>}
        </li>
      ))}
    </ul>
  );
}
