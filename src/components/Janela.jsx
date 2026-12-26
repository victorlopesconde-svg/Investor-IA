import { X } from 'lucide-react';
import { useEffect, useRef } from 'react';
import './Janela.css';

/**
 * Janela por cima da tela. Usa o <dialog> do navegador, que já prende o foco e fecha com Esc.
 * `lateral`: ocupa a altura toda, encostada à direita.
 */
export default function Janela({ titulo, topo, lateral = false, aoFechar, children }) {
  const caixa = useRef(null);
  useEffect(() => {
    const dialogo = caixa.current;
    dialogo.showModal();
    return () => dialogo.close();
  }, []);

  return (
    <dialog
      ref={caixa} className={`jan-caixa ${lateral ? 'jan-lateral' : ''}`} aria-label={titulo}
      onCancel={(e) => { e.preventDefault(); aoFechar(); }}
      onClick={(e) => { if (e.target === caixa.current) aoFechar(); }}
    >
      <div className="jan-dentro">
        <header className="jan-topo">{topo || <h2>{titulo}</h2>}</header>
        <div className="jan-corpo">{children}</div>
        {/* Por último no código para o foco começar no primeiro campo do formulário. */}
        <button type="button" className="jan-fechar" onClick={aoFechar} aria-label="Fechar"><X size={18} /></button>
      </div>
    </dialog>
  );
}
