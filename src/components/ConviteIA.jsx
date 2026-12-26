import { ArrowRight, Lock } from 'lucide-react';
import { Link } from 'react-router-dom';
import { recursoDaRota } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import './ConviteIA.css';

/** Chamada para uma ferramenta de IA dentro de uma gratuita. `rota` pode levar o ativo: /dois-lados?ativo=PETR4 */
export default function ConviteIA({ rota, titulo, children }) {
  const { assinante } = useConta();
  const recurso = recursoDaRota(rota.split('?')[0]);
  const Icone = recurso.icone;
  return (
    <Link to={rota} className="convite">
      <span className="convite-icone"><Icone size={22} aria-hidden="true" /></span>
      <span className="convite-texto">
        <strong>{titulo}</strong>
        <span>{children}</span>
      </span>
      <span className="convite-acao">
        {!assinante && <Lock size={14} aria-hidden="true" />}
        {assinante ? 'Abrir' : 'Conhecer'} <ArrowRight size={15} aria-hidden="true" />
      </span>
    </Link>
  );
}
