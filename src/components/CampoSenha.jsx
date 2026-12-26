import { Eye, EyeOff } from 'lucide-react';
import { useState } from 'react';
import { Campo } from './ui';

export default function CampoSenha({ rotulo = 'Senha', dica, erro, ...props }) {
  const [visivel, setVisivel] = useState(false);
  return (
    <Campo rotulo={rotulo} dica={dica} erro={erro}>
      {(atributos) => (
        <>
          <input {...atributos} type={visivel ? 'text' : 'password'} maxLength={72} {...props} />
          <button type="button" className="ui-olho" onClick={() => setVisivel((v) => !v)} aria-label={visivel ? 'Esconder senha' : 'Mostrar senha'}>
            {visivel ? <EyeOff size={17} /> : <Eye size={17} />}
          </button>
        </>
      )}
    </Campo>
  );
}
