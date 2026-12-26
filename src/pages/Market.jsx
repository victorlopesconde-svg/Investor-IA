import { ArrowUpDown, RefreshCw } from 'lucide-react';
import { useEffect, useState } from 'react';
import StockModal from '../components/StockModal';
import { Aviso, Botao, Carregando, Cartao, Falha, Pagina, Variacao } from '../components/ui';
import { recursoDaRota } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import { useBusca } from '../hooks/useBusca';
import { api } from '../lib/api';
import { data, dataHora, moeda } from '../lib/formato';
import './Market.css';

function Lista({ titulo, itens, vazio, abrir }) {
  return (
    <Cartao titulo={titulo}>
      {itens.length === 0 ? <p className="ui-nota">{vazio}</p> : (
        <ol className="market-lista">
          {itens.map((a) => {
            const dentro = (
              <>
                <span className="market-nome"><strong>{a.ticker}</strong><small>{a.nome}</small></span>
                <span className="market-preco">{moeda(a.preco)}</span>
                <span className="market-variacao"><Variacao valor={a.variacao} /></span>
              </>
            );
            return <li key={a.ticker}>{abrir ? <button type="button" onClick={() => abrir(a.ticker)}>{dentro}</button> : <div>{dentro}</div>}</li>;
          })}
        </ol>
      )}
    </Cartao>
  );
}

export default function Market() {
  const { logado } = useConta();
  const { dados, isLoading, error, executar } = useBusca((sinal) => api('/api/mercado/altas-e-quedas', { publico: true, sinal }));
  const [ativo, setAtivo] = useState(null);
  useEffect(() => { executar(); }, [executar]);
  const abrir = logado ? setAtivo : null; // a ficha da empresa exige conta (gratuita)

  return (
    <Pagina
      icone={ArrowUpDown} titulo="Altas e Quedas" resumo={recursoDaRota('/mercado').resumo}
      acoes={<Botao tipo="secundario" pequeno icone={RefreshCw} carregando={isLoading} onClick={() => executar()}>Atualizar</Botao>}
    >
      <Falha erro={error} repetir={executar} />
      {!dados && !error && <Carregando linhas={8} texto="Buscando as cotações…" />}
      {dados && (
        <>
          <p className="market-resumo">
            Das {dados.total} ações acompanhadas, <strong>{dados.subindo} subiram</strong> e <strong>{dados.caindo} caíram</strong> no pregão de {data(dados.pregao)}.
          </p>
          <div className="ui-grade">
            <Lista titulo="Maiores altas" itens={dados.altas} vazio="Nenhuma ação da lista subiu." abrir={abrir} />
            <Lista titulo="Maiores quedas" itens={dados.quedas} vazio="Nenhuma ação da lista caiu." abrir={abrir} />
          </div>
          <p className="ui-nota">
            Variação em relação ao fechamento anterior. Atualizado em {dataHora(dados.atualizado_em)}, com atraso de cerca de 15 minutos.
            Subir ou cair muito num dia não diz se a empresa é boa ou ruim.
          </p>
        </>
      )}
      {!logado && (
        <Aviso tipo="info" titulo="Quer ver a ficha de cada empresa?" acoes={<Botao pequeno para="/login?modo=criar">Criar conta grátis</Botao>}>
          Com a conta gratuita você abre os indicadores, acompanha sua carteira e cria alertas de preço.
        </Aviso>
      )}
      {ativo && <StockModal ticker={ativo} onClose={() => setAtivo(null)} />}
    </Pagina>
  );
}
