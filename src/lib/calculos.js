/**
 * calculos.js — as contas das ferramentas gratuitas, sem IA e sem tela.
 * Ficam separadas para serem testadas: `npm test` (tests/calculos.test.js).
 */

// ── PREÇO JUSTO ──────────────────────────────────────────────────────────────

/** Benjamin Graham: √(22,5 × lucro por ação × patrimônio por ação). Só para empresa com lucro. */
export function graham(lucroPorAcao, patrimonioPorAcao) {
  return lucroPorAcao > 0 && patrimonioPorAcao > 0 ? Math.sqrt(22.5 * lucroPorAcao * patrimonioPorAcao) : null;
}

/** Décio Bazin: o maior preço em que o dividendo ainda rende o mínimo desejado (6% na regra original). */
export function bazin(dividendoAnual, retornoMinimoPct = 6) {
  return dividendoAnual > 0 && retornoMinimoPct > 0 ? dividendoAnual / (retornoMinimoPct / 100) : null;
}

/** Quanto o preço está acima (+) ou abaixo (−) da referência, em %. */
export function distancia(preco, referencia) {
  return preco > 0 && referencia > 0 ? (preco / referencia - 1) * 100 : null;
}

// ── BOLA DE NEVE DOS DIVIDENDOS ──────────────────────────────────────────────

const mensal = (taxaAnualPct) => (1 + taxaAnualPct / 100) ** (1 / 12) - 1;

/**
 * Simula mês a mês uma carteira que paga dividendos. Cada aporte entra no fim do mês.
 * Devolve um ponto por ano; os campos `...Real` descontam a inflação (dinheiro de hoje).
 */
export function bolaDeNeve({
  inicial = 0, aporte = 0, dividendoAnual, valorizacaoAnual = 0, inflacao = 0, anos, reinvestir = true,
}) {
  const alta = mensal(valorizacaoAnual);
  const rende = dividendoAnual / 100 / 12;
  const precos = mensal(inflacao);
  let patrimonio = inicial;
  let investido = inicial;
  let investidoReal = inicial;
  let recebidos = 0;

  const ponto = (mes) => {
    const hoje = (1 + precos) ** -mes;
    return {
      ano: mes / 12,
      investido,
      investidoReal,
      patrimonio,
      patrimonioReal: patrimonio * hoje,
      renda: patrimonio * rende,
      rendaReal: patrimonio * rende * hoje,
      recebidos,
    };
  };

  const pontos = [ponto(0)];
  for (let mes = 1; mes <= anos * 12; mes++) {
    patrimonio *= 1 + alta;
    const dividendos = patrimonio * rende;
    recebidos += dividendos;
    patrimonio += (reinvestir ? dividendos : 0) + aporte;
    investido += aporte;
    investidoReal += aporte * (1 + precos) ** -mes;
    if (mes % 12 === 0) pontos.push(ponto(mes));
  }
  return pontos;
}

/** Quantos meses até a renda mensal chegar ao objetivo, em dinheiro de hoje. null = mais de 60 anos. */
export function mesesAteRenda(params, rendaDesejada) {
  const alta = mensal(params.valorizacaoAnual || 0);
  const rende = params.dividendoAnual / 100 / 12;
  const precos = mensal(params.inflacao || 0);
  let patrimonio = params.inicial || 0;
  for (let mes = 0; mes <= 720; mes++) {
    if (patrimonio * rende >= rendaDesejada * (1 + precos) ** mes) return mes;
    patrimonio *= 1 + alta;
    patrimonio += patrimonio * rende + (params.aporte || 0);
  }
  return null;
}

/** Patrimônio que paga `rendaMensal` com aquele dividendo anual. */
export function patrimonioNecessario(rendaMensal, dividendoAnual) {
  return dividendoAnual > 0 ? (rendaMensal * 12) / (dividendoAnual / 100) : null;
}

// ── RENDA FIXA ───────────────────────────────────────────────────────────────

/** Tabela regressiva do imposto de renda (Lei 11.033/2004). */
export function aliquotaRegressiva(dias) {
  if (dias <= 180) return 22.5;
  if (dias <= 360) return 20;
  if (dias <= 720) return 17.5;
  return 15;
}

/** Fator de um mês (21 dias úteis) para um percentual do CDI ou da Selic. */
const fatorDoIndice = (taxaAnual, percentual = 100) =>
  (1 + ((1 + taxaAnual / 100) ** (1 / 252) - 1) * (percentual / 100)) ** 21;

const ISENCAO_CUSTODIA = 10_000; // Tesouro Selic: a B3 cobra 0,20% ao ano só sobre o que passa disto
const CUSTODIA_ANUAL = 0.002;

/** Cada aporte é um lote com prazo e imposto próprios, como faz a corretora. */
function aplicar({ valor, aporte, meses, fator, imposto, custodia = false }) {
  let bruto = 0;
  let ir = 0;
  const lotes = [[valor, meses], ...Array.from({ length: meses }, (_, i) => [aporte, meses - i - 1])];
  for (const [quantia, prazo] of lotes) {
    const final = quantia * fator ** prazo;
    bruto += final;
    ir += (final - quantia) * (imposto(Math.round((prazo * 365) / 12)) / 100);
  }
  let taxas = 0;
  if (custodia) {
    let saldo = valor;
    for (let m = 1; m <= meses; m++) {
      saldo *= fator;
      taxas += Math.max(0, saldo - ISENCAO_CUSTODIA) * (CUSTODIA_ANUAL / 12);
      saldo += aporte;
    }
  }
  return { bruto, ir, taxas, liquido: bruto - ir - taxas };
}

/** Taxa anual que leva os mesmos depósitos ao mesmo valor final (por busca binária). */
function taxaEquivalente({ valor, aporte, meses }, final) {
  let [baixo, alto] = [-0.05, 0.1];
  for (let i = 0; i < 60; i++) {
    const meio = (baixo + alto) / 2;
    const { bruto } = aplicar({ valor, aporte, meses, fator: 1 + meio, imposto: () => 0 });
    if (bruto < final) baixo = meio; else alto = meio;
  }
  return ((1 + baixo) ** 12 - 1) * 100;
}

/**
 * Compara aplicações de renda fixa já descontando impostos e taxas, da que mais rende para a que menos.
 * `prefixado` e `ipcaMais` são opcionais: só entram se a pessoa informar a taxa que o banco ofereceu.
 */
export function compararRendaFixa({
  valor, aporte = 0, meses, cdi, selic, ipca, poupancaMes, cdbPct = 100, lciPct = 90, irLci = 0, prefixado, ipcaMais,
}) {
  const base = { valor, aporte, meses };
  const opcoes = [
    { id: 'cdb', nome: `CDB de ${String(cdbPct).replace('.', ',')}% do CDI`, fator: fatorDoIndice(cdi, cdbPct), imposto: aliquotaRegressiva },
    { id: 'lci', nome: `LCI ou LCA de ${String(lciPct).replace('.', ',')}% do CDI`, fator: fatorDoIndice(cdi, lciPct), imposto: () => irLci },
    { id: 'tesouro', nome: 'Tesouro Selic', fator: fatorDoIndice(selic), imposto: aliquotaRegressiva, custodia: true },
    { id: 'poupanca', nome: 'Poupança', fator: 1 + poupancaMes / 100, imposto: () => 0 },
  ];
  if (prefixado > 0) {
    opcoes.push({ id: 'pre', nome: `Prefixado de ${String(prefixado).replace('.', ',')}% ao ano`, fator: 1 + mensal(prefixado), imposto: aliquotaRegressiva });
  }
  if (ipcaMais > 0) {
    const nominal = ((1 + ipca / 100) * (1 + ipcaMais / 100) - 1) * 100;
    opcoes.push({ id: 'ipca', nome: `IPCA + ${String(ipcaMais).replace('.', ',')}% ao ano`, fator: 1 + mensal(nominal), imposto: aliquotaRegressiva });
  }

  const investido = valor + aporte * meses;
  return opcoes
    .map(({ id, nome, ...opcao }) => {
      const r = aplicar({ ...base, ...opcao });
      return {
        id,
        nome,
        ...r,
        investido,
        ganho: r.liquido - investido,
        taxaAno: taxaEquivalente(base, r.liquido),
        real: r.liquido / (1 + ipca / 100) ** (meses / 12),
      };
    })
    .sort((a, b) => b.liquido - a.liquido);
}

/**
 * Percentual do CDI que um CDB precisa pagar para empatar com a LCI ou LCA, com os mesmos depósitos e prazo
 * (por busca binária). A regra de bolso "LCI ÷ (1 − imposto)" ignora os juros compostos: em 2 anos, ela
 * pede 100,6% do CDI quando 99,4% bastam.
 */
export function cdbEquivalente({ valor, aporte = 0, meses, cdi, lciPct, irLci = 0 }) {
  const render = (pct, imposto) => aplicar({ valor, aporte, meses, fator: fatorDoIndice(cdi, pct), imposto }).liquido;
  const alvo = render(lciPct, () => irLci);
  let [baixo, alto] = [0, lciPct * 2];
  for (let i = 0; i < 50; i++) {
    const meio = (baixo + alto) / 2;
    if (render(meio, aliquotaRegressiva) < alvo) baixo = meio; else alto = meio;
  }
  return baixo;
}
