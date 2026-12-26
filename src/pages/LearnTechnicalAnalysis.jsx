import Guia, { Cuidado, Passo, Termos } from '../components/Guia';

export default function LearnTechnicalAnalysis() {
  return (
    <Guia
      rota="/analise-tecnica" titulo="Como usar a Análise Técnica"
      resumo="Ela lê o caminho do preço. Não olha lucro, dívida nem notícias."
    >
      <Passo titulo="Escolha a ação e o período">
        <p>Digite o código, como PETR4, e escolha de 1 mês a 1 ano. Períodos curtos mostram o detalhe dos últimos dias; os longos mostram a direção maior. Vale olhar os dois.</p>
      </Passo>

      <Passo titulo="Leia as velas">
        <p>Cada vela do gráfico é um dia. O corpo vai do preço de abertura ao de fechamento, e os riscos finos mostram o máximo e o mínimo do dia.</p>
        <Termos itens={[
          ['Vela vazada', 'O preço fechou acima de onde abriu: dia de alta.'],
          ['Vela cheia', 'O preço fechou abaixo de onde abriu: dia de queda.'],
        ]}
        />
      </Passo>

      <Passo titulo="Ligue as linhas que ajudam">
        <p>Os botões acima do gráfico ligam e desligam cada linha. Comece com poucas.</p>
        <Termos itens={[
          ['Médias de 20, 50 e 200 dias', 'O preço médio dos últimos dias, atualizado a cada pregão. Preço acima da média indica que quem comprou nesse período está, em média, ganhando. A de 200 dias mostra a tendência longa.'],
          ['Bandas de Bollinger', 'Uma faixa em volta da média de 20 dias que alarga quando o preço balança muito. Encostar na borda mostra um movimento forte, e não que ele vai voltar.'],
          ['Reta do período', 'A linha reta que melhor resume o caminho do preço no período escolhido.'],
          ['Suporte e resistência', 'Preços em que o movimento já parou antes. Suporte fica abaixo do preço atual, e resistência, acima.'],
        ]}
        />
      </Passo>

      <Passo titulo="Confirme com volume, RSI e MACD">
        <Termos itens={[
          ['Volume', 'Quantas ações foram negociadas. Uma alta com muito volume tem mais gente por trás do que uma alta com pouco.'],
          ['RSI', 'Vai de 0 a 100. Acima de 70, o preço subiu muito rápido; abaixo de 30, caiu muito rápido. Uma ação pode ficar semanas nessas zonas.'],
          ['MACD', 'Compara uma média rápida com uma lenta. Barras acima de zero mostram a alta ganhando força, e abaixo de zero, perdendo.'],
        ]}
        />
      </Passo>

      <Passo titulo="Veja os níveis e os padrões">
        <Termos itens={[
          ['Retrações de Fibonacci', 'Dividem a distância entre o menor e o maior preço recente em proporções que muita gente acompanha, como 38,2% e 61,8%. São pontos de atenção, não barreiras.'],
          ['Padrões de candles', 'Formatos conhecidos, como o martelo e o engolfo. A tela mostra o mais recente primeiro, com a explicação de cada um.'],
        ]}
        />
        <Cuidado>Nenhum destes sinais funciona sempre, e a maioria erra bastante sozinha. Eles descrevem o que já aconteceu. Antes de decidir, olhe também a empresa: lucro, dívida e preço em relação ao que ela vale.</Cuidado>
      </Passo>
    </Guia>
  );
}
