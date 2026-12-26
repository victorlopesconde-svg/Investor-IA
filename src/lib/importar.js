import { lerNumero } from './formato.js';

const CODIGO = /^([A-Z][A-Z0-9]{3}\d{1,2})F?(?:\.SA)?(?![A-Z0-9])/i;

/**
 * Lê uma carteira colada de planilha ou digitada, uma posição por linha:
 *   PETR4  100  32,50  10      (código, quantidade, preço médio e, se quiser, meta em %)
 * Aceita colunas separadas por tabulação, ponto e vírgula ou espaço. O mesmo código em duas linhas vira
 * uma posição só, com o preço médio ponderado.
 * Devolve { posicoes, recusadas: [{ linha, motivo }] }.
 */
export function lerPosicoes(texto) {
  const juntas = new Map();
  const recusadas = [];

  for (const bruta of String(texto || '').split(/\r?\n/)) {
    const linha = bruta.trim();
    if (!linha || !/\d/.test(linha)) continue; // vazia ou cabeçalho
    const separador = linha.includes('\t') ? '\t' : linha.includes(';') ? ';' : /\s+/;
    const celulas = linha.split(separador).map((c) => c.trim()).filter(Boolean);
    const i = celulas.findIndex((c) => CODIGO.test(c));
    if (i < 0) {
      recusadas.push({ linha, motivo: 'não achamos o código do ativo' });
      continue;
    }
    const ticker = CODIGO.exec(celulas[i])[1].toUpperCase();
    const [quantidade, preco, meta] = celulas.slice(i + 1).map(lerNumero).filter(Number.isFinite);
    if (!(quantidade > 0)) recusadas.push({ linha, motivo: `faltou a quantidade de ${ticker}` });
    else if (!(preco >= 0)) recusadas.push({ linha, motivo: `faltou o preço médio de ${ticker}` });
    else {
      const ja = juntas.get(ticker) || { ticker, quantidade: 0, preco_medio: 0, meta: null };
      const total = ja.quantidade + quantidade;
      juntas.set(ticker, {
        ticker,
        quantidade: total,
        preco_medio: (ja.quantidade * ja.preco_medio + quantidade * preco) / total,
        meta: meta >= 0 && meta <= 100 ? meta : ja.meta,
      });
    }
  }
  return { posicoes: [...juntas.values()], recusadas };
}
