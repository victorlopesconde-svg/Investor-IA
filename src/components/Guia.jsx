import { ArrowRight } from 'lucide-react';
import { recursoDaRota } from '../config/recursos';
import { Botao, Cartao, Pagina } from './ui';
import './Guia.css';

/** Aula de uma ferramenta: passos numerados e, no fim, o convite para usar. */
export default function Guia({ rota, titulo, resumo, children }) {
  const recurso = recursoDaRota(rota);
  return (
    <Pagina icone={recurso.icone} titulo={titulo} resumo={resumo} largura="estreito" acoes={<Botao pequeno para={rota}>Abrir a ferramenta</Botao>}>
      <div className="guia">{children}</div>
      <Cartao className="guia-fim">
        <h2>Agora é com você</h2>
        <Botao icone={ArrowRight} para={`${rota}?ativo=PETR4`}>Ver um exemplo com PETR4</Botao>
      </Cartao>
    </Pagina>
  );
}

export function Passo({ titulo, children }) {
  return (
    <section className="ui-cartao guia-passo">
      <h2>{titulo}</h2>
      <div className="guia-texto">{children}</div>
    </section>
  );
}

/** Lista de termos com explicação: [[termo, explicação]]. */
export function Termos({ itens }) {
  return <dl className="guia-termos">{itens.map(([termo, texto]) => <div key={termo}><dt>{termo}</dt><dd>{texto}</dd></div>)}</dl>;
}

export function Cuidado({ children }) {
  return <p className="guia-cuidado">{children}</p>;
}
