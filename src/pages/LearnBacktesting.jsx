import Guia, { Cuidado, Passo, Termos } from '../components/Guia';

export default function LearnBacktesting() {
  return (
    <Guia
      rota="/backtesting" titulo="Como usar o Backtesting"
      resumo="Uma resposta para: se eu tivesse seguido esta regra, teria ganhado mais do que só guardando?"
    >
      <Passo titulo="Escolha a regra">
        <p>Uma regra diz quando comprar e quando vender, sem palpite no meio do caminho.</p>
        <Termos itens={[
          ['Cruzamento de médias', 'Compra quando a média curta passa para cima da longa. Segue tendências: ganha nas altas compridas e perde quando o preço anda de lado.'],
          ['RSI', 'Compra depois de quedas rápidas e vende depois de altas rápidas. Faz o contrário: vai melhor quando o preço anda de lado.'],
          ['Bandas de Bollinger', 'Compra quando o preço sai da faixa normal por baixo e vende quando sai por cima.'],
        ]}
        />
      </Passo>

      <Passo titulo="Ajuste e teste">
        <p>Informe quanto dinheiro usar, os números da regra, a ação e o período. Os valores que já vêm preenchidos são os mais usados. Prefira 5 anos: quanto mais altas e quedas o teste pegar, mais ele diz.</p>
      </Passo>

      <Passo titulo="Compare com não fazer nada">
        <p>O número mais importante é a comparação com comprar no primeiro dia e guardar. Se a regra rendeu menos que isso, ela deu trabalho e custo para nada.</p>
        <Termos itens={[
          ['Rendimento por ano', 'O ganho dividido pelos anos, em juros compostos. Serve para comparar com a renda fixa.'],
          ['Maior queda no caminho', 'O pior momento: quanto o dinheiro caiu do ponto mais alto ao mais baixo. Pergunte se você teria aguentado sem vender.'],
          ['Operações com lucro', 'De cada 100 compras, quantas deram certo. Uma regra pode acertar pouco e ainda ganhar, se os acertos forem grandes.'],
          ['Ganhos ÷ perdas', 'Tudo o que ganhou dividido por tudo o que perdeu. Abaixo de 1, a regra perdeu dinheiro.'],
          ['Índice de Sharpe', 'Quanto rendeu para cada unidade de sobe e desce. Quanto maior, mais tranquilo foi o caminho.'],
        ]}
        />
      </Passo>

      <Passo titulo="Veja onde ela comprou e vendeu">
        <p>No gráfico do preço, a seta para cima marca a compra e a seta para baixo, a venda. Olhe se a regra entra cedo ou só depois que boa parte da alta já passou.</p>
      </Passo>

      <Passo titulo="Desconfie do resultado bom demais">
        <ul>
          <li>Com menos de dez operações, o resultado pode ser só sorte.</li>
          <li>Se você testou muitos números até achar o melhor, achou o que funcionou no passado, e não o que vai funcionar.</li>
          <li>A simulação não conta imposto, nem a diferença entre o preço de fechamento e o que você conseguiria na prática.</li>
        </ul>
        <Cuidado>Repita o teste com outras ações e períodos, sem mexer nos números. Se a regra só funciona em um caso, ela não é uma boa regra.</Cuidado>
      </Passo>
    </Guia>
  );
}
