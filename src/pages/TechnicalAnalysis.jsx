import { BookOpen, ChevronsDown, ChevronsUp, LineChart, Minus } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Bar, CartesianGrid, Cell, ComposedChart, Line, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts';
import BuscaAtivo from '../components/BuscaAtivo';
import ConviteIA from '../components/ConviteIA';
import Grafico, { Amostra, CURSOR, Dica, EIXO, GRADE } from '../components/Grafico';
import { Botao, Carregando, Cartao, Falha, Indicador, Pagina, Segmentos, Vazio } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useAtivoDaUrl } from '../hooks/useAtivoDaUrl';
import { useBusca } from '../hooks/useBusca';
import { api } from '../lib/api';
import { data, moeda, moedaDoEixo, numero, pct } from '../lib/formato';
import './TechnicalAnalysis.css';

const PERIODOS = [{ id: '1mo', nome: '1 mês' }, { id: '3mo', nome: '3 meses' }, { id: '6mo', nome: '6 meses' }, { id: '1y', nome: '1 ano' }];
const ALTA = 'var(--signal-profit)';
const BAIXA = 'var(--signal-loss)';
const diaMes = (d) => `${d.slice(8, 10)}/${d.slice(5, 7)}`;
const reais = (v) => numero(v, v < 10 ? 2 : 0);

/** Linhas que podem ser ligadas e desligadas sobre os candles. */
const CAMADAS = [
  { id: 'sma20', nome: 'Média de 20 dias', cor: 'var(--chart-media-curta)', linhas: ['sma20'], ligada: true },
  { id: 'sma50', nome: 'Média de 50 dias', cor: 'var(--chart-media-longa)', linhas: ['sma50'], ligada: true },
  { id: 'sma200', nome: 'Média de 200 dias', cor: 'var(--chart-2)', linhas: ['sma200'] },
  { id: 'bollinger', nome: 'Bandas de Bollinger', cor: 'var(--chart-banda)', linhas: ['bb_upper', 'bb_lower'], tracejada: true },
  { id: 'trend', nome: 'Reta do período', cor: 'var(--chart-1)', linhas: ['trend'], tracejada: true },
  { id: 'niveis', nome: 'Suporte e resistência', cor: 'var(--text-secondary)', tracejada: true, ligada: true },
];

/** Candle: vazado quando sobe e cheio quando cai, para não depender só da cor. */
function Vela({ x, y, width, height, payload: d }) {
  const naAltura = (preco) => (d.high > d.low ? y + ((d.high - preco) / (d.high - d.low)) * height : y);
  const subiu = d.close >= d.open;
  const cor = subiu ? ALTA : BAIXA;
  const meio = x + width / 2;
  const largura = Math.max(2, Math.min(width * 0.9, 13));
  const topo = naAltura(Math.max(d.open, d.close));
  const base = naAltura(Math.min(d.open, d.close));
  return (
    <g stroke={cor}>
      <line x1={meio} x2={meio} y1={y} y2={topo} />
      <line x1={meio} x2={meio} y1={base} y2={y + height} />
      <rect x={meio - largura / 2} y={topo} width={largura} height={Math.max(1, base - topo)} fill={subiu ? 'var(--bg-secondary)' : cor} />
    </g>
  );
}

/** Resistência escreve acima da linha e suporte abaixo: os textos não se cruzam nem quando os preços são próximos. */
function RotuloDoNivel({ viewBox, nome, valor }) {
  const acima = nome === 'Resistência';
  return <text className="ta-rotulo" x={viewBox.x + viewBox.width - 4} y={viewBox.y + (acima ? -6 : 15)} textAnchor="end">{nome} {numero(valor)}</text>;
}

function GraficoDePreco({ d }) {
  const [ligadas, setLigadas] = useState(() => CAMADAS.filter((c) => c.ligada).map((c) => c.id));
  const visiveis = CAMADAS.filter((c) => ligadas.includes(c.id));
  const linhas = visiveis.flatMap((c) => (c.linhas || []).map((chave) => ({ ...c, chave })));
  const [suporte, resistencia] = [d.support_levels.at(-1), d.resistance_levels[0]];
  const niveis = ligadas.includes('niveis') ? [suporte && ['Suporte', suporte], resistencia && ['Resistência', resistencia]].filter(Boolean) : [];

  // A escala cobre os candles e tudo que estiver ligado.
  const valores = d.candles.flatMap((c) => [c.low, c.high, ...linhas.map((l) => c[l.chave])]).concat(niveis.map((n) => n[1])).filter((v) => v !== null);
  const [menor, maior] = [Math.min(...valores), Math.max(...valores)];
  const folga = (maior - menor) * 0.04;

  return (
    <Cartao titulo={`Preço de ${d.ticker}`} descricao="Cada vela é um dia: vazada quando fechou em alta, cheia quando fechou em queda">
      <div className="ta-camadas" role="group" aria-label="Linhas do gráfico">
        {CAMADAS.map((c) => (
          <button
            key={c.id} type="button" aria-pressed={ligadas.includes(c.id)}
            onClick={() => setLigadas((l) => (l.includes(c.id) ? l.filter((x) => x !== c.id) : [...l, c.id]))}
          >
            <Amostra cor={c.cor} tracejada={c.tracejada} /> {c.nome}
          </button>
        ))}
      </div>
      <Grafico
        tamanho="alto" descricao={`Candles de ${d.ticker} no período`}
        tabela={{
          colunas: ['Data', 'Abertura', 'Máxima', 'Mínima', 'Fechamento'],
          linhas: [...d.candles].reverse().map((c) => [data(c.date), moeda(c.open), moeda(c.high), moeda(c.low), moeda(c.close)]),
        }}
      >
        <ComposedChart data={d.candles} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid {...GRADE} />
          <XAxis dataKey="date" {...EIXO} minTickGap={36} tickFormatter={diaMes} />
          <YAxis {...EIXO} width={56} domain={[Math.max(0, menor - folga), maior + folga]} tickFormatter={reais} allowDataOverflow />
          <Tooltip cursor={CURSOR} content={(
            <Dica
              titulo={(c) => data(c.date)}
              linhas={(c) => [
                { nome: 'Abertura', valor: moeda(c.open) }, { nome: 'Máxima', valor: moeda(c.high) }, { nome: 'Mínima', valor: moeda(c.low) },
                { nome: 'Fechamento', valor: moeda(c.close) },
                ...visiveis.filter((v) => v.linhas?.length === 1).map((v) => c[v.linhas[0]] !== null && { nome: v.nome, cor: v.cor, tracejada: v.tracejada, valor: moeda(c[v.linhas[0]]) }),
                ligadas.includes('bollinger') && c.bb_lower !== null && { nome: 'Bandas', cor: 'var(--chart-banda)', tracejada: true, valor: `${numero(c.bb_lower)} a ${numero(c.bb_upper)}` },
              ]}
            />
          )}
          />
          {niveis.map(([nome, valor]) => <ReferenceLine key={nome} y={valor} stroke="var(--text-muted)" strokeWidth={1.5} strokeDasharray="5 4" label={<RotuloDoNivel nome={nome} valor={valor} />} />)}
          <Bar dataKey={(c) => [c.low, c.high]} shape={Vela} isAnimationActive={false} />
          {linhas.map((l) => (
            <Line key={l.chave} dataKey={l.chave} stroke={l.cor} strokeWidth={l.tracejada ? 1.5 : 2} strokeDasharray={l.tracejada ? '5 4' : undefined} dot={false} activeDot={false} isAnimationActive={false} />
          ))}
        </ComposedChart>
      </Grafico>
    </Cartao>
  );
}

const EXTRAS = {
  volume: {
    nome: 'Volume', texto: 'Quantas ações trocaram de mão em cada dia. Movimento com volume alto costuma ter mais gente por trás.',
    colunas: ['Volume'], linha: (c) => [numero(c.volume, 0)],
  },
  rsi: {
    nome: 'RSI', texto: 'Vai de 0 a 100 e mede a força das altas contra as quedas em 14 dias. Acima de 70, subiu muito rápido; abaixo de 30, caiu muito rápido.',
    colunas: ['RSI'], linha: (c) => [numero(c.rsi, 1)],
  },
  macd: {
    nome: 'MACD', texto: 'Compara uma média rápida com uma lenta. Barras acima de zero mostram a alta ganhando força; abaixo, perdendo.',
    colunas: ['MACD', 'Sinal', 'Diferença'], linha: (c) => [numero(c.macd), numero(c.signal), numero(c.histogram)],
  },
};

function GraficoExtra({ d }) {
  const [qual, setQual] = useState('volume');
  const { texto, colunas, linha } = EXTRAS[qual];
  const eixos = (
    <>
      <CartesianGrid {...GRADE} />
      <XAxis dataKey="date" {...EIXO} minTickGap={36} tickFormatter={diaMes} />
    </>
  );
  const dica = (linhas) => <Tooltip cursor={CURSOR} content={<Dica titulo={(c) => data(c.date)} linhas={linhas} />} />;
  const margem = { top: 8, right: 12, bottom: 0, left: 0 };

  return (
    <Cartao
      titulo={EXTRAS[qual].nome} descricao={texto}
      acoes={<Segmentos rotulo="Indicador" valor={qual} aoMudar={setQual} opcoes={Object.entries(EXTRAS).map(([id, e]) => ({ id, nome: e.nome }))} />}
    >
      <Grafico
        tamanho="baixo" descricao={`${EXTRAS[qual].nome} de ${d.ticker}`}
        series={qual === 'macd' ? [{ nome: 'MACD', cor: 'var(--chart-1)' }, { nome: 'Sinal', cor: 'var(--chart-2)' }] : []}
        tabela={{ colunas: ['Data', ...colunas], linhas: [...d.candles].reverse().map((c) => [data(c.date), ...linha(c)]) }}
      >
        {qual === 'volume' ? (
          <ComposedChart data={d.candles} margin={margem}>
            {eixos}
            <YAxis {...EIXO} width={56} tickFormatter={(v) => moedaDoEixo(v).replace('R$', '').trim()} />
            {dica((c) => [{ nome: 'Volume', valor: numero(c.volume, 0) }])}
            <Bar dataKey="volume" fill="var(--chart-1)" maxBarSize={24} radius={[3, 3, 0, 0]} isAnimationActive={false} />
          </ComposedChart>
        ) : qual === 'rsi' ? (
          <ComposedChart data={d.candles} margin={margem}>
            {eixos}
            <YAxis {...EIXO} width={56} domain={[0, 100]} ticks={[0, 30, 50, 70, 100]} />
            {dica((c) => [{ nome: 'RSI', valor: numero(c.rsi, 1) }])}
            {[70, 30].map((n) => <ReferenceLine key={n} y={n} stroke="var(--text-muted)" strokeWidth={1.5} strokeDasharray="5 4" />)}
            <Line dataKey="rsi" stroke="var(--chart-1)" strokeWidth={2} dot={false} isAnimationActive={false} />
          </ComposedChart>
        ) : (
          <ComposedChart data={d.candles} margin={margem}>
            {eixos}
            <YAxis {...EIXO} width={56} tickFormatter={(v) => numero(v, 1)} />
            {dica((c) => [{ nome: 'MACD', cor: 'var(--chart-1)', valor: numero(c.macd) }, { nome: 'Sinal', cor: 'var(--chart-2)', valor: numero(c.signal) }, { nome: 'Diferença', valor: numero(c.histogram) }])}
            <ReferenceLine y={0} stroke="var(--border-light)" />
            <Bar dataKey="histogram" maxBarSize={24} isAnimationActive={false}>
              {d.candles.map((c) => <Cell key={c.date} fill={c.histogram >= 0 ? ALTA : BAIXA} fillOpacity={0.55} />)}
            </Bar>
            <Line dataKey="macd" stroke="var(--chart-1)" strokeWidth={2} dot={false} isAnimationActive={false} />
            <Line dataKey="signal" stroke="var(--chart-2)" strokeWidth={2} dot={false} isAnimationActive={false} />
          </ComposedChart>
        )}
      </Grafico>
    </Cartao>
  );
}

function Niveis({ titulo, descricao, itens, atual }) {
  const linhas = [...itens, { nome: 'Preço atual', valor: atual, atual: true }].sort((x, y) => y.valor - x.valor);
  return (
    <Cartao titulo={titulo} descricao={descricao}>
      <ul className="ta-niveis">
        {linhas.map((l) => (
          <li key={`${l.nome}${l.valor}`} className={l.atual ? 'ta-nivel-atual' : ''}>
            <span>{l.nome}</span><strong>{moeda(l.valor)}</strong>
            <small>{l.atual ? '' : pct((l.valor / atual - 1) * 100, { casas: 1, sinal: true })}</small>
          </li>
        ))}
      </ul>
    </Cartao>
  );
}

const TIPO_DO_PADRAO = {
  alta: ['Costuma indicar alta', ChevronsUp, 'ui-lucro'],
  baixa: ['Costuma indicar queda', ChevronsDown, 'ui-perda'],
  neutro: ['Indecisão', Minus, 'ui-neutro'],
};

function Padroes({ itens }) {
  const [todos, setTodos] = useState(false);
  const recentes = [...itens].reverse();
  return (
    <Cartao titulo="Padrões de candles" descricao="Do mais recente para o mais antigo. Sozinhos, erram muito: use junto com o resto.">
      {recentes.length === 0 && <p className="ui-nota">Nenhum padrão conhecido apareceu no período.</p>}
      <ul className="ta-padroes">
        {recentes.slice(0, todos ? undefined : 6).map((p) => {
          const [nome, Icone, classe] = TIPO_DO_PADRAO[p.type];
          return (
            <li key={`${p.date}${p.pattern}`}>
              <Icone size={17} className={classe} role="img" aria-label={nome} />
              <div><strong>{p.pattern}</strong> <span>{p.desc}</span></div>
              <time dateTime={p.date}>{diaMes(p.date)}</time>
            </li>
          );
        })}
      </ul>
      {recentes.length > 6 && <Botao tipo="texto" pequeno onClick={() => setTodos(!todos)}>{todos ? 'Mostrar menos' : `Mostrar todos (${recentes.length})`}</Botao>}
    </Cartao>
  );
}

function Resultado({ d }) {
  const { last_close: fechamento, rsi, trend_direction: tendencia } = d.summary;
  const variacao = useMemo(() => (fechamento / d.candles[0].close - 1) * 100, [d, fechamento]);
  const niveis = [...d.support_levels.map((valor) => ({ nome: 'Suporte', valor })), ...d.resistance_levels.map((valor) => ({ nome: 'Resistência', valor }))];
  return (
    <>
      <div className="ui-indicadores">
        <Indicador rotulo="Último fechamento" valor={moeda(fechamento)} detalhe={`Em ${data(d.candles.at(-1).date)}`} />
        <Indicador rotulo="No período" valor={pct(variacao, { casas: 1, sinal: true })} detalhe={`A reta do período aponta para ${tendencia === 'alta' ? 'cima' : 'baixo'}`} />
        <Indicador rotulo="RSI de 14 dias" valor={numero(rsi, 0)} detalhe={rsi === null ? 'Poucos pregões para calcular' : rsi > 70 ? 'Subiu muito rápido' : rsi < 30 ? 'Caiu muito rápido' : 'Sem exagero'} />
        <Indicador rotulo="Suporte mais próximo" valor={moeda(d.support_levels.at(-1))} detalhe={d.support_levels.length ? `${pct((1 - d.support_levels.at(-1) / fechamento) * 100, { casas: 1 })} abaixo do preço` : 'Nenhum abaixo do preço'} />
      </div>
      <GraficoDePreco d={d} />
      <GraficoExtra d={d} />
      <div className="ui-grade">
        <Niveis titulo="Suportes e resistências" descricao="Preços em que o movimento já parou antes" itens={niveis} atual={fechamento} />
        <Niveis titulo="Retrações de Fibonacci" descricao={`Entre ${moeda(d.fib_range.low)} e ${moeda(d.fib_range.high)}, nos últimos 60 pregões`} itens={Object.entries(d.fibonacci).map(([nome, valor]) => ({ nome: nome.replace('.', ','), valor }))} atual={fechamento} />
      </div>
      <Padroes itens={d.patterns} />
      <p className="ui-nota">Análise técnica descreve o que o preço já fez. Ela não garante o que vem depois e não é recomendação de compra ou venda. Dados do Yahoo Finance.</p>
      <ConviteIA rota={`/dois-lados?ativo=${d.ticker}`} titulo={`E a empresa por trás de ${d.ticker}?`}>
        O gráfico não mostra lucro nem dívida. A IA monta os argumentos a favor e contra, com os números de cada um.
      </ConviteIA>
    </>
  );
}

export default function TechnicalAnalysis() {
  const [ativo, abrir] = useAtivoDaUrl();
  const [periodo, setPeriodo] = useState('6mo');
  const { dados, isLoading, error, executar } = useBusca((sinal, t, p) => api(`/api/analise-tecnica/${encodeURIComponent(t)}?period=${p}`, { sinal }));
  useEffect(() => { if (ativo) executar(ativo, periodo); }, [ativo, periodo, executar]);

  return (
    <Pagina
      icone={LineChart} titulo="Análise Técnica" resumo={recursoDaRota('/analise-tecnica').resumo}
      acoes={<Botao tipo="secundario" pequeno icone={BookOpen} para="/aprender/analise-tecnica">Como usar</Botao>}
    >
      <Cartao>
        <BuscaAtivo key={ativo} inicial={ativo} isLoading={isLoading} aoBuscar={(t) => (t === ativo ? executar(t, periodo) : abrir(t))}>
          <div className="ui-campo"><span className="ta-periodo">Período</span><Segmentos rotulo="Período" opcoes={PERIODOS} valor={periodo} aoMudar={setPeriodo} /></div>
        </BuscaAtivo>
      </Cartao>
      {!ativo && (
        <Cartao>
          <Vazio icone={LineChart} titulo="Escolha um ativo para ver o gráfico">
            Candles com médias móveis, RSI, MACD, suportes e resistências. Cada gráfico vem com uma explicação curta de como ler.
          </Vazio>
        </Cartao>
      )}
      <Falha erro={error} repetir={() => executar(ativo, periodo)} />
      {isLoading && !dados && <Carregando linhas={5} texto={`Calculando os indicadores de ${ativo}…`} />}
      {dados && !error && <Resultado key={dados.ticker} d={dados} />}
    </Pagina>
  );
}
