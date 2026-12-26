import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import AntiRobo from '../components/AntiRobo';
import CampoSenha from '../components/CampoSenha';
import MolduraDeConta from '../components/MolduraDeConta';
import { Aviso, Botao, Campo } from '../components/ui';
import { useConta } from '../context/ContaContext';
import { useScript } from '../hooks/useScript';
import { useTheme } from '../context/ThemeContext';
import { api } from '../lib/api';

const TEXTOS = {
  entrar: ['Entrar', 'Que bom ter você de volta.', 'Entrar'],
  criar: ['Criar conta grátis', 'Leva menos de um minuto e não pede cartão.', 'Criar conta'],
  esqueci: ['Esqueci minha senha', 'Informe seu e-mail e enviaremos um link para criar uma senha nova.', 'Enviar link'],
};

const VAZIO = { name: '', email: '', password: '', hp: '', accept_terms: false };

function BotaoDoGoogle({ clientId, criando, aoReceber }) {
  const caixa = useRef(null);
  const receber = useRef(aoReceber);
  useEffect(() => { receber.current = aoReceber; });
  const { theme } = useTheme();
  const pronto = useScript('https://accounts.google.com/gsi/client');

  useEffect(() => {
    const google = window.google?.accounts?.id;
    if (!pronto || !google || !caixa.current) return;
    google.initialize({ client_id: clientId, callback: (r) => receber.current(r.credential) });
    caixa.current.replaceChildren();
    google.renderButton(caixa.current, {
      theme: theme === 'dark' ? 'filled_black' : 'outline', size: 'large', width: 320, locale: 'pt-BR',
      text: criando ? 'signup_with' : 'signin_with',
    });
  }, [pronto, clientId, criando, theme]);

  return <div ref={caixa} className="auth-google" />;
}

export default function Auth() {
  const { entrar, motivoDaSaida } = useConta();
  const [params, setParams] = useSearchParams();
  const modo = params.get('modo') in TEXTOS ? params.get('modo') : 'entrar';
  const [dados, setDados] = useState(VAZIO);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [recado, setRecado] = useState('');
  const [config, setConfig] = useState({});
  const [robo, setRobo] = useState('');
  const [tentativa, setTentativa] = useState(0);
  const [titulo, resumo, acao] = TEXTOS[modo];

  useEffect(() => {
    api('/api/config/publica', { publico: true }).then(setConfig, () => {}); // sem ela, só não há Google nem captcha
  }, []);

  const mudarModo = (novo) => {
    setError(null);
    setRecado('');
    setParams(novo === 'entrar' ? {} : { modo: novo }, { replace: true, state: window.history.state?.usr });
  };

  const mudar = (e) => {
    const { name, type, checked, value } = e.target;
    setDados((d) => ({ ...d, [name]: type === 'checkbox' ? checked : value }));
    setError(null);
  };

  const enviar = async (e) => {
    e.preventDefault();
    if (config.turnstile_site_key && !robo) {
      setError('Aguarde a verificação de segurança terminar.');
      return;
    }
    setIsLoading(true);
    setError(null);
    setRecado('');
    const corpo = { email: dados.email, hp: dados.hp, captcha_token: robo || null };
    const post = (rota, extra) => api(rota, { metodo: 'POST', publico: true, corpo: { ...corpo, ...extra } });
    try {
      if (modo === 'esqueci') {
        const { message } = await post('/api/auth/esqueci-senha');
        setRecado(message);
      } else if (modo === 'criar') {
        await post('/api/auth/register', { name: dados.name, password: dados.password, accept_terms: dados.accept_terms });
        if (config.turnstile_site_key) { // cada verificação vale uma vez: a entrada pede outra
          mudarModo('entrar');
          setRecado('Conta criada. Agora é só entrar.');
        } else {
          entrar(await post('/api/auth/login', { password: dados.password }));
        }
      } else {
        entrar(await post('/api/auth/login', { password: dados.password }));
      }
    } catch (erro) {
      setError(erro.message);
    } finally {
      setIsLoading(false);
      setTentativa((t) => t + 1);
    }
  };

  const entrarComGoogle = async (id_token) => {
    setIsLoading(true);
    setError(null);
    try {
      entrar(await api('/api/auth/google', { metodo: 'POST', publico: true, corpo: { id_token } }));
    } catch (erro) {
      setError(erro.message);
      setIsLoading(false);
    }
  };

  return (
    <MolduraDeConta titulo={titulo} resumo={resumo}>
      <form className="auth-form" onSubmit={enviar}>
        {motivoDaSaida === 'expirou' && !error && !recado && <Aviso tipo="info">Sua sessão expirou. Entre de novo para continuar.</Aviso>}
        {recado && <Aviso tipo="sucesso">{recado}</Aviso>}
        {error && <Aviso tipo="erro">{error}</Aviso>}

        <input className="auth-hp" type="text" name="hp" value={dados.hp} onChange={mudar} tabIndex={-1} autoComplete="off" aria-hidden="true" />
        {modo === 'criar' && (
          <Campo rotulo="Nome" name="name" value={dados.name} onChange={mudar} required minLength={2} maxLength={80} autoComplete="name" />
        )}
        <Campo rotulo="E-mail" type="email" name="email" value={dados.email} onChange={mudar} required maxLength={254} autoComplete="email" inputMode="email" />
        {modo !== 'esqueci' && (
          <CampoSenha
            name="password" value={dados.password} onChange={mudar} required
            autoComplete={modo === 'criar' ? 'new-password' : 'current-password'} minLength={modo === 'criar' ? 8 : undefined}
            dica={modo === 'criar' ? 'Pelo menos 8 caracteres, com letra e número.' : undefined}
          />
        )}
        {modo === 'entrar' && config.email_ativo && (
          <button type="button" className="auth-link auth-esqueci" onClick={() => mudarModo('esqueci')}>Esqueci minha senha</button>
        )}
        {modo === 'criar' && (
          <label className="ui-marcar">
            <input type="checkbox" name="accept_terms" checked={dados.accept_terms} onChange={mudar} required />
            <span>
              Li e aceito os <Link to="/termos" target="_blank">Termos de Uso</Link> e a <Link to="/privacidade" target="_blank">Política de Privacidade</Link>.
            </span>
          </label>
        )}
        <AntiRobo siteKey={config.turnstile_site_key} tentativa={tentativa} aoMudar={setRobo} />
        <Botao type="submit" carregando={isLoading}>{acao}</Botao>
      </form>

      {config.google_client_id && modo !== 'esqueci' && (
        <>
          <div className="auth-ou">ou</div>
          <BotaoDoGoogle clientId={config.google_client_id} criando={modo === 'criar'} aoReceber={entrarComGoogle} />
          <p className="auth-nota">
            Ao continuar com o Google, você aceita os <Link to="/termos" target="_blank">Termos de Uso</Link> e a <Link to="/privacidade" target="_blank">Política de Privacidade</Link>.
          </p>
        </>
      )}

      <p className="auth-troca">
        {modo === 'entrar' ? 'Ainda não tem conta? ' : modo === 'criar' ? 'Já tem conta? ' : 'Lembrou a senha? '}
        <button type="button" className="auth-link" onClick={() => mudarModo(modo === 'entrar' ? 'criar' : 'entrar')}>
          {modo === 'entrar' ? 'Criar conta grátis' : 'Entrar'}
        </button>
      </p>
    </MolduraDeConta>
  );
}
