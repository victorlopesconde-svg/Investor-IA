import { useState } from 'react';
import { lerNumero, numero, paraCampo } from '../lib/formato';

/**
 * Campos numéricos digitados à brasileira: guarda o texto e entrega o número já conferido.
 * `definicao`: { nome: { valor, min, max, casas?, opcional? } }
 * Devolve `campos.nome` (propriedades para <Campo>), `valores.nome`, `validos` e `preencher({ nome: número })`.
 */
export function useCampos(definicao) {
  const nomes = Object.keys(definicao);
  const textoDe = (nome, v) => (typeof v === 'number' ? paraCampo(v, definicao[nome].casas ?? 2) : v ?? '');
  const [textos, setTextos] = useState(() => Object.fromEntries(nomes.map((n) => [n, textoDe(n, definicao[n].valor)])));
  const campos = {};
  const valores = {};
  let validos = true;

  for (const nome of nomes) {
    const { min = 0, max = 1e9, opcional = false } = definicao[nome];
    const vazio = !textos[nome].trim();
    const lido = lerNumero(textos[nome]);
    const certo = vazio ? opcional : lido >= min && lido <= max;
    validos &&= certo;
    valores[nome] = vazio ? null : lido;
    campos[nome] = {
      value: textos[nome],
      onChange: (e) => setTextos((t) => ({ ...t, [nome]: e.target.value })),
      inputMode: 'decimal',
      autoComplete: 'off',
      maxLength: 18,
      erro: certo || vazio ? undefined : `Use um valor entre ${numero(min, min % 1 ? 1 : 0)} e ${numero(max, 0)}.`,
    };
  }

  const preencher = (novos) => setTextos((t) => ({
    ...t, ...Object.fromEntries(Object.entries(novos).map(([n, v]) => [n, textoDe(n, v)])),
  }));
  return { campos, valores, validos, preencher };
}
