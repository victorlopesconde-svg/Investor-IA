import { Calculator } from 'lucide-react';
import { useEffect, useState } from 'react';
import Barras from '../components/Barras';
import BuscaAtivo from '../components/BuscaAtivo';
import ConviteIA from '../components/ConviteIA';
import { Aviso, Campo, Carregando, Cartao, Falha, Pagina, Segmentos, Variacao, Vazio } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useAtivoDaUrl } from '../hooks/useAtivoDaUrl';
import { useBusca } from '../hooks/useBusca';
import { useCampos } from '../hooks/useCampos';
import { api } from '../lib/api';
import { bazin, distancia, graham } from '../lib/calculos';
import { moeda, numero, pct } from '../lib/formato';
import './PrecoJusto.css';

/** "12,3% abaixo desta referência". Sem cor de ganho ou perda: estar abaixo não é sinal de compra. */
function Leitura({ preco, referencia }) {
  const d = distancia(preco, referencia);
  if (d === null) return null;
  if (Math.abs(d) < 0.5) return <p>O preço atual está praticamente igual a esta referência.</p>;
  return <p>O preço atual está <strong>{pct(Math.abs(d), { casas: 1 })} {d < 0 ? 'abaixo' : 'acima'}</strong> desta referência.</p>;
}

function Metodo({ nome, valor, motivo, conta, preco, children }) {
  return (
    <Cartao titulo={nome} className="pj-metodo">
      <p className="pj-valor">{valor ? moeda(valor) : 'Não se aplica'}</p>
      {valor ? <Leitura preco={preco} referencia={valor} /> : <p>{motivo}</p>}
      {valor && <p className="pj-conta">{conta}</p>}
      <p className="ui-nota">{children}</p>
    </Cartao>
  );
}

function Contas({ dados: d }) {
  const [base, setBase] = useState('12m');
  const { campos, valores: v, preencher } = useCampos({
    lucro: { valor: d.lucro_por_acao, min: -1e6, max: 1e6, opcional: true },
    patrimonio: { valor: d.patrimonio_por_acao, min: -1e6, max: 1e6, opcional: true },
    dividendo: { valor: d.dividendos_12m, max: 1e6, casas: 4, opcional: true },
    retorno: { valor: 6, min: 1, max: 30 },
    margem: { valor: 0, max: 80 },
  });
  const desconto = 1 - (campos.margem.erro ? 0 : v.margem || 0) / 100;
  const g = d.aceita_graham ? graham(v.lucro, v.patrimonio) : null;
  const b = campos.retorno.erro ? null : bazin(v.dividendo, v.retorno);
  const comMargem = (valor) => (valor ? valor * desconto : null);

  const mudarBase = (nova) => {
    setBase(nova);
    preencher({ dividendo: nova === '12m' ? d.dividendos_12m : d.dividendos_media_5a });
  };

  return (
    <>
      <div className="pj-topo">
        <div><h2>{d.ticker}</h2><p>{d.nome}{d.setor !== '—' && `, ${d.setor}`}</p></div>
        <div className="pj-preco"><strong>{moeda(d.preco)}</strong><Variacao valor={d.variacao_dia} /></div>
      </div>
      {d.avisos.length > 0 && <Aviso tipo="atencao" titulo="Leia antes de usar o resultado"><ul className="pj-avisos">{d.avisos.map((a) => <li key={a}>{a}</li>)}</ul></Aviso>}

      <Cartao titulo="Premissas" descricao="Já vêm preenchidas com os últimos dados. Mude para testar outros cenários.">
        <div className="ui-formulario">
          {d.aceita_graham && <Campo rotulo="Lucro por ação" prefixo="R$" dica="Últimos 12 meses" {...campos.lucro} />}
          {d.aceita_graham && <Campo rotulo="Patrimônio por ação" prefixo="R$" dica="Do último balanço" {...campos.patrimonio} />}
          <Campo rotulo="Dividendos por ano" prefixo="R$" dica={d.tipo === 'FIIs' ? 'Por cota' : 'Por ação'} {...campos.dividendo} />
          <Campo rotulo="Retorno mínimo em dividendos" sufixo="% ao ano" dica="Bazin usava 6%" {...campos.retorno} />
          <Campo rotulo="Margem de segurança" sufixo="%" dica="Desconto extra para errar menos" {...campos.margem} />
        </div>
        {d.dividendos_media_5a > 0 && d.anos_de_dividendos > 1 && (
          <div className="pj-base">
            <span>Base dos dividendos</span>
            <Segmentos rotulo="Base dos dividendos" valor={base} aoMudar={mudarBase} opcoes={[{ id: '12m', nome: 'Últimos 12 meses' }, { id: 'media', nome: `Média de ${d.anos_de_dividendos} anos` }]} />
          </div>
        )}
      </Cartao>

      <div className="ui-grade">
        <Metodo
          nome="Fórmula de Graham" valor={comMargem(g)} preco={d.preco}
          motivo={d.aceita_graham ? 'A conta precisa de lucro e patrimônio positivos.' : 'A fórmula foi feita para empresas, não para fundos.'}
          conta={`√(22,5 × ${numero(v.lucro)} × ${numero(v.patrimonio)})${desconto < 1 ? ` com ${pct(v.margem, { casas: 0 })} de desconto` : ''}`}
        >
          Junta lucro e patrimônio. Não olha dívida nem crescimento, e costuma dar valores baixos demais para empresas de tecnologia e serviços, que têm pouco patrimônio.
        </Metodo>
        <Metodo
          nome="Método de Bazin" valor={comMargem(b)} preco={d.preco}
          motivo="Não há dividendos para fazer a conta."
          conta={`${numero(v.dividendo, 2)} ÷ ${pct(v.retorno, { casas: v.retorno % 1 ? 1 : 0 })}${desconto < 1 ? ` com ${pct(v.margem, { casas: 0 })} de desconto` : ''}`}
        >
          É o maior preço em que os dividendos ainda rendem o mínimo que você quer. Só faz sentido se a empresa continuar pagando parecido.
        </Metodo>
      </div>

      {(g || b) && (
        <Cartao titulo="Lado a lado">
          <Barras
            rotulo="Preço atual e referências"
            itens={[
              { nome: 'Preço atual', valor: d.preco, texto: moeda(d.preco), destaque: true },
              g && { nome: 'Graham', valor: comMargem(g), texto: moeda(comMargem(g)) },
              b && { nome: 'Bazin', valor: comMargem(b), texto: moeda(comMargem(b)) },
            ].filter(Boolean)}
          />
        </Cartao>
      )}
      <p className="ui-nota">
        São duas contas simples, úteis para comparar e fazer perguntas, e não um preço-alvo nem uma recomendação. Se os dois métodos discordam muito,
        vale entender o motivo.
      </p>
      <ConviteIA rota={`/dois-lados?ativo=${d.ticker}`} titulo={`Os dois lados de ${d.ticker}`}>
        Preço é só parte da história. A IA monta os melhores argumentos a favor e contra, com os números de cada um.
      </ConviteIA>
    </>
  );
}

export default function PrecoJusto() {
  const [ativo, abrir] = useAtivoDaUrl();
  const { dados, isLoading, error, executar } = useBusca((sinal, t) => api(`/api/preco-justo/${encodeURIComponent(t)}`, { sinal }));
  useEffect(() => { if (ativo) executar(ativo); }, [ativo, executar]);

  return (
    <Pagina icone={Calculator} titulo="Preço Justo" resumo={recursoDaRota('/preco-justo').resumo}>
      <Cartao>
        <BuscaAtivo key={ativo} inicial={ativo} isLoading={isLoading} acao="Calcular" aoBuscar={(t) => (t === ativo ? executar(t) : abrir(t))} />
      </Cartao>
      {!ativo && (
        <Cartao>
          <Vazio icone={Calculator} titulo="Duas contas clássicas, passo a passo">
            Graham parte do lucro e do patrimônio por ação. Bazin parte dos dividendos. Você vê de onde sai cada número e muda as premissas para testar outros cenários.
          </Vazio>
        </Cartao>
      )}
      <Falha erro={error} repetir={() => executar(ativo)} />
      {isLoading && !dados && <Carregando linhas={4} texto={`Buscando os dados de ${ativo}…`} />}
      {dados && !error && <Contas key={dados.ticker} dados={dados} />}
    </Pagina>
  );
}
