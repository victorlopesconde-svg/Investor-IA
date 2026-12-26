import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Executa uma chamada à API guardando `dados`, `isLoading` e `error`.
 * Se a pessoa pedir outra coisa antes de a primeira resposta chegar, a antiga é cancelada: sem isso,
 * uma resposta atrasada apareceria no lugar da nova.
 *
 * `buscar(sinal, ...args)` deve repassar o `sinal` para `api()`.
 */
export function useBusca(buscar) {
  const [estado, setEstado] = useState({ dados: null, isLoading: false, error: null });
  const controle = useRef(null);
  const funcao = useRef(buscar);
  useEffect(() => { funcao.current = buscar; });
  useEffect(() => () => controle.current?.abort(), []);

  const executar = useCallback(async (...args) => {
    controle.current?.abort();
    const atual = new AbortController();
    controle.current = atual;
    setEstado((e) => ({ ...e, isLoading: true, error: null }));
    try {
      const dados = await funcao.current(atual.signal, ...args);
      if (!atual.signal.aborted) setEstado({ dados, isLoading: false, error: null });
      return dados;
    } catch (error) {
      if (!atual.signal.aborted) setEstado((e) => ({ ...e, isLoading: false, error }));
      return undefined;
    }
  }, []);

  const definir = useCallback((dados) => setEstado({ dados, isLoading: false, error: null }), []);

  return { ...estado, executar, definir };
}
