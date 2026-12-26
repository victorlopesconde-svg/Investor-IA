import { ListOrdered } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { recursoDaRota } from '../config/recursos';
import { useBusca } from '../hooks/useBusca';
import { api } from '../lib/api';
import { codigoDaB3 } from '../lib/ativo';
import StockModal from './StockModal';
import { Botao, Campo, Carregando, Cartao, Falha, Pagina } from './ui';
import './MagicFormula.css';

const SETORES = [
  ['Bancos e seguros', 'ITUB4, BBDC4, BBAS3, SANB11, BPAC11, BBSE3, CXSE3'],
  ['Energia elétrica', 'EQTL3, CPFE3, CMIG4, TAEE11, EGIE3, ENGI11, ENEV3'],
  ['Petróleo e combustíveis', 'PETR4, PRIO3, RECV3, BRAV3, UGPA3, VBBR3'],
  ['Mineração e siderurgia', 'VALE3, GGBR4, CSNA3, USIM5, CMIN3'],
  ['Saúde', 'RADL3, HAPV3, RDOR3, FLRY3, HYPE3'],
  ['Construção e shoppings', 'CYRE3, MRVE3, EZTC3, DIRR3, MULT3'],
];

const separar = (texto) => [...new Set(texto.split(/[\s,;]+/).filter(Boolean))];
const brasileiro = (v) => (v === 'N/A' ? '—' : v.replace('.', ','));

function Formulario({ inicial, isLoading, aoEnviar }) {
  const [texto, setTexto] = useState(inicial);
  const [erro, setErro] = useState('');
  const enviar = (valor) => {
    const lista = separar(valor);
    const errado = lista.find((c) => !codigoDaB3(c));
    if (errado) { setErro(`"${errado}" não parece um código da B3.`); return; }
    const codigos = [...new Set(lista.map(codigoDaB3))];
    if (codigos.length < 5 || codigos.length > 10) { setErro(`Informe de 5 a 10 ações. Você informou ${codigos.length}.`); return; }
    setErro('');
    setTexto(codigos.join(', '));
    aoEnviar(codigos.join(','));
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); enviar(texto); }}>
      <div className="fm-linha">
        <Campo
          rotulo="De 5 a 10 ações" dica="Separe com vírgula ou espaço" erro={erro} value={texto} maxLength={120} placeholder="PETR4, VALE3, ITUB4, WEGE3, ABEV3"
          autoCapitalize="characters" autoComplete="off" spellCheck={false} onChange={(e) => { setTexto(e.target.value.toUpperCase()); setErro(''); }}
        />
        <Botao type="submit" icone={ListOrdered} carregando={isLoading}>Classificar</Botao>
      </div>
      <div className="ui-exemplos">
        Listas prontas:
        {SETORES.map(([nome, codigos]) => <button key={nome} type="button" onClick={() => enviar(codigos)}>{nome}</button>)}
      </div>
    </form>
  );
}

export default function MagicFormula() {
  const [params, setParams] = useSearchParams();
  const lista = (params.get('acoes') || '').toUpperCase();
  const [ficha, setFicha] = useState(null);
  const { dados, isLoading, error, executar } = useBusca((sinal, t) => api(`/api/formula-magica?tickers=${encodeURIComponent(t)}`, { sinal }));
  useEffect(() => { if (lista) executar(lista); }, [lista, executar]);

  return (
    <Pagina icone={ListOrdered} titulo="Fórmula Mágica" resumo={recursoDaRota('/formula-magica').resumo}>
      <Cartao>
        <Formulario key={lista} inicial={lista.split(',').join(', ')} isLoading={isLoading} aoEnviar={(t) => (t === lista ? executar(t) : setParams({ acoes: t }))} />
      </Cartao>
      <Falha erro={error} repetir={() => executar(lista)} />
      {isLoading && !dados && <Carregando linhas={5} texto="Buscando os balanços…" />}
      {dados && !error && (
        <Cartao titulo="Classificação" descricao="Quanto menos pontos, melhor a combinação de preço baixo e lucro alto">
          <div className="ui-tabela-caixa">
            <table className="ui-tabela">
              <thead><tr><th>Ação</th><th>P/L</th><th>ROE</th><th>Pontos</th></tr></thead>
              <tbody>
                {dados.map((d, i) => (
                  <tr key={d['Nome da Ação']}>
                    <td><span className="fm-lugar">{i + 1}º</span><button type="button" className="ui-link" onClick={() => setFicha(d['Nome da Ação'])}>{d['Nome da Ação']}</button></td>
                    <td>{brasileiro(d['P/L'])}<span className="ui-sub">{d['Nota P/L']}ª em preço</span></td>
                    <td>{brasileiro(d['ROE (%)'])}<span className="ui-sub">{d['Nota ROE']}ª em lucro</span></td>
                    <td><strong>{d['Pontuação Final']}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Cartao>
      )}
      <Cartao titulo="Como funciona">
        <ol className="fm-passos">
          <li>As ações são ordenadas da mais barata para a mais cara em relação ao lucro (P/L). A mais barata ganha o 1º lugar.</li>
          <li>Depois, da mais para a menos rentável (ROE). A mais rentável ganha o 1º lugar.</li>
          <li>A pontuação é a soma dos dois lugares. Empresa com prejuízo ou sem dado vai para o fim da fila.</li>
        </ol>
        <p className="ui-nota">
          Esta é uma versão simplificada do método de Joel Greenblatt. A original usa EV/EBIT e retorno sobre o capital, compara centenas de empresas e deixa de fora
          bancos e elétricas. Lucro fora do comum em um ano, por venda de um ativo por exemplo, pode colocar uma empresa no topo sem merecer. Use como ponto de partida
          para estudar, e não como lista de compra.
        </p>
      </Cartao>
      {ficha && <StockModal ticker={ficha} onClose={() => setFicha(null)} />}
    </Pagina>
  );
}
