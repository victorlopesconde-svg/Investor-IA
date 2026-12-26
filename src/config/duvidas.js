import { GARANTIA_DIAS } from './planos';

/** Perguntas sobre planos e pagamento: aparecem na página de planos e na página inicial. */
export const DUVIDAS_DE_PLANOS = [
  ['Qual é a diferença entre Pro e Elite?', 'O acesso é o mesmo: todas as análises com IA. O Elite tem o triplo da cota, para quem usa a IA todo dia.'],
  ['O que é a cota de IA?', 'É quanto a IA pode ler e escrever para você em 30 dias, medido em tokens, que são pedaços de palavras: 5 milhões no Pro e 15 milhões no Elite. Isso dá cerca de 500 e 1.500 perguntas. Conversas longas gastam mais, e um conceito simples gasta bem menos. A barra em Configurações mostra quanto você já usou. Se a cota acabar, as ferramentas gratuitas continuam funcionando.'],
  ['Quando o acesso é liberado?', 'Assim que a Kiwify confirma o pagamento. No cartão e no Pix costuma levar segundos; no boleto, até 3 dias úteis.'],
  ['Preciso ter conta antes de pagar?', 'Não. Se você comprar sem conta, enviamos um link para o e-mail da compra e você cria a senha. Se já tem conta, entre antes de assinar: a compra cai direto nela.'],
  ['Posso mudar de plano depois?', 'Sim. Para passar do Pro para o Elite, ou do mensal para o anual, assine o novo na página de planos: ele vale na hora, com a cota cheia. Depois cancele o antigo na Kiwify, porque são duas assinaturas separadas. Para um plano menor, cancele o atual e assine o outro quando o período pago terminar.'],
  ['Como cancelo?', `Pela Kiwify, quando quiser. O acesso continua até o fim do período pago. Nos primeiros ${GARANTIA_DIAS} dias você também pode pedir o dinheiro de volta.`],
];
