import { AlertTriangle, Bell, Info, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useConta } from '../context/ContaContext';
import { useNotifications } from '../hooks/useNotifications';
import { api } from '../lib/api';
import { haQuanto } from '../lib/formato';
import './NotificationBell.css';

const GRAVIDADES = { danger: AlertTriangle, warning: AlertTriangle, info: Info };
const gravidade = (aviso) => (aviso.severity in GRAVIDADES ? aviso.severity : 'info');

function Cartao({ aviso, dispensar }) {
  const tipo = gravidade(aviso);
  const Icone = GRAVIDADES[tipo];
  return (
    <li className={`nb-card nb-${tipo}`}>
      <span className="nb-card-icon"><Icone size={16} aria-hidden="true" /></span>
      <div className="nb-card-body">
        <p className="nb-card-title">{aviso.title}</p>
        <p className="nb-card-text">{aviso.body}</p>
        <span className="nb-card-age">{haQuanto(aviso.quando)}</span>
      </div>
      <button type="button" className="nb-card-dismiss" onClick={() => dispensar(aviso.chave)} aria-label="Dispensar aviso">
        <X size={14} />
      </button>
    </li>
  );
}

export default function NotificationBell() {
  const { clientId } = useConta();
  const [avisos, setAvisos] = useState([]);
  const [aberto, setAberto] = useState(false);
  const [destaque, setDestaque] = useState(null);
  const [erroDoTeste, setErroDoTeste] = useState('');
  const sequencia = useRef(0);

  const buscar = useCallback(async (marcarLidas) => {
    try {
      const { notifications } = await api(`/api/notificacoes/historico/${encodeURIComponent(clientId)}?marcar_lidas=${marcarLidas}`);
      setAvisos(notifications.map((n) => ({ ...n, chave: `h${n.id}`, quando: n.sent_at, lido: marcarLidas || Boolean(n.read) })));
    } catch {
      // Sem histórico agora: o canal em tempo real continua funcionando.
    }
  }, [clientId]);

  useEffect(() => {
    if (!clientId) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    buscar(false);
  }, [clientId, buscar]);

  useNotifications(clientId, useCallback((aviso) => {
    const novo = { ...aviso, chave: `t${++sequencia.current}`, quando: aviso.timestamp, lido: false };
    setAvisos((antes) => [novo, ...antes].slice(0, 50));
    setDestaque(novo);
  }, []), useCallback(() => buscar(false), [buscar]));

  useEffect(() => {
    if (!destaque) return undefined;
    const tempo = setTimeout(() => setDestaque(null), 8000);
    return () => clearTimeout(tempo);
  }, [destaque]);

  useEffect(() => {
    if (!aberto) return undefined;
    const aoTeclar = (e) => { if (e.key === 'Escape') setAberto(false); };
    window.addEventListener('keydown', aoTeclar);
    return () => window.removeEventListener('keydown', aoTeclar);
  }, [aberto]);

  const naoLidos = avisos.filter((a) => !a.lido).length;

  const abrir = () => {
    setDestaque(null);
    setAberto(true);
    buscar(true);
  };

  const testar = async () => {
    setErroDoTeste('');
    try {
      await api(`/api/notificacoes/testar/${encodeURIComponent(clientId)}`, { metodo: 'POST' });
    } catch (e) {
      setErroDoTeste(e.message);
    }
  };

  return (
    <div className="nb-wrapper">
      <button
        type="button" className="nb-bell" onClick={() => (aberto ? setAberto(false) : abrir())}
        aria-expanded={aberto} aria-label={naoLidos ? `Notificações, ${naoLidos} não lidas` : 'Notificações'}
      >
        <Bell size={20} aria-hidden="true" />
        {naoLidos > 0 && <span className="nb-badge">{naoLidos > 9 ? '9+' : naoLidos}</span>}
      </button>

      {aberto && (
        <>
          <div className="nb-backdrop" onClick={() => setAberto(false)} />
          <div className="nb-panel" role="dialog" aria-label="Notificações">
            <div className="nb-panel-header">
              <span>Notificações</span>
              <button type="button" className="nb-card-dismiss" onClick={() => setAberto(false)} aria-label="Fechar"><X size={16} /></button>
            </div>
            {avisos.length === 0 ? (
              <div className="nb-empty">
                <Bell size={28} aria-hidden="true" />
                <p>Nenhuma notificação ainda</p>
                <span>
                  Crie alertas de preço, volume e RSI em <Link to="/configuracoes#alertas" onClick={() => setAberto(false)}>Configurações</Link>.
                </span>
              </div>
            ) : (
              <ul className="nb-panel-body">
                {avisos.map((a) => (
                  <Cartao key={a.chave} aviso={a} dispensar={(chave) => setAvisos((antes) => antes.filter((x) => x.chave !== chave))} />
                ))}
              </ul>
            )}
            <div className="nb-panel-footer">
              <button type="button" className="nb-test-btn" onClick={testar}>Enviar notificação de teste</button>
              {erroDoTeste && <span className="nb-erro" role="alert">{erroDoTeste}</span>}
            </div>
          </div>
        </>
      )}

      {destaque && !aberto && (
        <div className={`nb-toast nb-${gravidade(destaque)}`} role="status">
          <button type="button" className="nb-toast-content" onClick={abrir}>
            <strong>{destaque.title}</strong>
            <span>{destaque.body}</span>
          </button>
          <button type="button" className="nb-card-dismiss" onClick={() => setDestaque(null)} aria-label="Fechar aviso"><X size={14} /></button>
        </div>
      )}
    </div>
  );
}
