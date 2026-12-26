import { useConta } from '../context/ContaContext';
import { Aviso, Botao } from './ui';

/** Erro de uma ferramenta de IA. Se a cota acabou, repetir não adianta: mostra o caminho certo. */
export default function FalhaDaIA({ erro, repetir }) {
  const { assinatura } = useConta();
  if (!erro) return null;
  if (erro.codigo === 'cota_esgotada') {
    return (
      <Aviso
        tipo="atencao" titulo="Sua cota de IA deste ciclo acabou"
        acoes={assinatura?.plano === 'pro'
          ? <Botao pequeno para="/planos">Mudar para o Elite</Botao>
          : <Botao tipo="secundario" pequeno para="/configuracoes#assinatura">Ver minha cota</Botao>}
      >
        {erro.message}
      </Aviso>
    );
  }
  return (
    <Aviso tipo="erro" acoes={repetir && <Botao tipo="secundario" pequeno onClick={repetir}>Tentar de novo</Botao>}>
      {erro.message}
    </Aviso>
  );
}
