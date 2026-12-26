import { BookOpen, FlaskConical } from 'lucide-react';
import { useState } from 'react';
import { CartesianGrid, ComposedChart, Line, LineChart, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts';
import BuscaAtivo from '../components/BuscaAtivo';
import Grafico, { CURSOR, Dica, EIXO, GRADE } from '../components/Grafico';
import { Aviso, Botao, Campo, Carregando, Cartao, Falha, Indicador, Pagina, Segmentos, Variacao } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useAtivoDaUrl } from '../hooks/useAtivoDaUrl';
import { useBusca } from '../hooks/useBusca';
import { useCampos } from '../hooks/useCampos';
import { api } from '../lib/api';
import { data, moeda, moedaDoEixo, numero, pct } from '../lib/formato';
import './Backtesting.css';

const PERIODOS = [{ id: '1y', nome: '1 ano' }, { id: '2y', nome: '2 anos' }, { id: '5y', nome: '5 anos' }];
const COR_ESTRATEGIA = 'var(--chart-1)';
const COR_GUARDAR = 'var(--chart-2)';

const ESTRATEGIAS = [
  {
    id: 'ma_crossover', nome: 'Cruzamento de médias', texto: 'Compra quando a média curta passa para cima da longa e vende quando volta para baixo.',
    campos: [['fast_ma', 'Média curta', 'dias'], ['slow_ma', 'Média longa', 'dias']],
    linhas: [['fast_ma', 'Média curta', 'var(--chart-media-curta)'], ['slow_ma', 'Média longa', 'var(--chart-media-longa)']],
  },
  {
    id: 'rsi', nome: 'RSI', texto: 'Compra depois de uma queda muito rápida e vende depois de uma alta muito rápida.',
    campos: [['rsi_period', 'Período', 'dias'], ['rsi_oversold', 'Compra com RSI abaixo de', ''], ['rsi_overbought', 'Vende com RSI acima de', '']],
    linhas: [],
  },
  {
    id: 'bollinger', nome: 'Bandas de Bollinger', texto: 'Compra quando o preço fura a banda de baixo e vende quando fura a de cima.',
    campos: [['bb_period', 'Período', 'dias'], ['bb_std', 'Largura das bandas', 'desvios']],
    linhas: [['bb_upper', 'Banda de cima', 'var(--chart-banda)', true], ['bb_lower', 'Banda de baixo', 'var(--chart-banda)', true]],
  },
];

const mesAno = (d) => `${d.slice(5, 7)}/${d.slice(2, 4)}`;

/** Seta para cima na compra e para baixo na venda, abaixo e acima da linha do preço. */
function Marca({ cx, cy, payload }) {
  if (!payload?.signal || !Number.isFinite(cy)) return null;
  const compra = payload.signal === 1;
  const y = cy + (compra ? 14 : -14);
  const ponta = compra ? -9 : 9;
  return <path d={`M${cx} ${y + ponta}L${cx - 6} ${y}L${cx + 6} ${y}Z`} fill={compra ? 'var(--signal-profit)' : 'var(--signal-loss)'} stroke="var(--bg-secondary)" strokeWidth="1.5" />;
}

/** Junta cada compra com a venda que a fechou. */
function operacoes(trades) {
  const lista = [];
  for (const t of trades) {
    if (t.type === 'compra') lista.push({ compra: t });
    else if (lista.length) lista.at(-1).venda = t;
  }
  return lista.reverse();
}

function Resultado({ d, estrategia: e }) {
  const m = d.metrics;
  const diferenca = m.total_return - m.bh_return;
  const venceu = diferenca > 0;
  const lista = operacoes(d.trades);
  const pontos = d.equity_curve;

  return (
    <>
      <Aviso tipo="info" titulo={m.num_trades === 0 ? 'A regra não comprou nenhuma vez' : `A estratégia rendeu ${pct(m.total_return, { casas: 1, sinal: true })} e só comprar e guardar rendeu ${pct(m.bh_return, { casas: 1, sinal: true })}`}>
        {m.num_trades === 0 ? 'O preço não passou pelas condições escolhidas neste período. Mude os números ou aumente o período.' : (
          <>
            {venceu ? 'Neste período, seguir a regra foi melhor que não fazer nada.' : 'Neste período, dava menos trabalho e mais resultado comprar no primeiro dia e guardar.'}
            {m.num_trades < 10 && ` Foram só ${m.num_trades} ${m.num_trades === 1 ? 'operação' : 'operações'}: pode ter sido sorte ou azar.`}
          </>
        )}
      </Aviso>

      <div className="ui-indicadores bt-indicadores">
        <Indicador rotulo="Capital no fim" valor={moeda(m.final_equity, 0)} detalhe={`Guardando: ${moeda(m.bh_final, 0)}`} />
        <Indicador rotulo="Rendimento por ano" valor={pct(m.annualized_return, { casas: 1, sinal: true })} detalhe="Média composta" />
        <Indicador rotulo="Maior queda no caminho" valor={pct(-m.max_drawdown, { casas: 1 })} detalhe={`Guardando: ${pct(-m.bh_max_drawdown, { casas: 1 })}`} />
        <Indicador rotulo="Operações com lucro" valor={m.num_trades ? pct(m.win_rate, { casas: 0 }) : '—'} detalhe={`${m.num_trades} no total`} />
        <Indicador rotulo="Ganhos ÷ perdas" valor={!m.num_trades ? '—' : m.profit_factor >= 999 ? 'Sem perdas' : numero(m.profit_factor)} detalhe="Acima de 1, ganhou mais do que perdeu" />
        <Indicador rotulo="Índice de Sharpe" valor={numero(m.sharpe_ratio)} detalhe="Retorno para cada unidade de oscilação" />
      </div>

      <Cartao titulo="Evolução do dinheiro" descricao={`${moeda(m.initial_capital, 0)} em ${d.ticker}, com dividendos reinvestidos`}>
        <Grafico
          descricao="Capital da estratégia e de comprar e guardar"
          series={[
            { nome: 'Estratégia', cor: COR_ESTRATEGIA, valor: pct(m.total_return, { casas: 1, sinal: true }) },
            { nome: 'Comprar e guardar', cor: COR_GUARDAR, valor: pct(m.bh_return, { casas: 1, sinal: true }) },
          ]}
          tabela={{
            colunas: ['Data', 'Estratégia', 'Comprar e guardar'],
            linhas: pontos.filter((_, i) => i % 21 === 0 || i === pontos.length - 1).map((p) => [data(p.date), moeda(p.equity, 0), moeda(p.bh_equity, 0)]),
          }}
        >
          <LineChart data={pontos} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid {...GRADE} />
            <XAxis dataKey="date" {...EIXO} minTickGap={48} tickFormatter={mesAno} />
            <YAxis {...EIXO} width={78} domain={['auto', 'auto']} tickFormatter={moedaDoEixo} />
            <ReferenceLine y={m.initial_capital} stroke="var(--border-light)" />
            <Tooltip cursor={CURSOR} content={<Dica titulo={(p) => data(p.date)} linhas={(p) => [{ nome: 'Estratégia', cor: COR_ESTRATEGIA, valor: moeda(p.equity, 0) }, { nome: 'Comprar e guardar', cor: COR_GUARDAR, valor: moeda(p.bh_equity, 0) }]} />} />
            <Line dataKey="bh_equity" stroke={COR_GUARDAR} strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line dataKey="equity" stroke={COR_ESTRATEGIA} strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart>
        </Grafico>
      </Cartao>

      {m.num_trades > 0 && (
        <>
          <Cartao titulo="Onde a regra comprou e vendeu" descricao="Seta para cima é compra, seta para baixo é venda">
            <Grafico
              descricao={`Preço de ${d.ticker} com compras e vendas`}
              series={[{ nome: 'Preço', cor: 'var(--text-secondary)' }, ...e.linhas.map(([, nome, cor, tracejada]) => ({ nome, cor, tracejada }))]}
            >
              <ComposedChart data={pontos} margin={{ top: 18, right: 12, bottom: 10, left: 0 }}>
                <CartesianGrid {...GRADE} />
                <XAxis dataKey="date" {...EIXO} minTickGap={48} tickFormatter={mesAno} />
                <YAxis {...EIXO} width={56} domain={['auto', 'auto']} tickFormatter={(v) => numero(v, v % 1 ? 2 : 0)} />
                <Tooltip cursor={CURSOR} content={(
                  <Dica
                    titulo={(p) => data(p.date)}
                    linhas={(p) => [
                      { nome: 'Preço', cor: 'var(--text-secondary)', valor: moeda(p.close) },
                      ...e.linhas.map(([chave, nome, cor, tracejada]) => p[chave] !== undefined && { nome, cor, tracejada, valor: moeda(p[chave]) }),
                      p.signal !== 0 && { nome: p.signal === 1 ? 'Comprou' : 'Vendeu', valor: '' },
                    ]}
                  />
                )}
                />
                {e.linhas.map(([chave, , cor, tracejada]) => <Line key={chave} dataKey={chave} stroke={cor} strokeWidth={1.5} strokeDasharray={tracejada ? '5 4' : undefined} dot={false} activeDot={false} isAnimationActive={false} />)}
                <Line dataKey="close" stroke="var(--text-secondary)" strokeWidth={2} dot={<Marca />} activeDot={false} isAnimationActive={false} />
              </ComposedChart>
            </Grafico>
          </Cartao>
          <Cartao titulo="Operações" descricao="Da mais recente para a mais antiga, já com a corretagem">
            <div className="ui-tabela-caixa bt-operacoes">
              <table className="ui-tabela">
                <thead><tr><th>Compra</th><th>Venda</th><th>Resultado</th></tr></thead>
                <tbody>
                  {lista.map(({ compra, venda }) => (
                    <tr key={compra.date}>
                      <td>{data(compra.date)}<span className="ui-sub">a {moeda(compra.price)}</span></td>
                      <td>{venda ? <>{data(venda.date)}<span className="ui-sub">a {moeda(venda.price)}</span></> : 'Em aberto'}</td>
                      <td><Variacao valor={venda?.profit_loss} formatar={(v) => moeda(v, 0)} icone={false} /><span className="ui-sub"><Variacao valor={venda?.return_pct} icone={false} /></span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Cartao>
        </>
      )}
      <p className="ui-nota">
        A simulação compra e vende no fechamento do dia do sinal, com custo de 0,1% por operação, e não conta imposto de renda. Os preços são ajustados por dividendos e
        por isso ficam diferentes dos da época. Uma regra que funcionou no passado pode falhar no futuro, ainda mais se você testou vários números até achar o que deu certo.
      </p>
    </>
  );
}

export default function Backtesting() {
  const [ativo, guardarNaUrl] = useAtivoDaUrl();
  const [periodo, setPeriodo] = useState('5y');
  const [estrategiaId, setEstrategia] = useState('ma_crossover');
  const estrategia = ESTRATEGIAS.find((e) => e.id === estrategiaId);
  const { campos, valores: v } = useCampos({
    initial_capital: { valor: 10000, min: 100, max: 1e9 },
    fast_ma: { valor: 20, min: 2, max: 100 }, slow_ma: { valor: 50, min: 5, max: 250 },
    rsi_period: { valor: 14, min: 2, max: 50 }, rsi_oversold: { valor: 30, min: 5, max: 50 }, rsi_overbought: { valor: 70, min: 50, max: 95 },
    bb_period: { valor: 20, min: 5, max: 100 }, bb_std: { valor: 2, min: 0.5, max: 4 },
  });
  const { dados, isLoading, error, executar } = useBusca(async (sinal, ticker, consulta, usada) => ({
    ...await api(`/api/backtesting/${encodeURIComponent(ticker)}?${consulta}`, { sinal }), usada,
  }));

  const usados = ['initial_capital', ...estrategia.campos.map(([nome]) => nome)];
  const mediasTrocadas = estrategiaId === 'ma_crossover' && v.fast_ma >= v.slow_ma;
  const pronto = usados.every((nome) => v[nome] !== null && !campos[nome].erro) && !mediasTrocadas;
  const rodar = (ticker) => {
    if (!pronto) return;
    guardarNaUrl(ticker);
    const consulta = new URLSearchParams({ period: periodo, strategy: estrategiaId, commission: 0.001 });
    usados.forEach((nome) => consulta.set(nome, nome === 'bb_std' || nome === 'initial_capital' ? v[nome] : Math.round(v[nome])));
    executar(ticker, consulta, estrategia);
  };

  return (
    <Pagina
      icone={FlaskConical} titulo="Backtesting" resumo={recursoDaRota('/backtesting').resumo}
      acoes={<Botao tipo="secundario" pequeno icone={BookOpen} para="/aprender/backtesting">Como usar</Botao>}
    >
      <Cartao titulo="Escolha a regra">
        <div className="bt-estrategias" role="radiogroup" aria-label="Estratégia">
          {ESTRATEGIAS.map((e) => (
            <button key={e.id} type="button" role="radio" aria-checked={e.id === estrategiaId} onClick={() => setEstrategia(e.id)}>
              <strong>{e.nome}</strong><span>{e.texto}</span>
            </button>
          ))}
        </div>
        <div className="ui-formulario bt-campos">
          <Campo rotulo="Capital inicial" prefixo="R$" {...campos.initial_capital} />
          {estrategia.campos.map(([nome, rotulo, sufixo]) => <Campo key={nome} rotulo={rotulo} sufixo={sufixo} {...campos[nome]} />)}
        </div>
        {mediasTrocadas && <Aviso tipo="atencao">A média curta precisa ter menos dias que a longa.</Aviso>}
        <BuscaAtivo key={ativo} inicial={ativo} isLoading={isLoading} acao="Testar" exemplos={['PETR4', 'VALE3', 'ITUB4', 'WEGE3', 'BOVA11']} aoBuscar={rodar}>
          <div className="ui-campo"><span className="bt-rotulo">Período</span><Segmentos rotulo="Período" opcoes={PERIODOS} valor={periodo} aoMudar={setPeriodo} /></div>
        </BuscaAtivo>
      </Cartao>
      <Falha erro={error} repetir={() => rodar(ativo)} />
      {isLoading && !dados && <Carregando linhas={4} texto="Simulando a estratégia…" />}
      {dados && !error && <Resultado d={dados} estrategia={dados.usada} />}
    </Pagina>
  );
}
