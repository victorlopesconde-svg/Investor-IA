import { ArrowLeftRight, CheckCircle2, CircleHelp, Lock, Scale, Sparkles } from 'lucide-react';
import { Fragment, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { recursoDaRota } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import { useBusca } from '../hooks/useBusca';
import { useRelatorio } from '../hooks/useRelatorio';
import { api } from '../lib/api';
import { codigoDaB3 } from '../lib/ativo';
import { moedaCurta, numero, pct } from '../lib/formato';
import FalhaDaIA from './FalhaDaIA';
import { Argumentos, EsperandoIA, Frases, RodapeDoRelatorio } from './RelatorioIA';
import { Botao, Campo, Carregando, Cartao, Falha, Pagina, Vazio } from './ui';
import './CompareStocks.css';

const fracao = (v) => pct(v * 100, { casas: 1 });

/**
 * [chave na API, explicação, formato, melhor]. `melhor`: 'menor' ou 'maior' destaca um lado; sem ele, o
 * número só mostra o tamanho da empresa, e maior não quer dizer melhor.
 */
const GRUPOS = [
  ['Preço', [
    ['P/L', 'Quantos anos do lucro atual pagam o preço', numero, 'menor'],
    ['P/VP', 'Quanto se paga por R$ 1 de patrimônio', numero, 'menor'],
    ['Dividend Yield', 'Dividendos de 12 meses sobre o preço', fracao, 'maior'],
  ]],
  ['Rentabilidade', [
    ['ROE', 'Lucro sobre o dinheiro dos sócios', fracao, 'maior'],
    ['ROA', 'Lucro sobre tudo o que a empresa tem', fracao, 'maior'],
    ['Margem Bruta', 'Sobra da venda depois do custo do produto', fracao, 'maior'],
    ['Margem EBITDA', 'Sobra da operação antes de juros e impostos', fracao, 'maior'],
    ['Margem Líquida', 'Lucro final de cada venda', fracao, 'maior'],
  ]],
  ['Dívida', [
    ['Div/Patrimônio', 'Dívida total sobre o patrimônio', fracao, 'menor'],
    ['DL/EBITDA', 'Anos de geração de caixa para pagar a dívida', numero, 'menor'],
  ]],
  ['Crescimento em um ano', [
    ['Cresc. Receita', 'Vendas do último trimestre contra o mesmo do ano anterior', fracao, 'maior'],
    ['Cresc. Lucro', 'Lucro do último trimestre contra o mesmo do ano anterior', fracao, 'maior'],
  ]],
  ['Tamanho', [
    ['Receita Líquida', 'Vendas em 12 meses', moedaCurta],
    ['Lucro Bruto', 'Receita menos o custo do que foi vendido', moedaCurta],
    ['Lucro Líquido', 'O que sobrou em 12 meses', moedaCurta],
    ['Patrimônio Líquido', 'O que a empresa tem menos o que deve', moedaCurta],
    ['Dívida Líquida', 'Dívida menos o caixa; negativa quer dizer caixa sobrando', moedaCurta],
  ]],
];

const NEGATIVO_E_RUIM = ['P/L', 'P/VP', 'Div/Patrimônio']; // prejuízo ou patrimônio negativo, e não "barata"

/** 0 ou 1 para o lado em vantagem no indicador; null quando não dá para dizer. */
function vantagem(chave, melhor, [a, b]) {
  if (!melhor || a === null || b === null || a === b) return null;
  if (melhor === 'maior') return a > b ? 0 : 1;
  const [x, y] = [a, b].map((v) => (v < 0 && NEGATIVO_E_RUIM.includes(chave) ? Infinity : v));
  if (x === y) return null;
  return x < y ? 0 : 1;
}

function Tabela({ tickers, nomes, metrics }) {
  const temDado = ([chave]) => tickers.some((t) => metrics[t][chave] !== null);
  const semDado = GRUPOS.flatMap(([, itens]) => itens.filter((i) => !temDado(i)).map(([chave]) => chave));
  const grupos = GRUPOS.map(([grupo, itens]) => [grupo, itens.filter(temDado)]).filter(([, itens]) => itens.length);
  return (
    <Cartao className="comp-cartao">
      <table className="ui-tabela comp-tabela">
        <thead>
          <tr>
            <th scope="col">Indicador</th>
            {tickers.map((t) => <th key={t} scope="col"><strong>{t}</strong><span>{nomes[t]}</span></th>)}
          </tr>
        </thead>
        <tbody>
          {grupos.map(([grupo, itens]) => (
            <Fragment key={grupo}>
              <tr className="comp-grupo"><th scope="colgroup" colSpan={3}>{grupo}</th></tr>
              {itens.map(([chave, explicacao, formatar, melhor]) => {
                const valores = tickers.map((t) => metrics[t][chave]);
                const lado = vantagem(chave, melhor, valores);
                return (
                  <tr key={chave}>
                    <th scope="row">{chave}<span>{explicacao}</span></th>
                    {valores.map((v, i) => (
                      <td key={tickers[i]} className={lado === i ? 'comp-melhor' : ''}>
                        {lado === i && <CheckCircle2 size={14} role="img" aria-label="Em vantagem:" />}
                        {v === null ? <span className="ui-neutro">sem dado</span> : formatar(v)}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </Fragment>
          ))}
        </tbody>
      </table>
      {semDado.length > 0 && <p className="ui-nota comp-sem-dado">Sem dado para as duas: {semDado.join(', ')}. É comum em bancos, que têm outro tipo de balanço.</p>}
    </Cartao>
  );
}

/** Só é montada para assinantes: a lista de relatórios anteriores exige assinatura. */
function LeituraDaIA({ tickers }) {
  const { dados, isLoading, error, gerar } = useRelatorio('comparacao', '/api/ia/comparacao');
  const pedir = (novo) => gerar({ tickers: tickers.join(','), novo });
  const c = dados?.conteudo;
  return (
    <>
      {!c && !isLoading && (
        <Cartao className="comp-ia">
          <Sparkles size={22} aria-hidden="true" />
          <div><h2>O que essas diferenças querem dizer?</h2><p>A IA explica em que cada empresa se destaca, com os números de cada ponto.</p></div>
          <Botao icone={Sparkles} onClick={() => pedir(false)}>Ler com IA</Botao>
        </Cartao>
      )}
      {isLoading && <EsperandoIA>Comparando {tickers.join(' e ')}…</EsperandoIA>}
      <FalhaDaIA erro={error} repetir={() => pedir(false)} />
      {c && (
        <>
          <Cartao titulo="Leitura da IA"><p className="rel-resumo comp-resumo">{c.resumo}</p><Argumentos itens={c.diferencas} fatos={c.fatos} /></Cartao>
          <Frases titulo="Responda antes de escolher" itens={c.perguntas} icone={CircleHelp} />
          <RodapeDoRelatorio relatorio={dados} isLoading={isLoading} refazer={() => pedir(true)} />
        </>
      )}
    </>
  );
}

function Formulario({ iniciais, isLoading, aoComparar }) {
  const [textos, setTextos] = useState(iniciais);
  const [erros, setErros] = useState(['', '']);
  const mudar = (i, valor) => {
    setTextos(textos.map((t, j) => (j === i ? valor.toUpperCase() : t)));
    setErros(['', '']);
  };
  const enviar = (e) => {
    e.preventDefault();
    const codigos = textos.map(codigoDaB3);
    if (codigos.some((c) => !c)) { setErros(codigos.map((c) => (c ? '' : 'Use o código da B3, como PETR4.'))); return; }
    if (codigos[0] === codigos[1]) { setErros(['', 'Escolha duas empresas diferentes.']); return; }
    aoComparar(codigos);
  };
  return (
    <form className="comp-form" onSubmit={enviar}>
      {['Primeira ação', 'Segunda ação'].map((rotulo, i) => (
        <Campo
          key={rotulo} rotulo={rotulo} value={textos[i]} erro={erros[i]} placeholder={i ? 'VALE3' : 'PETR4'} maxLength={10}
          autoCapitalize="characters" autoComplete="off" spellCheck={false} onChange={(e) => mudar(i, e.target.value)}
        />
      ))}
      <Botao type="submit" icone={ArrowLeftRight} carregando={isLoading}>Comparar</Botao>
    </form>
  );
}

const PARES = [['ITUB4', 'BBAS3'], ['PETR4', 'PRIO3'], ['WEGE3', 'EMBJ3'], ['TAEE11', 'EGIE3']];

export default function CompareStocks() {
  const { assinante } = useConta();
  const [params, setParams] = useSearchParams();
  const a = codigoDaB3(params.get('a') || params.get('ativo'));
  const b = codigoDaB3(params.get('b'));
  const { dados, isLoading, error, executar } = useBusca((sinal, par) => api(`/api/comparar?tickers=${par}`, { sinal }));
  useEffect(() => { if (a && b) executar(`${a},${b}`); }, [a, b, executar]);

  const comparar = ([x, y]) => (x === a && y === b ? executar(`${x},${y}`) : setParams({ a: x, b: y }));
  const atual = dados && !error && dados.tickers.join() === `${a},${b}` ? dados : null;

  return (
    <Pagina icone={Scale} titulo="Comparação" resumo={recursoDaRota('/comparacao').resumo}>
      <Cartao>
        <Formulario key={`${a}-${b}`} iniciais={[a, b]} isLoading={isLoading} aoComparar={comparar} />
        {!b && (
          <div className="ui-exemplos comp-exemplos">
            Experimente:
            {PARES.map((p) => <button key={p[0]} type="button" onClick={() => comparar(p)}>{p.join(' e ')}</button>)}
          </div>
        )}
      </Cartao>
      {!(a && b) && (
        <Cartao>
          <Vazio icone={Scale} titulo={a ? `Com quem comparar ${a}?` : 'Duas empresas, os mesmos números'}>
            Preço, rentabilidade, dívida, crescimento e dividendos, lado a lado. Funciona melhor com empresas do mesmo setor.
          </Vazio>
        </Cartao>
      )}
      <Falha erro={error} repetir={() => executar(`${a},${b}`)} />
      {isLoading && !atual && <Carregando linhas={6} texto="Buscando os indicadores…" />}
      {atual && (
        <>
          <Tabela {...atual} />
          <p className="ui-nota">
            O sinal de vantagem olha um indicador por vez e não diz qual ação é melhor. Compare empresas do mesmo setor: um banco e uma mineradora têm números
            naturalmente diferentes. Dados do Yahoo Finance.
          </p>
          {assinante ? <LeituraDaIA key={`${a}-${b}`} tickers={atual.tickers} /> : (
            <Cartao className="comp-ia">
              <Lock size={22} aria-hidden="true" />
              <div><h2>O que essas diferenças querem dizer?</h2><p>Para assinantes, a IA explica em que cada empresa se destaca, com os números de cada ponto.</p></div>
              <Botao tipo="secundario" para="/planos">Ver planos</Botao>
            </Cartao>
          )}
        </>
      )}
    </Pagina>
  );
}
