import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import CampoSenha from '../components/CampoSenha';
import MolduraDeConta from '../components/MolduraDeConta';
import { Aviso, Botao, Campo } from '../components/ui';
import { useConta } from '../context/ContaContext';
import { api } from '../lib/api';

/**
 * Chega aqui quem clicou no link do e-mail: para trocar a senha ou, depois de comprar sem ter conta, para
 * criar o acesso (`novo=1`). O código vem depois do #, que o navegador não envia ao servidor nem a outros sites.
 */
function lerLink() {
  const p = new URLSearchParams(window.location.hash.slice(1));
  return { token: p.get('t') || '', novo: p.get('novo') === '1' };
}

export default function DefinirSenha() {
  const { entrar } = useConta();
  const navegar = useNavigate();
  const [{ token, novo }] = useState(lerLink);
  const [nome, setNome] = useState('');
  const [senha, setSenha] = useState('');
  const [aceito, setAceito] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => { // o código some da barra de endereço e do histórico
    if (window.location.hash) window.history.replaceState(window.history.state, '', window.location.pathname);
  }, []);

  const enviar = async (e) => {
    e.preventDefault();
    setIsLoading(true);
    setError(null);
    try {
      const sessao = await api('/api/auth/definir-senha', {
        metodo: 'POST', publico: true, corpo: { token, senha, name: nome, accept_terms: aceito },
      });
      entrar(sessao);
      navegar('/', { replace: true });
    } catch (erro) {
      setError(erro.message);
      setIsLoading(false);
    }
  };

  if (!token) {
    return (
      <MolduraDeConta titulo="Link incompleto">
        <Aviso tipo="atencao">Abra o link direto do e-mail que enviamos. Se ele não funcionar, peça outro.</Aviso>
        <p className="auth-troca"><Link className="auth-link" to="/login?modo=esqueci">Pedir outro link</Link></p>
      </MolduraDeConta>
    );
  }

  return (
    <MolduraDeConta
      titulo={novo ? 'Crie seu acesso' : 'Crie uma senha nova'}
      resumo={novo ? 'Sua compra foi confirmada. Falta só escolher uma senha.' : 'As outras sessões abertas serão encerradas.'}
    >
      <form className="auth-form" onSubmit={enviar}>
        {error && <Aviso tipo="erro">{error}</Aviso>}
        {novo && <Campo rotulo="Nome" value={nome} onChange={(e) => setNome(e.target.value)} required minLength={2} maxLength={80} autoComplete="name" />}
        <CampoSenha
          rotulo="Nova senha" value={senha} onChange={(e) => { setSenha(e.target.value); setError(null); }}
          required minLength={8} autoComplete="new-password" dica="Pelo menos 8 caracteres, com letra e número."
        />
        {novo && (
          <label className="ui-marcar">
            <input type="checkbox" checked={aceito} onChange={(e) => setAceito(e.target.checked)} required />
            <span>
              Li e aceito os <Link to="/termos" target="_blank">Termos de Uso</Link> e a <Link to="/privacidade" target="_blank">Política de Privacidade</Link>.
            </span>
          </label>
        )}
        <Botao type="submit" carregando={isLoading}>{novo ? 'Criar acesso' : 'Salvar senha'}</Botao>
      </form>
    </MolduraDeConta>
  );
}
