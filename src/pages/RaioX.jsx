import { CircleHelp, ScanSearch, ShieldAlert, ShieldCheck, WalletCards } from 'lucide-react';
import { useEffect } from 'react';
import { CartesianGrid, Line, LineChart, ReferenceLine, Tooltip, XAxis, YAxis } from 'recharts';
import FalhaDaIA from '../components/FalhaDaIA';
import Grafico, { CURSOR, Dica, EIXO, GRADE } from '../components/Grafico';
import { Anteriores, Argumentos, EsperandoIA, Frases, RodapeDoRelatorio } from '../components/RelatorioIA';
import { Botao, Carregando, Cartao, Falha, Indicador, Pagina, Vazio } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useBusca } from '../hooks/useBusca';
import { useRelatorio } from '../hooks/useRelatorio';
import { api } from '../lib/api';
import { data, numero, pct } from '../lib/formato';

const CARTEIRA = 'var(--chart-1)';
const IBOV = 'var(--chart-2)';
const variacao = (v) => pct(v, { casas: 1, sinal: true });
const mesAno = (d) => data(d).slice(3, 5) + '/' + data(d).slice(8);

function Risco({ risco: r }) {
  if (!r?.serie?.length) return null;
  const pontos = r.serie.map((p) => ({ data: p.data, carteira: p.carteira - 100, ibov: p.ibov - 100 }));
  const jeito = r.beta < 0.9 ? 'Costuma balançar menos que o mercado' : r.beta > 1.1 ? 'Costuma balançar mais que o mercado' : 'Costuma balançar como o mercado';
  return (
    <Cartao titulo="Sua carteira de hoje nos últimos 12 meses" descricao="Como os ativos e as quantidades que você tem agora teriam se comportado, sem contar dividendos">
      <Grafico
        descricao="Variação da carteira e do Ibovespa em 12 meses"
        series={[{ nome: 'Sua carteira', cor: CARTEIRA, valor: variacao(r.retorno_12m) }, { nome: 'Ibovespa', cor: IBOV, valor: variacao(r.ibov_12m) }]}
        tabela={{ colunas: ['Data', 'Sua carteira', 'Ibovespa'], linhas: pontos.map((p) => [data(p.data), variacao(p.carteira), variacao(p.ibov)]) }}
      >
        <LineChart data={pontos} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid {...GRADE} />
          <XAxis dataKey="data" {...EIXO} minTickGap={44} tickFormatter={mesAno} />
          <YAxis {...EIXO} width={56} tickFormatter={(v) => `${numero(v, 0)}%`} />
          <ReferenceLine y={0} stroke="var(--border-light)" />
          <Tooltip cursor={CURSOR} content={<Dica titulo={(p) => data(p.data)} linhas={(p) => [{ nome: 'Sua carteira', cor: CARTEIRA, valor: variacao(p.carteira) }, { nome: 'Ibovespa', cor: IBOV, valor: variacao(p.ibov) }]} />} />
          <Line dataKey="carteira" stroke={CARTEIRA} strokeWidth={2} dot={false} isAnimationActive={false} />
          <Line dataKey="ibov" stroke={IBOV} strokeWidth={2} dot={false} isAnimationActive={false} />
        </LineChart>
      </Grafico>
      <div className="ui-indicadores raiox-numeros">
        <Indicador rotulo="Maior queda no período" valor={pct(-r.maior_queda, { casas: 1 })} detalhe="Do ponto mais alto ao mais baixo" />
        <Indicador rotulo="Pior dia" valor={pct(-r.pior_dia, { casas: 1 })} />
        <Indicador rotulo="Beta" valor={numero(r.beta)} detalhe={jeito} />
        {r.par && <Indicador rotulo="Par que mais anda junto" valor={`${r.par[0]} e ${r.par[1]}`} detalhe={`Correlação de ${numero(r.par[2])}, onde 1 é andar igual`} />}
      </div>
      {r.fora_da_conta.length > 0 && <p className="ui-nota">Sem histórico suficiente de {r.fora_da_conta.join(', ')}: {r.fora_da_conta.length > 1 ? 'ficaram' : 'ficou'} fora desta parte.</p>}
    </Cartao>
  );
}

export default function RaioX() {
  const carteira = useBusca((sinal) => api('/api/carteira', { sinal }));
  const { dados, isLoading, error, anteriores, gerar, abrir } = useRelatorio('raio_x', '/api/ia/raio-x');
  const { executar: buscarCarteira } = carteira;
  useEffect(() => { buscarCarteira(); }, [buscarCarteira]);
  const c = dados?.conteudo;
  const quantos = carteira.dados?.posicoes.length;

  return (
    <Pagina
      icone={ScanSearch} titulo="Raio-X da Carteira" resumo={recursoDaRota('/raio-x').resumo}
      acoes={<Botao tipo="secundario" pequeno icone={WalletCards} para="/carteira">Minha carteira</Botao>}
    >
      <Falha erro={carteira.error} repetir={buscarCarteira} />
      {!carteira.dados && !carteira.error && <Carregando texto="Abrindo sua carteira…" />}
      {quantos !== undefined && !c && !isLoading && (
        <Cartao>
          {quantos < 2 ? (
            <Vazio icone={WalletCards} titulo="Cadastre pelo menos dois ativos" acoes={<Botao para="/carteira">Montar minha carteira</Botao>}>
              O Raio-X compara os ativos entre si e com o mercado, e por isso precisa de mais de um.
            </Vazio>
          ) : (
            <Vazio icone={ScanSearch} titulo="Pronto para olhar por dentro" acoes={<Botao icone={ScanSearch} onClick={() => gerar({ novo: false })}>Fazer o Raio-X</Botao>}>
              A IA vai ler os {quantos} ativos da sua carteira: pesos, setores, dividendos, quedas e o que anda junto.
            </Vazio>
          )}
        </Cartao>
      )}
      <FalhaDaIA erro={error} repetir={() => gerar({ novo: false })} />
      {isLoading && <EsperandoIA>Lendo a sua carteira…</EsperandoIA>}

      {c && (
        <>
          <Cartao titulo="Visão geral"><p className="rel-resumo">{c.visao_geral}</p></Cartao>
          <div className="ui-grade">
            <section className="ui-cartao rel-lado rel-lado-favor">
              <h2><ShieldCheck size={20} aria-hidden="true" /> Pontos fortes</h2>
              <Argumentos itens={c.pontos_fortes} fatos={c.fatos} />
            </section>
            <section className="ui-cartao rel-lado rel-lado-contra">
              <h2><ShieldAlert size={20} aria-hidden="true" /> Pontos de atenção</h2>
              <Argumentos itens={c.pontos_de_atencao} fatos={c.fatos} />
            </section>
          </div>
          <Risco risco={c.risco} />
          <Frases titulo="Perguntas para você" itens={c.perguntas} icone={CircleHelp} />
          <RodapeDoRelatorio relatorio={dados} isLoading={isLoading} refazer={() => gerar({ novo: true })} />
        </>
      )}
      <Anteriores itens={anteriores} atual={dados?.id} abrir={abrir} nome={() => 'Raio-X'} />
    </Pagina>
  );
}
