/**
 * Planos, preços e links de pagamento.
 *
 * Os códigos são os dos links da Kiwify (pay.kiwify.com.br/<codigo>). Se criar ou trocar um link,
 * atualize também `_PLANO_POR_CHECKOUT` em agent/billing.py: é por ali que o servidor sabe qual plano
 * a pessoa comprou.
 */
const CHECKOUT = 'https://pay.kiwify.com.br/';

export const GARANTIA_DIAS = 7;

// As cotas de verdade estão em agent/token_manager.py: 5 milhões (Pro) e 15 milhões (Elite) de tokens a cada 30 dias.
// Uma pergunta gasta de 2 a 15 mil tokens; os textos abaixo contam 10 mil por pergunta.
export const PLANOS = [
  {
    id: 'pro',
    nome: 'Pro',
    resumo: 'Todas as análises com IA, para quem acompanha a carteira toda semana.',
    mensal: { preco: 49.9, primeiroMes: 9.9, codigo: 'RfgfSyr' },
    anual: { preco: 419.9, codigo: 'ItjexKi' },
    itens: ['Todas as ferramentas gratuitas', 'Todas as análises com IA', 'Cerca de 500 perguntas à IA por mês'],
  },
  {
    id: 'elite',
    nome: 'Elite',
    resumo: 'O mesmo acesso, com o triplo da cota, para quem usa a IA todo dia.',
    mensal: { preco: 59.9, primeiroMes: 19.9, codigo: 'vkimdyz' },
    anual: { preco: 499.9, codigo: 'krX1FV3' },
    itens: ['Todas as ferramentas gratuitas', 'Todas as análises com IA', 'Cerca de 1.500 perguntas à IA por mês', 'Atendimento prioritário'],
  },
];

/**
 * Link de pagamento. `s1` leva o código da conta, e não dados pessoais: assim a assinatura cai na conta
 * certa mesmo que a pessoa pague com outro e-mail.
 */
export function linkDePagamento(plano, periodo, clientId) {
  const url = CHECKOUT + plano[periodo].codigo;
  return clientId ? `${url}?s1=${encodeURIComponent(clientId)}` : url;
}

const NIVEL = { pro: 1, elite: 2 };
export const FREQUENCIAS = { weekly: 'semanal', monthly: 'mensal', bimonthly: 'bimestral', quarterly: 'trimestral', semiannually: 'semestral', annually: 'anual' };

/**
 * O que o botão de um cartão faz para esta pessoa:
 * - 'assinar': link de pagamento, para quem não tem um plano renovando. Vale para quem cancelou e quer voltar;
 * - 'mudar': link de pagamento, para quem já assina e quer mais cota ou o plano anual;
 * - 'atual': é o plano em uso;
 * - 'ver': leva à assinatura. Já pagou e falta confirmar o e-mail, está em atraso ou o plano é menor.
 */
export function acaoDoPlano(plano, periodo, assinatura) {
  if (!assinatura?.assinante) return assinatura?.confirmar_email ? 'ver' : 'assinar';
  const mesmoPlano = assinatura.plano === plano.id;
  if (assinatura.renova) {
    const sobe = NIVEL[plano.id] > NIVEL[assinatura.plano];
    const viraAnual = mesmoPlano && periodo === 'anual' && assinatura.frequencia !== 'annually';
    if (sobe || viraAnual) return 'mudar';
  } else if (assinatura.acesso_ate && assinatura.status !== 'atrasada') {
    return 'assinar'; // cancelou, ou tem uma cortesia com prazo
  }
  return mesmoPlano ? 'atual' : 'ver';
}

const TROCA = 'investoria_troca';

/** Guarda para onde a pessoa está mudando, para a página de obrigado esperar pelo plano novo, e não mostrar o antigo. */
export function lembrarTroca(plano, periodo) {
  localStorage.setItem(TROCA, JSON.stringify({ plano: plano.id, anual: periodo === 'anual', quando: Date.now() }));
}

/** Falta chegar a confirmação da troca feita há menos de uma hora? */
export function trocaPendente(assinatura) {
  try {
    const t = JSON.parse(localStorage.getItem(TROCA));
    if (!t || Date.now() - t.quando > 3_600_000) return false;
    return assinatura?.plano !== t.plano || (t.anual && assinatura.frequencia !== 'annually');
  } catch {
    return false;
  }
}

export const esquecerTroca = () => localStorage.removeItem(TROCA);

/** Economia do plano anual em relação a 12 mensalidades, em %. */
export function descontoAnual(plano) {
  return Math.floor((1 - plano.anual.preco / (plano.mensal.preco * 12)) * 100);
}
