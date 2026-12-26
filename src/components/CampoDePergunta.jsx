import { Loader2, SendHorizontal } from 'lucide-react';
import { useLayoutEffect, useRef, useState } from 'react';
import './CampoDePergunta.css';

/** Caixa de mensagem do chat e dos documentos. Enter envia; Shift + Enter quebra a linha. */
export default function CampoDePergunta({ rotulo, placeholder, limite, ocupado, aoEnviar, inicial = '' }) {
  const [texto, setTexto] = useState(inicial);
  const caixa = useRef(null);
  const falta = limite - texto.length;

  useLayoutEffect(() => { // a caixa cresce com o texto
    caixa.current.style.height = 'auto';
    caixa.current.style.height = `${Math.min(caixa.current.scrollHeight, 180)}px`;
  }, [texto]);

  const enviar = (e) => {
    e?.preventDefault();
    const pergunta = texto.trim();
    if (!pergunta || ocupado) return;
    setTexto('');
    aoEnviar(pergunta);
  };

  const aoTeclar = (e) => {
    // `isComposing`: não envia enquanto um acento ou ideograma está sendo montado.
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) enviar(e);
  };

  return (
    <form className="pergunta" onSubmit={enviar}>
      <textarea
        ref={caixa} rows={1} aria-label={rotulo} placeholder={placeholder} maxLength={limite} value={texto}
        onChange={(e) => setTexto(e.target.value)} onKeyDown={aoTeclar}
      />
      {falta < 200 && <span className="pergunta-falta">{falta}</span>}
      <button type="submit" disabled={ocupado || !texto.trim()} aria-label="Enviar">
        {ocupado ? <Loader2 size={19} className="ui-girando" /> : <SendHorizontal size={19} />}
      </button>
    </form>
  );
}
