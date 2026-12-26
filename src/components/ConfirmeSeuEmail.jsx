import { useState } from 'react';
import { useConta } from '../context/ContaContext';
import { api } from '../lib/api';
import { Aviso, Botao } from './ui';

/**
 * Pagou, mas ainda não provou que o e-mail da conta é dela. Aparece no lugar das ofertas: quem já pagou
 * não pode ser convidado a pagar de novo.
 */
export default function ConfirmeSeuEmail() {
  const { assinatura } = useConta();
  const [estado, setEstado] = useState({ isLoading: false, error: '', enviado: '' });
  if (!assinatura?.confirmar_email) return null;

  const enviar = async () => {
    setEstado({ isLoading: true, error: '', enviado: '' });
    try {
      const { message } = await api('/api/auth/reenviar-confirmacao', { metodo: 'POST' });
      setEstado({ isLoading: false, error: '', enviado: message });
    } catch (e) {
      setEstado({ isLoading: false, error: e.message, enviado: '' });
    }
  };

  return (
    <>
      <Aviso
        tipo="atencao" titulo="Encontramos uma assinatura paga com o seu e-mail"
        acoes={!estado.enviado && <Botao pequeno carregando={estado.isLoading} onClick={enviar}>Enviar link</Botao>}
      >
        Não pague de novo: falta só confirmar que {assinatura.email} é seu. Clique no link que enviaremos e o acesso é liberado na hora.
      </Aviso>
      {estado.enviado && <Aviso tipo="sucesso">{estado.enviado}</Aviso>}
      {estado.error && <Aviso tipo="erro">{estado.error}</Aviso>}
    </>
  );
}
