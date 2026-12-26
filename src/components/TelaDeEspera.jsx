import { TrendingUp } from 'lucide-react';
import './TelaDeEspera.css';

/** Tela cheia enquanto a conta ou a próxima página carrega. */
export default function TelaDeEspera({ texto = 'Carregando…' }) {
  return (
    <div className="te-tela" role="status">
      <div className="te-orbita"><TrendingUp size={28} aria-hidden="true" /></div>
      <p>{texto}</p>
    </div>
  );
}
