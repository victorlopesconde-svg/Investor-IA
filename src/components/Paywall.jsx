import { Check, Lock } from 'lucide-react';
import { recursoDaRota } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import { GARANTIA_DIAS, PLANOS } from '../config/planos';
import { moeda } from '../lib/formato';
import ConfirmeSeuEmail from './ConfirmeSeuEmail';
import { Aviso, Botao, Carregando, Falha, Pagina } from './ui';
import './Paywall.css';

/** O que a pessoa sem assinatura vê: o que a ferramenta faz, um exemplo e quanto custa. */
export function Paywall({ recurso }) {
  const { assinatura } = useConta();
  const Icone = recurso.icone;
  const pro = PLANOS[0];

  return (
    <div className="pw-caixa">
      <div className="pw-topo">
        <span className="pw-icone"><Icone size={28} aria-hidden="true" /></span>
        <span className="pw-selo"><Lock size={13} aria-hidden="true" /> Para assinantes</span>
        <h2>{recurso.nome}</h2>
        <p>{recurso.resumo}</p>
      </div>

      <div className="pw-colunas">
        <ul className="pw-beneficios">
          {recurso.beneficios.map((b) => <li key={b}><Check size={17} aria-hidden="true" /> {b}</li>)}
        </ul>
        <div className="pw-exemplo">
          <h3>{recurso.exemplo.titulo}</h3>
          <ul>{recurso.exemplo.itens.map((i) => <li key={i}>{i}</li>)}</ul>
        </div>
      </div>

      {assinatura?.confirmar_email ? <ConfirmeSeuEmail /> : (
        <>
          {assinatura?.status && <Aviso tipo="atencao">Sua assinatura terminou. Suas conversas, análises e documentos continuam guardados.</Aviso>}
          <div className="pw-acao">
            <Botao para="/planos">Ver planos</Botao>
            <span>
              Primeiro mês do {pro.nome} por {moeda(pro.mensal.primeiroMes)}, depois {moeda(pro.mensal.preco)} por mês.
              {' '}Garantia de {GARANTIA_DIAS} dias.
            </span>
          </div>
        </>
      )}
    </div>
  );
}

/**
 * Envolve toda tela com IA. Quem não assina vê a apresentação da ferramenta.
 * Isto é só a vitrine: quem tentar chamar a API direto recebe 402 do servidor.
 */
export function SoAssinante({ rota, children }) {
  const { assinante, carregando, erro, recarregar } = useConta();
  const recurso = recursoDaRota(rota);
  if (assinante) return children;
  return (
    <Pagina icone={recurso.icone} titulo={recurso.nome} largura="estreito">
      {carregando ? <Carregando texto="Conferindo sua assinatura…" />
        : erro ? <Falha erro={erro} repetir={recarregar} />
          : <Paywall recurso={recurso} />}
    </Pagina>
  );
}
