import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { trocaPendente } from '../config/planos';
import { clearAuthTokens, logoutRequest, saveAuthTokens, sessaoSalva } from '../hooks/useAuthRefresh';
import { api } from '../lib/api';

const ContaContext = createContext(null);

/**
 * Quem está usando o site e qual é o plano. O plano vem sempre do servidor: nada aqui dá acesso a nada,
 * só decide o que mostrar.
 */
export function ContaProvider({ children }) {
  const [clientId, setClientId] = useState(sessaoSalva);
  const [perfil, setPerfil] = useState(null);
  const [assinatura, setAssinatura] = useState(null);
  const [erro, setErro] = useState(null);
  const [motivoDaSaida, setMotivoDaSaida] = useState(null);
  const pedido = useRef(0);

  const recarregar = useCallback(async () => {
    const id = sessaoSalva();
    if (!id) return null;
    const atual = ++pedido.current;
    try {
      const [novoPerfil, novaAssinatura] = await Promise.all([
        api(`/api/perfil/${encodeURIComponent(id)}`), api('/api/assinatura'),
      ]);
      if (atual !== pedido.current || sessaoSalva() !== id) return null; // saiu ou trocou de conta no meio
      setPerfil(novoPerfil);
      setAssinatura(novaAssinatura);
      setErro(null);
      return novaAssinatura;
    } catch (e) {
      if (atual === pedido.current) setErro(e);
      return null;
    }
  }, []);

  // eslint-disable-next-line react-hooks/set-state-in-effect -- o estado só muda quando a resposta chega
  useEffect(() => { if (clientId) recarregar(); }, [clientId, recarregar]);

  // Quem paga em outra aba e volta para esta vê o plano novo sem recarregar a página.
  useEffect(() => {
    if (!assinatura) return undefined;
    let ultima = Date.now();
    const aoVoltar = () => {
      const esperaPagamento = !assinatura.assinante || trocaPendente(assinatura);
      if (document.visibilityState !== 'visible' || !esperaPagamento || Date.now() - ultima < 15_000) return;
      ultima = Date.now();
      recarregar();
    };
    document.addEventListener('visibilitychange', aoVoltar);
    return () => document.removeEventListener('visibilitychange', aoVoltar);
  }, [assinatura, recarregar]);

  const limpar = useCallback((motivo) => {
    pedido.current += 1;
    clearAuthTokens();
    setPerfil(null);
    setAssinatura(null);
    setErro(null);
    setMotivoDaSaida(motivo);
    setClientId(null);
  }, []);

  const entrar = useCallback((sessao) => {
    const mesmaConta = sessaoSalva() === sessao.client_id;
    saveAuthTokens(sessao);
    setMotivoDaSaida(null);
    if (mesmaConta) { // sessão renovada, como na troca de senha: a tela aberta continua onde está
      recarregar();
      return;
    }
    setPerfil(null);
    setAssinatura(null);
    setClientId(sessao.client_id);
  }, [recarregar]);

  const sair = useCallback(async () => {
    await logoutRequest();
    limpar('saiu');
  }, [limpar]);

  useEffect(() => {
    const aoExpirar = () => limpar('expirou');
    const aoMudar = () => recarregar();
    // Entrar ou sair em outra aba vale para esta também.
    const aoTrocarDeAba = (e) => {
      if (e.key && e.key !== 'investoria_client_id' && e.key !== 'investoria_token') return;
      const id = sessaoSalva();
      setClientId((antes) => {
        if (antes === id) return antes;
        setPerfil(null);
        setAssinatura(null);
        return id;
      });
    };
    window.addEventListener('investoria:logout', aoExpirar);
    window.addEventListener('investoria:conta', aoMudar);
    window.addEventListener('storage', aoTrocarDeAba);
    return () => {
      window.removeEventListener('investoria:logout', aoExpirar);
      window.removeEventListener('investoria:conta', aoMudar);
      window.removeEventListener('storage', aoTrocarDeAba);
    };
  }, [limpar, recarregar]);

  const valor = useMemo(() => ({
    logado: Boolean(clientId),
    clientId,
    perfil,
    assinatura,
    assinante: Boolean(assinatura?.assinante),
    carregando: Boolean(clientId) && !assinatura && !erro,
    erro,
    motivoDaSaida,
    recarregar,
    atualizarPerfil: setPerfil,
    entrar,
    sair,
  }), [clientId, perfil, assinatura, erro, motivoDaSaida, recarregar, entrar, sair]);

  return <ContaContext.Provider value={valor}>{children}</ContaContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export const useConta = () => useContext(ContaContext);
