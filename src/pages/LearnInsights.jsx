import Guia, { Cuidado, Passo, Termos } from '../components/Guia';

export default function LearnInsights() {
  return (
    <Guia
      rota="/insights" titulo="Como ler os Insights"
      resumo="Dez contas sobre preço, volume e risco, cada uma em um cartão."
    >
      <Passo titulo="O que há em cada cartão">
        <Termos itens={[
          ['Número em destaque', 'O resultado da conta, com a explicação logo abaixo.'],
          ['Sinal', '"Para cima" e "Para baixo" dizem para onde o preço vem andando. "Atenção" mostra algo fora do comum. "Neutro" quer dizer que não há nada especial.'],
          ['Desenho', 'O caminho recente do que está sendo medido.'],
        ]}
        />
      </Passo>

      <Passo titulo="Preço e volume">
        <Termos itens={[
          ['Anomalia de Volume', 'Compara os negócios do último pregão com a média de 20. Muito acima do normal costuma ter um motivo: vale procurar a notícia.'],
          ['Força do Movimento', 'Nota de 0 a 100 que junta o RSI e a distância do preço para as médias de 50 e 200 pregões.'],
          ['Distância da Média', 'Quanto o preço se afastou da média de 20 pregões.'],
        ]}
        />
      </Passo>

      <Passo titulo="Comportamento">
        <Termos itens={[
          ['Tendência em 20 Pregões', 'Quanto o preço variou e se foi em linha reta ou aos trancos.'],
          ['Histórico do Mês', 'Como a ação se saiu neste mesmo mês nos últimos anos. São poucos casos: é curiosidade.'],
          ['Posição em 52 Semanas', 'Onde o preço está entre o menor e o maior valor de um ano.'],
          ['Preço e Volume', 'Mostra se há mais negócios nos dias de alta ou nos de queda. Alta com pouco volume tem menos gente por trás.'],
          ['Aceleração do Preço', 'Compara a velocidade desta semana com a de um mês atrás.'],
        ]}
        />
      </Passo>

      <Passo titulo="Risco">
        <Termos itens={[
          ['Volatilidade', 'Quanto o preço balança, e se está balançando mais ou menos que no último ano.'],
          ['Nota de Risco', 'De 0 a 100, junta a volatilidade com a maior queda dos últimos 60 pregões. Nota alta pede posição menor, não necessariamente distância.'],
        ]}
        />
      </Passo>

      <Passo titulo="Junte as peças">
        <p>Um cartão sozinho diz pouco. Procure os que concordam entre si e, principalmente, os que discordam: é ali que está a pergunta que vale a pena fazer.</p>
        <Cuidado>Tudo aqui descreve o passado recente. Nenhum cartão prevê o preço, e nenhum deles é recomendação de compra ou venda.</Cuidado>
      </Passo>
    </Guia>
  );
}
