import { Activity, AlertTriangle, BookOpen, Minus, TrendingDown, TrendingUp } from 'lucide-react';
import { useEffect, useState } from 'react';
import BuscaAtivo from '../components/BuscaAtivo';
import ConviteIA from '../components/ConviteIA';
import { Botao, Carregando, Cartao, Falha, Pagina, Segmentos, Vazio } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useAtivoDaUrl } from '../hooks/useAtivoDaUrl';
import { useBusca } from '../hooks/useBusca';
import { api } from '../lib/api';
import { moeda } from '../lib/formato';
import './Insights.css';

const SINAL = {
  bullish: ['Para cima', TrendingUp, 'ui-lucro'],
  bearish: ['Para baixo', TrendingDown, 'ui-perda'],
  warning: ['Atenção', AlertTriangle, 'ins-atencao'],
  neutral: ['Neutro', Minus, 'ui-neutro'],
};

const GRUPOS = [
  { id: 'todos', nome: 'Todos' },
  { id: 'technical', nome: 'Preço e volume' },
  { id: 'predictive', nome: 'Comportamento' },
  { id: 'risk', nome: 'Risco' },
];

const MESES = 'JFMAMJJASOND';

/** Desenho pequeno do caminho recente. Os números estão no texto do cartão. */
function Mini({ pontos, porMes }) {
  if (pontos.length < 3) return null;
  const [menor, maior] = [Math.min(...pontos, porMes ? 0 : Infinity), Math.max(...pontos, porMes ? 0 : -Infinity)];
  const altura = (v) => 36 - ((v - menor) / (maior - menor || 1)) * 32;
  if (porMes) {
    const zero = altura(0);
    return (
      <svg className="ins-mini" viewBox="0 0 240 52" role="img" aria-label="Variação média de cada mês">
        {pontos.map((v, i) => (
          <g key={i}>
            <rect x={i * 20 + 5} y={Math.min(zero, altura(v))} width="10" height={Math.max(1, Math.abs(altura(v) - zero))} rx="2" fill={v >= 0 ? 'var(--signal-profit)' : 'var(--signal-loss)'} />
            <text x={i * 20 + 10} y="50" textAnchor="middle">{MESES[i]}</text>
          </g>
        ))}
      </svg>
    );
  }
  const passo = 240 / (pontos.length - 1);
  return (
    <svg className="ins-mini" viewBox="0 0 240 40" preserveAspectRatio="none" aria-hidden="true">
      <polyline points={pontos.map((v, i) => `${(i * passo).toFixed(1)},${altura(v).toFixed(1)}`).join(' ')} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

function Leitura({ c }) {
  const [nome, Icone, classe] = SINAL[c.signal];
  return (
    <Cartao className="ins-cartao">
      <div className="ins-topo"><h2>{c.title}</h2><span className={classe}><Icone size={15} aria-hidden="true" /> {nome}</span></div>
      <p className="ins-valor">{c.value}</p>
      <Mini pontos={c.sparkline} porMes={c.id === 'seasonality'} />
      <p className="ins-texto">{c.description}</p>
    </Cartao>
  );
}

export default function Insights() {
  const [ativo, abrir] = useAtivoDaUrl();
  const [grupo, setGrupo] = useState('todos');
  const { dados, isLoading, error, executar } = useBusca((sinal, t) => api(`/api/insights/${encodeURIComponent(t)}`, { sinal }));
  useEffect(() => { if (ativo) executar(ativo); }, [ativo, executar]);
  const visiveis = dados?.cards.filter((c) => grupo === 'todos' || c.category === grupo) || [];

  return (
    <Pagina
      icone={Activity} titulo="Insights" resumo={recursoDaRota('/insights').resumo}
      acoes={<Botao tipo="secundario" pequeno icone={BookOpen} para="/aprender/insights">Como ler</Botao>}
    >
      <Cartao>
        <BuscaAtivo key={ativo} inicial={ativo} isLoading={isLoading} aoBuscar={(t) => (t === ativo ? executar(t) : abrir(t))} />
      </Cartao>
      {!ativo && (
        <Cartao>
          <Vazio icone={Activity} titulo="Dez perguntas sobre o comportamento do preço">
            O volume está fora do comum? Quanto a ação costuma oscilar? Como ela foi neste mês nos outros anos? Cada resposta vem com o número e um gráfico.
          </Vazio>
        </Cartao>
      )}
      <Falha erro={error} repetir={() => executar(ativo)} />
      {isLoading && !dados && <Carregando linhas={5} texto={`Fazendo as contas de ${ativo}…`} />}
      {dados && !error && (
        <>
          <div className="ins-barra">
            <p><strong>{dados.ticker}</strong> {moeda(dados.price)}</p>
            <Segmentos rotulo="Mostrar" opcoes={GRUPOS} valor={grupo} aoMudar={setGrupo} />
          </div>
          <div className="ins-grade">{visiveis.map((c) => <Leitura key={c.id} c={c} />)}</div>
          <p className="ui-nota">São contas sobre o que o preço já fez, sem inteligência artificial e sem previsão. Dois cartões podem discordar, e isso é normal: cada um olha uma coisa. Dados do Yahoo Finance.</p>
          <ConviteIA rota={`/dois-lados?ativo=${dados.ticker}`} titulo={`Os dois lados de ${dados.ticker}`}>
            Some a estas leituras o que os balanços e as notícias dizem, a favor e contra.
          </ConviteIA>
        </>
      )}
    </Pagina>
  );
}
