/** "petr4", "PETR4.SA" e "PETR4F" (fracionário) viram "PETR4". Texto que não é código da B3 vira ''. */
export function codigoDaB3(texto) {
  return /^([A-Z][A-Z0-9]{3}\d{1,2})F?(?:\.SA)?$/.exec(String(texto || '').trim().toUpperCase())?.[1] || '';
}

/** Junta uma compra à posição que já existe, com o preço médio ponderado. */
export function somarCompra(posicao, quantidade, preco) {
  const total = posicao.quantidade + quantidade;
  return {
    ...posicao,
    quantidade: total,
    preco_medio: (posicao.quantidade * posicao.preco_medio + quantidade * preco) / total,
  };
}

/**
 * Um grupamento ou desdobramento muda a quantidade e mantém o total investido. Frações de ação vão a leilão e
 * viram dinheiro na corretora: por isso a quantidade inteira é arredondada para baixo.
 */
export function posicaoAjustada(posicao) {
  const fator = posicao.ajuste?.fator;
  if (!fator) return posicao;
  const nova = posicao.quantidade * fator;
  return {
    ...posicao,
    ajuste: null,
    quantidade: Number.isInteger(posicao.quantidade) ? Math.floor(nova + 1e-6) : nova,
    preco_medio: posicao.preco_medio / fator,
  };
}
