import { BookOpen, Search } from 'lucide-react';
import { useState } from 'react';
import { Botao, Campo, Cartao, Pagina, Vazio } from '../components/ui';
import './BasicIndicators.css';

/** [nome, o que é, como ler, cuidado] */
const GRUPOS = [
  ['Preço', [
    ['P/L', 'O preço da ação dividido pelo lucro por ação. Um P/L de 8 diz que o preço equivale a 8 anos do lucro atual.', 'Entre empresas parecidas, menor costuma ser mais barato.', 'Empresa que cresce rápido costuma ter P/L alto porque o lucro ainda vai aumentar. P/L negativo é prejuízo.'],
    ['P/VP', 'O preço dividido pelo patrimônio por ação: quanto você paga por R$ 1 do que a empresa tem.', 'Abaixo de 1, o mercado paga menos do que está no balanço.', 'Muito baixo pode ser aviso, e não desconto: talvez o mercado não acredite nesse patrimônio.'],
    ['EV/EBITDA', 'O valor da empresa com as dívidas, dividido pela geração de caixa da operação.', 'Menor costuma ser mais barato. Bom para comparar empresas com dívidas diferentes.', 'Ignora o dinheiro gasto em máquinas e obras, que em alguns setores é enorme.'],
  ]],
  ['Rentabilidade', [
    ['ROE', 'O lucro dividido pelo patrimônio: quanto a empresa ganha com o dinheiro dos sócios.', 'Maior é melhor. Compare com a Selic: abaixo dela, o dinheiro renderia mais parado.', 'Muita dívida aumenta o ROE sem a empresa ter melhorado.'],
    ['ROA', 'O lucro dividido por tudo o que a empresa tem.', 'Maior é melhor, comparando com o mesmo setor.', 'Bancos têm ROA baixo por natureza, perto de 1% a 2%.'],
    ['ROIC', 'O lucro da operação dividido por todo o dinheiro investido, dos sócios e dos credores.', 'Maior é melhor. Precisa ser maior que o custo da dívida.', 'Não serve para bancos, em que o dinheiro dos outros é a matéria-prima.'],
    ['Margem líquida', 'Quanto sobra de lucro em cada R$ 100 vendidos.', 'Maior é melhor, comparando com o mesmo setor.', 'Supermercado vive com margem pequena e muito volume; software, o contrário.'],
  ]],
  ['Dívida', [
    ['DL/EBITDA', 'A dívida, já descontado o caixa, dividida pela geração de caixa de um ano. É mais ou menos em quantos anos ela pagaria tudo.', 'Menor é melhor. Até 2 costuma ser confortável; acima de 3 pede atenção.', 'Empresas de energia e saneamento aguentam mais dívida porque a receita é previsível.'],
    ['DL/PL', 'A dívida, já descontado o caixa, dividida pelo patrimônio.', 'Menor é melhor. Acima de 1, ela deve mais do que tem de patrimônio.', 'Não serve para bancos e seguradoras.'],
  ]],
  ['Crescimento', [
    ['CAGR da receita', 'Quanto as vendas cresceram por ano, em média, em 5 anos.', 'Maior é melhor. Precisa ganhar da inflação para ser crescimento de verdade.', 'Um ano muito ruim no começo da conta faz o número parecer ótimo.'],
    ['CAGR do lucro', 'Quanto o lucro cresceu por ano, em média, em 5 anos.', 'Maior é melhor, desde que as vendas também cresçam.', 'Lucro por venda de um ativo não se repete. Não dá para calcular se houve prejuízo no começo.'],
  ]],
  ['Dividendos', [
    ['Dividend yield', 'Os dividendos de 12 meses divididos pelo preço da ação.', 'Maior quer dizer mais renda para cada real investido.', 'Preço em queda e dividendo extraordinário também aumentam o yield. Veja se a empresa paga todo ano.'],
    ['Payout', 'A parte do lucro que vira dividendo.', 'Depende da fase: empresa madura distribui mais, empresa em crescimento guarda mais.', 'Acima de 100%, ela paga mais do que lucra, e isso não dura.'],
    ['CAGR dos dividendos', 'Quanto os dividendos cresceram por ano, em média, em 5 anos.', 'Maior é melhor, se o lucro acompanhar.', 'Um pagamento extraordinário no fim da conta distorce tudo.'],
  ]],
  ['Risco e governança', [
    ['Beta', 'Quanto a ação balança quando o Ibovespa se move. Beta 1,3 quer dizer 30% a mais que o mercado.', 'Não há melhor ou pior: depende de quanto sobe e desce você aguenta.', 'É calculado com o passado e muda com o tempo.'],
    ['Negociações de quem é de dentro', 'Compras e vendas de ações feitas por diretores, conselheiros e controladores. A regra é a Resolução CVM 44.', 'Controlador comprando costuma ser bom sinal. Venda pode ter mil motivos.', 'A empresa divulga por mês, até o dia 10 do mês seguinte: a informação chega com atraso.'],
  ]],
];

const semAcento = (t) => t.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

export default function BasicIndicators() {
  const [busca, setBusca] = useState('');
  const termo = semAcento(busca.trim());
  const grupos = GRUPOS
    .map(([nome, itens]) => [nome, itens.filter(([titulo, oQueE]) => semAcento(`${nome} ${titulo} ${oQueE}`).includes(termo))])
    .filter(([, itens]) => itens.length > 0);

  return (
    <Pagina icone={BookOpen} titulo="Indicadores básicos" resumo="O que cada número diz, como ler e onde ele engana.">
      <Campo rotulo="Procurar um indicador" sufixo={<Search size={17} aria-hidden="true" />} value={busca} placeholder="P/L, dívida, dividendos…" onChange={(e) => setBusca(e.target.value)} type="search" className="ind-busca" />
      {grupos.length === 0 && (
        <Cartao><Vazio icone={Search} titulo={`Nada encontrado para "${busca}"`} acoes={<Botao tipo="secundario" onClick={() => setBusca('')}>Ver todos</Botao>} /></Cartao>
      )}
      {grupos.map(([nome, itens]) => (
        <section key={nome} className="ind-grupo">
          <h2>{nome}</h2>
          <div className="ind-grade">
            {itens.map(([titulo, oQueE, comoLer, cuidado]) => (
              <article key={titulo} className="ui-cartao">
                <h3>{titulo}</h3>
                <p>{oQueE}</p>
                <dl><dt>Como ler</dt><dd>{comoLer}</dd><dt>Onde engana</dt><dd>{cuidado}</dd></dl>
              </article>
            ))}
          </div>
        </section>
      ))}
      <p className="ui-nota">Nenhum indicador decide sozinho. Compare sempre com empresas do mesmo setor e com a própria empresa em outros anos.</p>
    </Pagina>
  );
}
