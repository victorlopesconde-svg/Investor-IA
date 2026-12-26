import { useCallback, useSyncExternalStore } from 'react';

/** true enquanto a tela atender à regra, ex.: useMidia('(max-width: 900px)'). */
export function useMidia(regra) {
  const assinar = useCallback((avisar) => {
    const midia = window.matchMedia(regra);
    midia.addEventListener('change', avisar);
    return () => midia.removeEventListener('change', avisar);
  }, [regra]);
  return useSyncExternalStore(assinar, () => window.matchMedia(regra).matches);
}
