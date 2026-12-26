import {
  Activity, BookOpen, Calculator, FileText, FlaskConical, LineChart, ListOrdered, MessageSquareText, PiggyBank,
  Scale, ScanSearch, Swords, ArrowUpDown, WalletCards,
} from 'lucide-react';

/**
 * Lista única das ferramentas: menu, página inicial, planos e tela de bloqueio leem daqui.
 *
 * `ia: true` significa "só para assinantes". A trava de verdade está no servidor (exigir_ia, em
 * agent/rbac.py); aqui é só o que a pessoa vê.
 */
export const RECURSOS = [
  {
    rota: '/carteira', nome: 'Minha Carteira', icone: WalletCards,
    resumo: 'Lucro, dividendos e concentração da sua carteira, e onde colocar o próximo aporte.',
  },
  {
    rota: '/preco-justo', nome: 'Preço Justo', icone: Calculator,
    resumo: 'Os preços de Graham e Bazin para qualquer ação, com premissas que você pode mudar.',
  },
  {
    rota: '/mercado', nome: 'Altas e Quedas', icone: ArrowUpDown, publica: true,
    resumo: 'As ações que mais subiram e caíram no último pregão entre as mais negociadas.',
  },
  {
    rota: '/simuladores', nome: 'Simuladores', icone: PiggyBank, publica: true,
    resumo: 'Quanto investir para viver de dividendos e qual renda fixa rende mais depois do imposto.',
  },
  {
    rota: '/comparacao', nome: 'Comparação', icone: Scale,
    resumo: 'Duas empresas lado a lado em 17 indicadores.',
  },
  {
    rota: '/formula-magica', nome: 'Fórmula Mágica', icone: ListOrdered,
    resumo: 'O ranking de Joel Greenblatt: empresas baratas e rentáveis ao mesmo tempo.',
  },
  {
    rota: '/analise-tecnica', nome: 'Análise Técnica', icone: LineChart, aprender: '/aprender/analise-tecnica',
    resumo: 'Candles, médias, RSI, MACD, suportes e resistências.',
  },
  {
    rota: '/backtesting', nome: 'Backtesting', icone: FlaskConical, aprender: '/aprender/backtesting',
    resumo: 'Teste uma estratégia no passado e compare com simplesmente ter comprado e guardado.',
  },
  {
    rota: '/insights', nome: 'Insights', icone: Activity, aprender: '/aprender/insights',
    resumo: 'Dez leituras estatísticas de preço, volume e risco.',
  },
  {
    rota: '/chat', nome: 'Chat com IA', icone: MessageSquareText, ia: true,
    resumo: 'Pergunte em português sobre empresas, indicadores e notícias. A IA busca os números antes de responder.',
    beneficios: [
      'Consulta indicadores, dividendos e notícias antes de responder',
      'Conhece a carteira que você cadastrou, se você perguntar sobre ela',
      'Guarda suas conversas para você continuar depois',
      'Explica cada termo no nível que você pedir',
    ],
    exemplo: {
      titulo: 'Você pode perguntar',
      itens: [
        'Compare a rentabilidade da WEG com a da Petrobras.',
        'Explique o P/L do Banco do Brasil como se eu estivesse começando.',
        'O que as notícias recentes dizem sobre a Vale?',
      ],
    },
  },
  {
    rota: '/raio-x', nome: 'Raio-X da Carteira', icone: ScanSearch, ia: true,
    resumo: 'A IA lê a sua carteira inteira e mostra pontos fortes, riscos escondidos e o que perguntar a si mesmo.',
    beneficios: [
      'Mostra concentração, ativos que andam juntos e o pior momento da carteira em 12 meses',
      'Cada ponto vem com o número que o sustenta',
      'Usa a carteira que você já cadastrou de graça',
    ],
    exemplo: {
      titulo: 'Exemplo de leitura (carteira fictícia)',
      itens: [
        'Três ações somam 68% da carteira: um dia ruim em uma delas pesa no todo.',
        'Dois dos bancos subiram e caíram juntos em 81% dos pregões, então ter os dois diversifica pouco.',
        'Pergunta para você: qual seria o seu plano se o setor de energia caísse 20%?',
      ],
    },
  },
  {
    rota: '/dois-lados', nome: 'Os Dois Lados', icone: Swords, ia: true,
    resumo: 'Escolha uma empresa e veja os melhores argumentos a favor e contra, com os números de cada um.',
    beneficios: [
      'Dois lados com o mesmo peso, para você não ler só o que confirma sua opinião',
      'Números conferidos: frase com número que não está nos dados é descartada',
      'Notícias recentes separadas em positivas, neutras e negativas',
    ],
    exemplo: {
      titulo: 'Exemplo de análise (empresa fictícia)',
      itens: [
        'A favor: a margem líquida de 21% dá folga para atravessar um ano fraco.',
        'Contra: o lucro caiu 12% enquanto a dívida cresceu.',
        'Para acompanhar: o próximo balanço e o custo da dívida.',
      ],
    },
  },
  {
    rota: '/documentos', nome: 'Documentos com IA', icone: FileText, ia: true,
    resumo: 'Envie um balanço, relatório ou planilha e tire dúvidas sobre o que está escrito nele.',
    beneficios: [
      'Aceita PDF, Word, Excel, PowerPoint, CSV e texto, até 15 MB',
      'Responde com base no arquivo e avisa quando a resposta não está nele',
      'Seus arquivos são visíveis só para você e podem ser apagados quando quiser',
    ],
    exemplo: {
      titulo: 'Você pode perguntar',
      itens: [
        'Qual foi o lucro líquido do trimestre e o que o derrubou?',
        'Liste os riscos citados no relatório.',
        'Quanto a empresa pretende investir no ano que vem?',
      ],
    },
  },
];

export const GRATUITOS = RECURSOS.filter((r) => !r.ia);
export const COM_IA = RECURSOS.filter((r) => r.ia);
export const recursoDaRota = (rota) => RECURSOS.find((r) => r.rota === rota);

export const APRENDER = [
  { rota: '/indicadores-basicos', nome: 'Indicadores básicos', icone: BookOpen },
];
