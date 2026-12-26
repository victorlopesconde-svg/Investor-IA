import { PiggyBank } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Area, CartesianGrid, ComposedChart, Line, Tooltip, XAxis, YAxis } from 'recharts';
import Barras from '../components/Barras';
import Grafico, { CURSOR, Dica, EIXO, GRADE } from '../components/Grafico';
import { Aviso, Botao, Campo, Carregando, Cartao, Falha, Indicador, Pagina, Segmentos } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import { useBusca } from '../hooks/useBusca';
import { useCampos } from '../hooks/useCampos';
import { api } from '../lib/api';
import { bolaDeNeve, cdbEquivalente, compararRendaFixa, mesesAteRenda, patrimonioNecessario } from '../lib/calculos';
import { moeda, moedaCurta, moedaDoEixo, pct } from '../lib/formato';
import './Simuladores.css';

const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
const porExtenso = (meses) => {
  const [anos, resto] = [Math.floor(meses / 12), meses % 12];
  return [anos && plural(anos, 'ano', 'anos'), resto && plural(resto, 'mês', 'meses')].filter(Boolean).join(' e ') || 'agora';
};

// ── VIVER DE DIVIDENDOS ──────────────────────────────────────────────────────

const COR_PATRIMONIO = 'var(--chart-1)';
const COR_INVESTIDO = 'var(--chart-2)';

/** Marcas redondas no eixo dos anos: 0, 5, 10, 15, 20. */
function marcosDoEixo(anos) {
  const passo = [1, 2, 5, 10].find((p) => anos / p <= 5) || 20;
  return Array.from({ length: Math.floor(anos / passo) + 1 }, (_, i) => i * passo);
}

function Dividendos({ taxas }) {
  const { campos, valores: v, validos } = useCampos({
    inicial: { valor: 1000 },
    aporte: { valor: 500, max: 1e7 },
    dividendo: { valor: 6, min: 0.1, max: 30 },
    valorizacao: { valor: taxas.ipca_12m.valor, min: -20, max: 30 },
    inflacao: { valor: taxas.ipca_12m.valor, max: 30 },
    anos: { valor: 20, min: 1, max: 50 },
    renda: { valor: 2000, min: 1, max: 1e7 },
  });
  const premissas = { inicial: v.inicial, aporte: v.aporte, dividendoAnual: v.dividendo, valorizacaoAnual: v.valorizacao, inflacao: v.inflacao, anos: Math.round(v.anos) };
  const pontos = validos ? bolaDeNeve(premissas) : [];
  const fim = pontos.at(-1);
  const semReinvestir = validos ? bolaDeNeve({ ...premissas, reinvestir: false }).at(-1) : null;
  const meses = validos ? mesesAteRenda(premissas, v.renda) : null;

  return (
    <>
      <Cartao titulo="Seu plano">
        <div className="ui-formulario">
          <Campo rotulo="Já tenho" prefixo="R$" {...campos.inicial} />
          <Campo rotulo="Invisto por mês" prefixo="R$" {...campos.aporte} />
          <Campo rotulo="Durante" sufixo="anos" {...campos.anos} />
          <Campo rotulo="Quero receber por mês" prefixo="R$" dica="Em dinheiro de hoje" {...campos.renda} />
          <Campo rotulo="Dividendos da carteira" sufixo="% ao ano" {...campos.dividendo} />
          <Campo rotulo="Valorização das ações" sufixo="% ao ano" dica="Começa igual à inflação" {...campos.valorizacao} />
          <Campo rotulo="Inflação" sufixo="% ao ano" dica="IPCA dos últimos 12 meses" {...campos.inflacao} />
        </div>
      </Cartao>

      {!validos ? <Aviso tipo="info">Preencha os campos para ver o resultado.</Aviso> : (
        <>
          <div className="ui-indicadores">
            <Indicador rotulo={`Renda por mês em ${plural(premissas.anos, 'ano', 'anos')}`} valor={moeda(fim.rendaReal, 0)} detalhe="Em dinheiro de hoje" />
            <Indicador
              rotulo={`Para receber ${moeda(v.renda, 0)} por mês`} valor={meses === null ? 'Mais de 60 anos' : porExtenso(meses)}
              detalhe={`Precisa de ${moeda(patrimonioNecessario(v.renda, v.dividendo), 0)} investidos, em dinheiro de hoje`}
            />
            <Indicador rotulo="Se gastar os dividendos" valor={`${moeda(semReinvestir.rendaReal, 0)} por mês`} detalhe={`Reinvestir aumenta a renda em ${pct((fim.renda / semReinvestir.renda - 1) * 100, { casas: 0 })}`} />
          </div>
          <Cartao titulo="Seu patrimônio reinvestindo os dividendos" descricao="Em dinheiro de hoje, já descontando a inflação">
            <Grafico
              descricao={`Patrimônio e total investido em ${premissas.anos} anos`}
              series={[
                { nome: 'Patrimônio', cor: COR_PATRIMONIO, valor: moedaCurta(fim.patrimonioReal) },
                { nome: 'Total investido', cor: COR_INVESTIDO, valor: moedaCurta(fim.investidoReal) },
              ]}
              tabela={{
                colunas: ['Ano', 'Investido', 'Patrimônio', 'Renda por mês'],
                linhas: pontos.map((p) => [p.ano, moeda(p.investidoReal, 0), moeda(p.patrimonioReal, 0), moeda(p.rendaReal, 0)]),
              }}
            >
              <ComposedChart data={pontos} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                <CartesianGrid {...GRADE} />
                <XAxis dataKey="ano" type="number" domain={[0, 'dataMax']} {...EIXO} ticks={marcosDoEixo(premissas.anos)} tickFormatter={(a) => (a === 0 ? 'Hoje' : plural(a, 'ano', 'anos'))} />
                <YAxis {...EIXO} width={78} tickFormatter={moedaDoEixo} />
                <Tooltip cursor={CURSOR} content={(
                  <Dica
                    titulo={(p) => (p.ano === 0 ? 'Hoje' : `Depois de ${plural(p.ano, 'ano', 'anos')}`)}
                    linhas={(p) => [
                      { nome: 'Patrimônio', cor: COR_PATRIMONIO, valor: moeda(p.patrimonioReal, 0) },
                      { nome: 'Investido', cor: COR_INVESTIDO, valor: moeda(p.investidoReal, 0) },
                      { nome: 'Renda por mês', valor: moeda(p.rendaReal, 0) },
                    ]}
                  />
                )}
                />
                <Area dataKey="patrimonioReal" stroke={COR_PATRIMONIO} strokeWidth={2} fill={COR_PATRIMONIO} fillOpacity={0.1} isAnimationActive={false} />
                <Line dataKey="investidoReal" stroke={COR_INVESTIDO} strokeWidth={2} dot={false} isAnimationActive={false} />
              </ComposedChart>
            </Grafico>
          </Cartao>
          <p className="ui-nota">
            É uma simulação com taxas fixas, não uma promessa. Na vida real, dividendos e preços mudam todo ano, e parte dos proventos pode ter imposto,
            como os juros sobre capital próprio.
          </p>
        </>
      )}
    </>
  );
}

// ── RENDA FIXA ───────────────────────────────────────────────────────────────

const LEI = 'https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/lei/L15588.htm';

function RendaFixa({ taxas }) {
  const [emissao, setEmissao] = useState(() => (new Date().getFullYear() > 2026 ? 'nova' : 'antiga'));
  const { campos, valores: v, validos } = useCampos({
    valor: { valor: 5000 },
    aporte: { valor: 0, max: 1e7 },
    meses: { valor: 24, min: 1, max: 480 },
    cdbPct: { valor: 100, min: 1, max: 300 },
    lciPct: { valor: 90, min: 1, max: 300 },
    prefixado: { valor: null, min: 0.1, max: 50, opcional: true },
    ipcaMais: { valor: null, min: 0.1, max: 30, opcional: true },
    cdi: { valor: taxas.cdi.valor, min: 0.1, max: 50 },
    selic: { valor: taxas.selic.valor, min: 0.1, max: 50 },
    ipca: { valor: taxas.ipca_12m.valor, max: 50 },
    poupancaMes: { valor: taxas.poupanca_mes.valor, max: 5, casas: 4 },
  });
  const irLci = emissao === 'nova' ? 5 : 0;
  const pronto = validos && v.valor + v.aporte > 0;
  const meses = Math.round(v.meses);
  const opcoes = pronto ? compararRendaFixa({ ...v, meses, irLci }) : [];
  const melhor = opcoes[0];

  return (
    <>
      <Cartao titulo="Sua aplicação">
        <div className="ui-formulario">
          <Campo rotulo="Vou aplicar" prefixo="R$" {...campos.valor} />
          <Campo rotulo="E mais, por mês" prefixo="R$" {...campos.aporte} />
          <Campo rotulo="Por" sufixo="meses" {...campos.meses} />
          <Campo rotulo="CDB" sufixo="% do CDI" {...campos.cdbPct} />
          <Campo rotulo="LCI ou LCA" sufixo="% do CDI" {...campos.lciPct} />
          <Campo rotulo="Prefixado" sufixo="% ao ano" dica="Opcional" {...campos.prefixado} />
          <Campo rotulo="IPCA +" sufixo="% ao ano" dica="Opcional" {...campos.ipcaMais} />
        </div>
        <div className="sim-emissao">
          <span>A LCI ou LCA foi emitida</span>
          <Segmentos rotulo="Emissão da LCI ou LCA" valor={emissao} aoMudar={setEmissao} opcoes={[{ id: 'antiga', nome: 'até 31/12/2026: isenta' }, { id: 'nova', nome: 'a partir de 2027: 5% de IR' }]} />
        </div>
        <details className="sim-taxas">
          <summary>Taxas usadas na conta: CDI {pct(v.cdi)}, Selic {pct(v.selic)}, IPCA {pct(v.ipca)}</summary>
          <div className="ui-formulario">
            <Campo rotulo="CDI" sufixo="% ao ano" {...campos.cdi} />
            <Campo rotulo="Selic" sufixo="% ao ano" {...campos.selic} />
            <Campo rotulo="Inflação (IPCA)" sufixo="% ao ano" {...campos.ipca} />
            <Campo rotulo="Poupança" sufixo="% ao mês" {...campos.poupancaMes} />
          </div>
          <p className="ui-nota">{taxas.fonte}. Você pode trocar para testar uma queda ou alta dos juros.</p>
        </details>
      </Cartao>

      {!pronto ? <Aviso tipo="info">Preencha os campos para ver o resultado.</Aviso> : (
        <>
          <Cartao titulo={`${melhor.nome} rende mais em ${porExtenso(meses)}`} descricao="Ganho depois de impostos e taxas">
            <Barras
              rotulo="Ganho líquido de cada aplicação"
              itens={opcoes.map((o) => ({ id: o.id, nome: o.nome, valor: o.ganho, texto: moeda(o.ganho), detalhe: `${pct(o.taxaAno)} ao ano, líquido` }))}
            />
            <p className="ui-nota sim-empate">
              Para empatar com essa LCI ou LCA em {porExtenso(meses)}, um CDB precisa pagar <strong>{pct(cdbEquivalente({ ...v, meses, irLci }), { casas: 1 })} do CDI</strong>.
            </p>
          </Cartao>
          <Cartao titulo="Conta completa" descricao={`${moeda(melhor.investido)} aplicados no total`}>
            <div className="ui-tabela-caixa">
              <table className="ui-tabela">
                <thead><tr><th>Aplicação</th><th>Valor bruto</th><th>Imposto</th><th>Taxas</th><th>Você recebe</th><th>Em dinheiro de hoje</th></tr></thead>
                <tbody>
                  {opcoes.map((o) => (
                    <tr key={o.id}>
                      <td>{o.nome}</td><td>{moeda(o.bruto)}</td><td>{moeda(o.ir)}</td><td>{moeda(o.taxas)}</td>
                      <td><strong>{moeda(o.liquido)}</strong></td><td>{moeda(o.real)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Cartao>
          <Cartao titulo="O que a conta não mostra">
            <ul className="sim-lembretes">
              <li><strong>Prazo:</strong> LCI e LCA só podem ser resgatadas depois de um prazo mínimo, e muitos CDBs também travam o dinheiro.</li>
              <li><strong>Proteção:</strong> CDB, LCI, LCA e poupança têm cobertura do FGC até R$ 250 mil por CPF em cada instituição. O Tesouro é garantido pelo governo federal.</li>
              <li><strong>Venda antes da hora:</strong> prefixado e IPCA+ podem dar prejuízo se você vender antes do vencimento.</li>
              <li><strong>Imposto:</strong> LCI e LCA emitidas a partir de 1º de janeiro de 2027 pagam 5% de IR para pessoa física (<a href={LEI} target="_blank" rel="noopener noreferrer">Lei 15.588/2026</a>). As emitidas até 31/12/2026 continuam isentas.</li>
              <li><strong>Taxas mudam:</strong> a conta supõe os mesmos juros até o fim. No resgate em menos de 30 dias ainda há IOF.</li>
            </ul>
          </Cartao>
        </>
      )}
    </>
  );
}

export default function Simuladores() {
  const { logado } = useConta();
  const [params, setParams] = useSearchParams();
  const aba = params.get('aba') === 'renda-fixa' ? 'renda-fixa' : 'dividendos';
  const { dados: taxas, error, executar } = useBusca((sinal) => api('/api/mercado/taxas', { publico: true, sinal }));
  useEffect(() => { executar(); }, [executar]);

  return (
    <Pagina icone={PiggyBank} titulo="Simuladores" resumo={recursoDaRota('/simuladores').resumo}>
      <div>
        <Segmentos
          rotulo="Simulador" valor={aba} aoMudar={(id) => setParams({ aba: id }, { replace: true })}
          opcoes={[{ id: 'dividendos', nome: 'Viver de dividendos' }, { id: 'renda-fixa', nome: 'Comparar renda fixa' }]}
        />
      </div>
      <Falha erro={error} repetir={executar} />
      {!taxas && !error && <Carregando texto="Buscando as taxas do Banco Central…" />}
      {taxas && (aba === 'dividendos' ? <Dividendos taxas={taxas} /> : <RendaFixa taxas={taxas} />)}
      {!logado && (
        <Aviso tipo="info" titulo="Já investe?" acoes={<Botao pequeno para="/login?modo=criar">Criar conta grátis</Botao>}>
          Cadastre sua carteira e veja quanto ela já paga de dividendos por mês.
        </Aviso>
      )}
    </Pagina>
  );
}
