import { useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';

/** O ativo escolhido fica no endereço (?ativo=PETR4): dá para salvar, voltar e abrir de outra ferramenta. */
export function useAtivoDaUrl() {
  const [params, setParams] = useSearchParams();
  const ativo = (params.get('ativo') || '').trim().toUpperCase().slice(0, 12);
  const abrir = useCallback((novo) => {
    setParams((antes) => {
      const depois = new URLSearchParams(antes);
      depois.set('ativo', novo);
      return depois;
    });
  }, [setParams]);
  return [ativo, abrir];
}
