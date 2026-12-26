import { CircleHelp, Eye, Minus, Swords, ThumbsDown, ThumbsUp } from 'lucide-react';
import BuscaAtivo from '../components/BuscaAtivo';
import FalhaDaIA from '../components/FalhaDaIA';
import { Anteriores, Argumentos, EsperandoIA, Frases, RodapeDoRelatorio } from '../components/RelatorioIA';
import { Cartao, Pagina, Vazio } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useAtivoDaUrl } from '../hooks/useAtivoDaUrl';
import { useRelatorio } from '../hooks/useRelatorio';
import { data } from '../lib/formato';

const EFEITO = {
  positivo: ['Positiva', ThumbsUp, 'ui-lucro'],
  neutro: ['Neutra', Minus, 'ui-neutro'],
  negativo: ['Negativa', ThumbsDown, 'ui-perda'],
};

function Noticias({ itens, sentimento: s }) {
  if (!itens.length) return null;
  return (
    <Cartao titulo="Notícias recentes" descricao={`${s.positivo} positivas, ${s.neutro} neutras e ${s.negativo} negativas para o ativo, na leitura da IA`}>
      <ul className="rel-noticias">
        {itens.map((n) => {
          const [nome, Icone, classe] = EFEITO[n.efeito];
          return (
            <li key={n.url}>
              <span className={`rel-efeito ${classe}`}><Icone size={15} aria-hidden="true" /> {nome}</span>
              <div><a href={n.url} target="_blank" rel="noopener noreferrer">{n.titulo}</a><small>{[n.fonte, data(n.data)].filter(Boolean).join(', ')}</small></div>
            </li>
          );
        })}
      </ul>
    </Cartao>
  );
}

export default function DoisLados() {
  const [ativo, escolher] = useAtivoDaUrl(); // abrir pelo link só preenche o campo: gerar gasta cota e exige um clique
  const { dados, isLoading, error, anteriores, gerar, abrir } = useRelatorio('dois_lados', '/api/ia/dois-lados');
  const c = dados?.conteudo;
  const analisar = (ticker, novo = false) => { escolher(ticker); gerar({ ticker, novo }); };

  return (
    <Pagina icone={Swords} titulo="Os Dois Lados" resumo={recursoDaRota('/dois-lados').resumo}>
      <Cartao>
        <BuscaAtivo key={ativo} inicial={ativo} isLoading={isLoading} acao="Mostrar os dois lados" aoBuscar={(t) => analisar(t)} />
      </Cartao>
      <FalhaDaIA erro={error} repetir={ativo && (() => analisar(ativo))} />
      {isLoading && <EsperandoIA>Montando os dois lados de {ativo}…</EsperandoIA>}
      {!c && !isLoading && !error && (
        <Cartao>
          <Vazio icone={Swords} titulo={ativo ? `Pronto para analisar ${ativo}` : 'Escolha uma empresa para começar'}>
            A IA lê os indicadores, os preços e as notícias recentes, e monta os melhores argumentos a favor e contra. Cada um vem com o número que o sustenta.
          </Vazio>
        </Cartao>
      )}

      {c && (
        <>
          <Cartao titulo={`${c.ticker}: ${c.nome}`}><p className="rel-resumo">{c.resumo}</p></Cartao>
          <div className="ui-grade">
            <section className="ui-cartao rel-lado rel-lado-favor">
              <h2><ThumbsUp size={19} aria-hidden="true" /> O que pesa a favor</h2>
              <Argumentos itens={c.a_favor} fatos={c.fatos} />
            </section>
            <section className="ui-cartao rel-lado rel-lado-contra">
              <h2><ThumbsDown size={19} aria-hidden="true" /> O que pesa contra</h2>
              <Argumentos itens={c.contra} fatos={c.fatos} />
            </section>
          </div>
          <Noticias itens={c.noticias} sentimento={c.sentimento} />
          <div className="ui-grade">
            <Frases titulo="O que acompanhar" itens={c.acompanhar} icone={Eye} />
            <Frases titulo="Responda antes de decidir" itens={c.perguntas} icone={CircleHelp} />
          </div>
          <RodapeDoRelatorio relatorio={dados} isLoading={isLoading} refazer={() => analisar(c.ticker, true)} />
        </>
      )}
      <Anteriores itens={anteriores} atual={dados?.id} abrir={abrir} />
    </Pagina>
  );
}
