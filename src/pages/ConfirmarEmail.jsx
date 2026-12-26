import { useEffect, useRef, useState } from 'react';
import MolduraDeConta from '../components/MolduraDeConta';
import { Aviso, Botao, Carregando } from '../components/ui';
import { api, avisarMudancaNaConta } from '../lib/api';

export default function ConfirmarEmail() {
  const [estado, setEstado] = useState({ isLoading: true, error: null });
  const enviado = useRef(false);

  useEffect(() => {
    if (enviado.current) return; // o link só funciona uma vez
    enviado.current = true;
    const token = new URLSearchParams(window.location.hash.slice(1)).get('t') || '';
    window.history.replaceState(window.history.state, '', window.location.pathname);
    api('/api/auth/confirmar-email', { metodo: 'POST', publico: true, corpo: { token } })
      .then(() => { setEstado({ isLoading: false, error: null }); avisarMudancaNaConta(); })
      .catch((e) => setEstado({ isLoading: false, error: e.message }));
  }, []);

  return (
    <MolduraDeConta titulo="Confirmação de e-mail">
      <div className="auth-form">
        {estado.isLoading ? <Carregando texto="Confirmando…" />
          : estado.error ? <Aviso tipo="erro">{estado.error}</Aviso>
            : <Aviso tipo="sucesso">E-mail confirmado. Obrigado!</Aviso>}
        {!estado.isLoading && <Botao para="/">Continuar</Botao>}
      </div>
    </MolduraDeConta>
  );
}
