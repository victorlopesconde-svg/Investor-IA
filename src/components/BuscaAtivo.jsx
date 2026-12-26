import { Search } from 'lucide-react';
import { useState } from 'react';
import { codigoDaB3 } from '../lib/ativo';
import { Botao, Campo } from './ui';
import './BuscaAtivo.css';

const EXEMPLOS = ['PETR4', 'VALE3', 'ITUB4', 'WEGE3', 'HGLG11'];

/** Campo de código do ativo usado nas ferramentas. `children`: outros campos do mesmo formulário. */
export default function BuscaAtivo({ inicial = '', aoBuscar, isLoading, acao = 'Analisar', exemplos = EXEMPLOS, children }) {
  const [texto, setTexto] = useState(inicial);
  const [erro, setErro] = useState('');

  const enviar = (valor) => {
    const codigo = codigoDaB3(valor);
    if (!codigo) {
      setErro('Use o código da B3, como PETR4 ou HGLG11.');
      return;
    }
    setErro('');
    setTexto(codigo);
    aoBuscar(codigo);
  };

  return (
    <form className="busca" onSubmit={(e) => { e.preventDefault(); enviar(texto); }}>
      <div className="busca-linha">
        <Campo
          rotulo="Código do ativo" erro={erro} value={texto} placeholder="PETR4" maxLength={10} className="busca-codigo"
          autoCapitalize="characters" autoComplete="off" spellCheck={false}
          onChange={(e) => { setTexto(e.target.value.toUpperCase()); setErro(''); }}
        />
        {children}
        <Botao type="submit" icone={Search} carregando={isLoading}>{acao}</Botao>
      </div>
      {!inicial && exemplos.length > 0 && (
        <div className="ui-exemplos">
          Experimente:
          {exemplos.map((e) => <button key={e} type="button" onClick={() => enviar(e)}>{e}</button>)}
        </div>
      )}
    </form>
  );
}
