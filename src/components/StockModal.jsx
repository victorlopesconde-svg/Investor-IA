import { ArrowRight, ExternalLink } from 'lucide-react';
import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { recursoDaRota } from '../config/recursos';
import { useBusca } from '../hooks/useBusca';
import { api } from '../lib/api';
import { data as formatarData } from '../lib/formato';
import Janela from './Janela';
import { Carregando, Falha } from './ui';
import './StockModal.css';

/** Cada número com a pergunta que ele responde: a ficha serve também para quem está começando. */
const GRUPOS = [
  ['Preço', [
    ['pl', 'P/L', 'Anos de lucro para pagar o preço'],
    ['pvp', 'P/VP', 'Preço em relação ao patrimônio'],
    ['ev_ebitda', 'EV/EBITDA', 'Valor com dívida ÷ geração de caixa'],
  ]],
  ['Rentabilidade', [
    ['roe', 'ROE', 'Lucro sobre o patrimônio'],
    ['roa', 'ROA', 'Lucro sobre tudo o que ela tem'],
    ['margem_liquida', 'Margem líquida', 'Lucro para cada R$ 100 vendidos'],
    ['margem_bruta', 'Margem bruta', 'Sobra depois do custo do produto'],
  ]],
  ['Tamanho e resultado', [
    ['market_cap', 'Valor de mercado', 'Preço de todas as ações'],
    ['receita', 'Receita', 'Vendas em 12 meses'],
    ['lucro_liquido', 'Lucro líquido', 'Em 12 meses'],
    ['ebitda', 'EBITDA', 'Geração de caixa em 12 meses'],
  ]],
  ['Dívida, dividendos e risco', [
    ['divida_bruta', 'Dívida bruta', 'Tudo o que ela deve'],
    ['caixa', 'Caixa', 'Dinheiro disponível'],
    ['dividend_yield', 'Dividend yield', 'Dividendos ÷ preço'],
    ['beta', 'Beta', 'Quanto balança perto do mercado'],
  ]],
];

const temDado = (v) => v && v !== '—' && v !== 'N/A';

export default function StockModal({ ticker, onClose }) {
  const { dados, error, executar } = useBusca((sinal, t) => api(`/api/acao/${encodeURIComponent(t)}`, { sinal }));
  useEffect(() => { executar(ticker); }, [executar, ticker]);
  const ind = dados?.indicadores;
  const noticias = dados?.fatos_relevantes || [];
  const continuar = ['/preco-justo', '/analise-tecnica', '/insights', '/dois-lados'].map(recursoDaRota);

  return (
    <Janela
      lateral titulo={`Ficha de ${ticker}`} aoFechar={onClose}
      topo={(
        <div className="sm-topo">
          <span className="sm-codigo">{ticker}</span>
          {ind && (
            <>
              <h2>{ind.nome || ticker}</h2>
              {temDado(ind.setor) && <span className="sm-setor">{ind.setor}</span>}
              <div className="sm-preco">
                <strong>{ind.preco_atual}</strong>
                {temDado(ind.variacao_dia) && <span className={ind.variacao_positiva ? 'ui-lucro' : 'ui-perda'}>{ind.variacao_dia}</span>}
              </div>
            </>
          )}
        </div>
      )}
    >
      <Falha erro={error} repetir={() => executar(ticker)} />
      {!dados && !error && <Carregando linhas={6} texto={`Buscando ${ticker}…`} />}
      {ind && (
        <>
          <nav className="sm-continuar" aria-label="Continuar a análise">
            {continuar.map((r) => (
              <Link key={r.rota} to={`${r.rota}?ativo=${encodeURIComponent(ticker)}`} onClick={onClose}>{r.nome} <ArrowRight size={14} aria-hidden="true" /></Link>
            ))}
          </nav>
          {GRUPOS.map(([titulo, itens]) => {
            const comDado = itens.filter(([chave]) => temDado(ind[chave]));
            return comDado.length > 0 && (
              <section key={titulo} className="sm-grupo">
                <h3>{titulo}</h3>
                <dl>
                  {comDado.map(([chave, nome, explicacao]) => (
                    <div key={chave}><dt>{nome}<small>{explicacao}</small></dt><dd>{ind[chave]}</dd></div>
                  ))}
                </dl>
              </section>
            );
          })}
          <section className="sm-grupo">
            <h3>Notícias recentes</h3>
            {noticias.length === 0 ? <p className="ui-nota">Nenhuma notícia encontrada agora.</p> : (
              <ul className="sm-noticias">
                {noticias.map((n) => (
                  <li key={n.url}>
                    <a href={n.url} target="_blank" rel="noopener noreferrer">
                      <span>{n.titulo} <ExternalLink size={12} aria-hidden="true" /></span>
                      <small>{[n.fonte, n.data && formatarData(n.data)].filter(Boolean).join(', ')}</small>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <p className="ui-nota">Dados do Yahoo Finance, que podem ter atraso ou erro. Confira no site da empresa antes de decidir.</p>
        </>
      )}
    </Janela>
  );
}
