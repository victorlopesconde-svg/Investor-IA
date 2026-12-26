import { useEffect, useRef } from 'react';
import { useScript } from '../hooks/useScript';

/**
 * Verificação "não sou um robô" (Cloudflare Turnstile). Só aparece se o servidor tiver as chaves.
 * Cada código vale para uma tentativa: mude `tentativa` para pedir outro.
 */
export default function AntiRobo({ siteKey, tentativa, aoMudar }) {
  const caixa = useRef(null);
  const avisar = useRef(aoMudar);
  useEffect(() => { avisar.current = aoMudar; });
  const pronto = useScript(siteKey && 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit');

  useEffect(() => {
    if (!pronto || !window.turnstile || !caixa.current) return undefined;
    avisar.current('');
    const id = window.turnstile.render(caixa.current, {
      sitekey: siteKey,
      language: 'pt-br',
      callback: (codigo) => avisar.current(codigo),
      'expired-callback': () => avisar.current(''),
      'error-callback': () => avisar.current(''),
    });
    return () => window.turnstile.remove(id);
  }, [pronto, siteKey, tentativa]);

  return siteKey ? <div ref={caixa} className="auth-robo" /> : null;
}
