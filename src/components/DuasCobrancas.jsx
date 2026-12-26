import { FREQUENCIAS } from '../config/planos';
import { useConta } from '../context/ContaContext';
import { data } from '../lib/formato';
import { Aviso, Botao } from './ui';

/** Quem muda de plano assina outro e continua pagando o antigo até cancelar. Melhor avisar aqui do que na fatura. */
export default function DuasCobrancas() {
  const { assinatura } = useConta();
  const [outra] = assinatura?.outras_cobrancas || [];
  if (!outra) return null;
  const nome = [outra.nome_plano, FREQUENCIAS[outra.frequencia]].filter(Boolean).join(' ');
  return (
    <Aviso
      tipo="atencao" titulo={`Você também paga o plano ${nome}`}
      acoes={<Botao tipo="secundario" pequeno href={assinatura.link_cancelar} target="_blank" rel="noopener noreferrer">Como cancelar</Botao>}
    >
      São duas assinaturas separadas na Kiwify, e esta renova em {data(outra.renova_em)}. Se não vai mais usá-la, cancele.
    </Aviso>
  );
}
