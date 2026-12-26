import { Crown, Lock, Check } from 'lucide-react';
import CartoesDePlano from '../components/CartoesDePlano';
import ConfirmeSeuEmail from '../components/ConfirmeSeuEmail';
import DuasCobrancas from '../components/DuasCobrancas';
import { Cartao, Pagina } from '../components/ui';
import { DUVIDAS_DE_PLANOS } from '../config/duvidas';
import { COM_IA, GRATUITOS } from '../config/recursos';

export default function Planos() {
  return (
    <Pagina icone={Crown} titulo="Planos" resumo="As ferramentas sem IA são gratuitas. As análises com inteligência artificial são dos assinantes.">
      <ConfirmeSeuEmail />
      <DuasCobrancas />
      <CartoesDePlano />

      <Cartao titulo="O que cada um inclui">
        <div className="ui-tabela-caixa">
          <table className="ui-tabela planos-tabela">
            <thead><tr><th>Ferramenta</th><th>Gratuito</th><th>Pro e Elite</th></tr></thead>
            <tbody>
              {[...COM_IA, ...GRATUITOS].map((r) => (
                <tr key={r.rota}>
                  <td><strong>{r.nome}</strong><span className="ui-sub planos-quebra">{r.resumo}</span></td>
                  <td>{r.ia
                    ? <><Lock size={16} aria-hidden="true" /><span className="somente-leitor">Não incluído</span></>
                    : <><Check size={18} className="ui-lucro" aria-hidden="true" /><span className="somente-leitor">Incluído</span></>}
                  </td>
                  <td><Check size={18} className="ui-lucro" aria-hidden="true" /><span className="somente-leitor">Incluído</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Cartao>

      <Cartao titulo="Dúvidas comuns">
        <div className="planos-duvidas">
          {DUVIDAS_DE_PLANOS.map(([p, r]) => <details key={p}><summary>{p}</summary><p>{r}</p></details>)}
        </div>
      </Cartao>
    </Pagina>
  );
}
