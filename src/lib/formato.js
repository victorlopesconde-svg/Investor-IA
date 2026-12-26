/** Formatação em português do Brasil. Dado ausente vira "—", nunca zero. */

const valido = (v) => typeof v === 'number' && Number.isFinite(v);
const SEM_DADO = '—';

export function numero(v, casas = 2) {
  if (!valido(v)) return SEM_DADO;
  return v.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
}

export function moeda(v, casas = 2) {
  if (!valido(v)) return SEM_DADO;
  return v.toLocaleString('pt-BR', {
    style: 'currency', currency: 'BRL', minimumFractionDigits: casas, maximumFractionDigits: casas,
  });
}

/** Valores grandes em poucos caracteres: R$ 557,5 bi. O espaço é inseparável, para não quebrar a linha. */
export function moedaCurta(v) {
  if (!valido(v)) return SEM_DADO;
  const [divisor, sufixo] = Math.abs(v) >= 1e12 ? [1e12, '\u00a0tri']
    : Math.abs(v) >= 1e9 ? [1e9, '\u00a0bi']
      : Math.abs(v) >= 1e6 ? [1e6, '\u00a0mi']
        : Math.abs(v) >= 1e4 ? [1e3, '\u00a0mil'] : [1, ''];
  return `${moeda(v / divisor, divisor === 1 ? 0 : 1)}${sufixo}`;
}

/** Para os eixos dos gráficos: sem o ",0" que não diz nada (R$ 80 mil, R$ 22,5 mil). */
export const moedaDoEixo = (v) => moedaCurta(v).replace(/,0(?=\u00a0|$)/, '');

/** 12.345 -> "12,35%". Com `sinal`, o ganho leva "+": a cor nunca é a única pista. */
export function pct(v, { casas = 2, sinal = false } = {}) {
  if (!valido(v)) return SEM_DADO;
  return `${sinal && v > 0 ? '+' : ''}${numero(v, casas)}%`;
}

export function comSinal(v, formatar = moeda) {
  return valido(v) && v > 0 ? `+${formatar(v)}` : formatar(v);
}

/** "2026-12-21" -> "21/12/2026", sem mudar de dia por causa do fuso. */
export function data(texto) {
  const partes = /^(\d{4})-(\d{2})-(\d{2})/.exec(texto || '');
  return partes ? `${partes[3]}/${partes[2]}/${partes[1]}` : SEM_DADO;
}

/** Carimbo do servidor ("2026-12-21 18:30:00" em UTC, ou ISO) no horário de quem está lendo. */
export function dataHora(texto) {
  if (!texto) return SEM_DADO;
  const iso = /(Z|[+-]\d{2}:?\d{2})$/.test(texto) ? texto : `${texto.replace(' ', 'T')}Z`;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? SEM_DADO
    : d.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

/** "há 5 min", "há 3 h", "há 2 dias". */
export function haQuanto(texto, agora = Date.now()) {
  if (!texto) return '';
  const iso = /(Z|[+-]\d{2}:?\d{2})$/.test(texto) ? texto : `${texto.replace(' ', 'T')}Z`;
  const minutos = Math.floor((agora - new Date(iso).getTime()) / 60_000);
  if (!Number.isFinite(minutos)) return '';
  if (minutos < 1) return 'agora mesmo';
  if (minutos < 60) return `há ${minutos} min`;
  if (minutos < 48 * 60) return `há ${Math.floor(minutos / 60)} h`;
  return `há ${Math.floor(minutos / 1440)} dias`;
}

/**
 * Lê um número digitado à brasileira ou copiado de planilha: "1.234,56", "1234.56", "R$ 32,50", "10%".
 * "1.000" é mil: no Brasil o ponto separa milhares. Texto inválido vira NaN.
 */
export function lerNumero(texto) {
  if (typeof texto === 'number') return texto;
  let t = String(texto ?? '').replace(/R\$|%|\s/g, '');
  if (!t) return NaN;
  const virgula = t.lastIndexOf(',');
  const ponto = t.lastIndexOf('.');
  if (virgula >= 0 && ponto >= 0) {
    t = virgula > ponto ? t.replace(/\./g, '').replace(',', '.') : t.replace(/,/g, '');
  } else if (virgula >= 0) {
    t = t.replace(',', '.');
  } else if (/^-?\d{1,3}(\.\d{3})+$/.test(t)) {
    t = t.replace(/\./g, '');
  }
  return /^-?\d+(\.\d+)?$|^-?\.\d+$/.test(t) ? Number(t) : NaN;
}

/** Número pronto para preencher um campo de texto: 1234.5 -> "1234,5". */
export function paraCampo(v, casas = 2) {
  return valido(v) ? String(Number(v.toFixed(casas))).replace('.', ',') : '';
}
