import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  aliquotaRegressiva, bazin, bolaDeNeve, cdbEquivalente, compararRendaFixa, distancia, graham, mesesAteRenda,
  patrimonioNecessario,
} from '../src/lib/calculos.js';
import { data, haQuanto, lerNumero, moeda, moedaCurta, moedaDoEixo, pct } from '../src/lib/formato.js';
import { posicaoAjustada, somarCompra } from '../src/lib/ativo.js';
import { lerPosicoes } from '../src/lib/importar.js';

const perto = (a, b, folga = 0.01) => assert.ok(Math.abs(a - b) <= folga, `${a} deveria ser perto de ${b}`);

test('Graham e Bazin batem com a conta feita à mão', () => {
  perto(graham(4, 25), 47.43); // √(22,5 × 4 × 25) = √2250
  perto(bazin(3), 50); // 3 / 6%
  perto(bazin(3, 10), 30);
  assert.equal(graham(-1, 25), null); // prejuízo não tem preço de Graham
  assert.equal(bazin(0), null);
  perto(distancia(40, 50), -20);
  assert.equal(distancia(40, null), null);
});

test('grupamento e desdobramento mudam a quantidade e mantêm o total investido', () => {
  const grupada = posicaoAjustada({ ticker: 'MGLU3', quantidade: 1005, preco_medio: 2, ajuste: { data: '2027-03-05', fator: 0.1 } });
  assert.deepEqual([grupada.quantidade, grupada.ajuste], [100, null]); // a meia ação que sobra vai a leilão
  perto(grupada.preco_medio, 20);
  const bonificada = posicaoAjustada({ ticker: 'ITSA4', quantidade: 100, preco_medio: 10.5, ajuste: { fator: 1.05 } });
  assert.equal(bonificada.quantidade, 105);
  perto(bonificada.preco_medio, 10);
  const igual = { ticker: 'PETR4', quantidade: 10, preco_medio: 30, ajuste: null };
  assert.equal(posicaoAjustada(igual), igual);
  perto(somarCompra(grupada, 100, 30).preco_medio, 25);
});

test('bola de neve sem rendimento é só a soma dos aportes', () => {
  const fim = bolaDeNeve({ inicial: 1000, aporte: 100, dividendoAnual: 0, anos: 2 }).at(-1);
  perto(fim.patrimonio, 3400);
  perto(fim.investido, 3400);
});

test('bola de neve reinvestindo segue os juros compostos', () => {
  const fim = bolaDeNeve({ inicial: 10000, dividendoAnual: 12, anos: 1 }).at(-1);
  perto(fim.patrimonio, 10000 * 1.01 ** 12);
  const gasta = bolaDeNeve({ inicial: 10000, dividendoAnual: 12, anos: 1, reinvestir: false }).at(-1);
  perto(gasta.patrimonio, 10000);
  perto(gasta.recebidos, 1200);
  perto(fim.renda, fim.patrimonio * 0.01);
});

test('descontar a inflação devolve dinheiro de hoje', () => {
  const fim = bolaDeNeve({ inicial: 1000, dividendoAnual: 0, valorizacaoAnual: 5, inflacao: 5, anos: 10 }).at(-1);
  perto(fim.patrimonioReal, 1000);
});

test('prazo até a renda desejada', () => {
  assert.equal(mesesAteRenda({ inicial: 120000, dividendoAnual: 10 }, 1000), 0);
  assert.equal(mesesAteRenda({ inicial: 0, aporte: 0, dividendoAnual: 10 }, 1000), null);
  const meses = mesesAteRenda({ inicial: 0, aporte: 1000, dividendoAnual: 12 }, 1000);
  assert.equal(meses, 70); // 1000 × (1,01^n − 1)/0,01 ≥ 100.000 → n = 69,66
  perto(patrimonioNecessario(1000, 12), 100000);
});

test('imposto regressivo muda exatamente nos limites da lei', () => {
  assert.deepEqual([180, 181, 360, 361, 720, 721].map(aliquotaRegressiva), [22.5, 20, 20, 17.5, 17.5, 15]);
});

test('renda fixa: CDB de 100% do CDI em 12 meses', () => {
  const taxas = { cdi: 13.65, selic: 13.75, ipca: 4.82, poupancaMes: 0.67 };
  const r = Object.fromEntries(compararRendaFixa({ valor: 10000, meses: 12, ...taxas }).map((o) => [o.id, o]));
  perto(r.cdb.bruto, 11365, 0.5); // 252 dias úteis = a própria taxa anual
  perto(r.cdb.ir, 1365 * 0.175, 0.5);
  perto(r.cdb.taxaAno, 13.65 * 0.825, 0.05);
  assert.equal(r.lci.ir, 0);
  assert.equal(r.poupanca.ir, 0);
  perto(r.poupanca.bruto, 10000 * 1.0067 ** 12, 0.5);
  assert.ok(r.tesouro.taxas > 0 && r.tesouro.taxas < 3); // custódia só sobre o que passa de R$ 10 mil
});

test('renda fixa: cada aporte paga imposto pelo próprio prazo', () => {
  const taxas = { cdi: 13.65, selic: 13.75, ipca: 4.82, poupancaMes: 0.67 };
  const [r] = compararRendaFixa({ valor: 0, aporte: 1000, meses: 24, ...taxas }).filter((o) => o.id === 'cdb');
  assert.equal(r.investido, 24000);
  const media = (r.ir / (r.bruto - r.investido)) * 100;
  assert.ok(media > 15 && media < 22.5, `alíquota média ${media}`);
});

test('renda fixa: LCI de 2027 com 5% de imposto e a equivalência com CDB', () => {
  const taxas = { cdi: 13.65, selic: 13.75, ipca: 4.82, poupancaMes: 0.67 };
  const [isenta] = compararRendaFixa({ valor: 10000, meses: 12, irLci: 0, ...taxas }).filter((o) => o.id === 'lci');
  const [nova] = compararRendaFixa({ valor: 10000, meses: 12, irLci: 5, ...taxas }).filter((o) => o.id === 'lci');
  perto(nova.ir, (isenta.bruto - 10000) * 0.05);
});

test('renda fixa: o CDB equivalente empata de verdade com a LCI', () => {
  const taxas = { cdi: 13.65, selic: 13.75, ipca: 4.82, poupancaMes: 0.67 };
  for (const caso of [{ valor: 10000, meses: 12 }, { valor: 10000, meses: 24, irLci: 5 }, { valor: 0, aporte: 500, meses: 60 }, { valor: 3000, aporte: 200, meses: 5, irLci: 5 }]) {
    const cdbPct = cdbEquivalente({ ...caso, cdi: 13.65, lciPct: 90 });
    const r = Object.fromEntries(compararRendaFixa({ ...caso, ...taxas, cdbPct }).map((o) => [o.id, o.liquido]));
    perto(r.cdb, r.lci, 0.01);
  }
  perto(cdbEquivalente({ valor: 10000, meses: 24, cdi: 13.65, lciPct: 90, irLci: 5 }), 99.35, 0.01);
});

test('renda fixa: os mesmos números que o chat dá (tests/test_calculos.py)', () => {
  const lista = compararRendaFixa({ valor: 10000, meses: 24, cdi: 13.65, selic: 13.75, ipca: 4.82, poupancaMes: 0.6696, irLci: 5 });
  assert.deepEqual(lista.map((o) => [o.id, Math.round(o.ganho * 100) / 100]), [['tesouro', 2492.33], ['cdb', 2478.87], ['lci', 2460.55], ['poupanca', 1737.08]]);
});

test('renda fixa: ordena da que mais rende para a que menos rende', () => {
  const lista = compararRendaFixa({ valor: 5000, meses: 36, cdi: 13.65, selic: 13.75, ipca: 4.82, poupancaMes: 0.67, prefixado: 13, ipcaMais: 7 });
  assert.equal(lista.length, 6);
  for (let i = 1; i < lista.length; i++) assert.ok(lista[i - 1].liquido >= lista[i].liquido);
});

test('números digitados à brasileira', () => {
  const casos = {
    '1.234,56': 1234.56, '1234.56': 1234.56, '1,234.56': 1234.56, '32,5': 32.5, '1.000': 1000, '10.000.000': 1e7,
    'R$ 1.500,00': 1500, '10%': 10, '0,5': 0.5, '-3,2': -3.2, 7: 7,
  };
  for (const [texto, esperado] of Object.entries(casos)) assert.equal(lerNumero(texto), esperado, texto);
  for (const ruim of ['', 'abc', '1,2,3', '--5', null, undefined]) assert.ok(Number.isNaN(lerNumero(ruim)), String(ruim));
});

test('formatação: dado ausente nunca vira zero', () => {
  for (const f of [moeda, moedaCurta, pct]) for (const v of [null, undefined, NaN, Infinity]) assert.equal(f(v), '—');
  assert.equal(data('2026-12-21'), '21/12/2026');
  assert.equal(pct(1.5, { sinal: true }), '+1,50%');
  assert.match(moedaCurta(557_470_000_000), /557,5\sbi$/);
  assert.match(moedaDoEixo(80_000), /^R\$\s80\smil$/);
  assert.match(moedaDoEixo(22_500), /22,5\smil$/);
  assert.equal(haQuanto('2026-12-21 10:00:00', Date.parse('2026-12-21T10:05:00Z')), 'há 5 min');
});

test('importar carteira colada de planilha, digitada e com o mesmo ativo em duas corretoras', () => {
  const { posicoes, recusadas } = lerPosicoes(
    'Ativo\tQtd\tPreço\nPETR4\t100\tR$ 32,50\t10\nvale3; 50; 61,20\nPETR4F 100 42,50\nHGLG11 10 160\nTesouro Selic 2029 1 15.000\nITUB4 200',
  );
  assert.deepEqual(posicoes, [
    { ticker: 'PETR4', quantidade: 200, preco_medio: 37.5, meta: 10 },
    { ticker: 'VALE3', quantidade: 50, preco_medio: 61.2, meta: null },
    { ticker: 'HGLG11', quantidade: 10, preco_medio: 160, meta: null },
  ]);
  assert.equal(recusadas.length, 2);
  assert.match(recusadas[1].motivo, /preço médio de ITUB4/);
});
