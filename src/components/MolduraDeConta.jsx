import { Calculator, PiggyBank, WalletCards } from 'lucide-react';
import { useEffect } from 'react';
import { AVISO_LEGAL } from '../config/site';
import Logo from './Logo';
import '../pages/Auth.css';

const DE_GRACA = [
  [WalletCards, 'Minha Carteira', 'Lucro, dividendos e concentração num só lugar.'],
  [Calculator, 'Preço Justo', 'Graham e Bazin com premissas que você controla.'],
  [PiggyBank, 'Simuladores', 'Dividendos e renda fixa já descontando imposto.'],
];

/** Duas colunas das telas de entrar, criar conta e definir senha. */
export default function MolduraDeConta({ titulo, resumo, children }) {
  useEffect(() => { document.title = `${titulo} · InvestorIA`; }, [titulo]);
  return (
    <div className="auth-tela">
      <aside className="auth-marca">
        <Logo para="/landing" />
        <div>
          <p className="auth-lema">Invista entendendo o que está fazendo.</p>
          <p>Uma conta gratuita já libera as ferramentas abaixo. As análises com inteligência artificial são dos assinantes.</p>
          <ul>
            {DE_GRACA.map(([Icone, nome, texto]) => (
              <li key={nome}>
                <span><Icone size={19} aria-hidden="true" /></span>
                <div><strong>{nome}</strong>{texto}</div>
              </li>
            ))}
          </ul>
        </div>
        <small>{AVISO_LEGAL}</small>
      </aside>
      <main className="auth-lado">
        <div className="auth-caixa">
          <h1>{titulo}</h1>
          {resumo && <p className="auth-resumo">{resumo}</p>}
          {children}
        </div>
      </main>
    </div>
  );
}
