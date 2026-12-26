import { BookOpen, Crown, Lock, LogOut, Menu, Settings, X } from 'lucide-react';
import { Fragment, useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import Logo from '../components/Logo';
import NotificationBell from '../components/NotificationBell';
import { COM_IA, GRATUITOS } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import { useMidia } from '../hooks/useMidia';
import './MainLayout.css';

function Item({ rota, nome, icone: Icone, bloqueado, aoClicar }) {
  return (
    <NavLink to={rota} className="nav-item" onClick={aoClicar}>
      <Icone size={19} aria-hidden="true" />
      <span>{nome}</span>
      {bloqueado && <Lock size={14} className="nav-cadeado" aria-label="só para assinantes" />}
    </NavLink>
  );
}

export default function MainLayout() {
  const { perfil, assinatura, assinante, carregando, sair } = useConta();
  const celular = useMidia('(max-width: 900px)');
  const [menuAberto, setMenuAberto] = useState(false);
  const fechar = () => setMenuAberto(false);

  useEffect(() => {
    if (!menuAberto) return undefined;
    const aoTeclar = (e) => { if (e.key === 'Escape') setMenuAberto(false); };
    window.addEventListener('keydown', aoTeclar);
    return () => window.removeEventListener('keydown', aoTeclar);
  }, [menuAberto]);

  const nome = perfil?.name || 'Minha conta';
  // Cada um vê primeiro o que pode usar.
  const grupos = assinante
    ? [['Com IA', COM_IA], ['Ferramentas', GRATUITOS]]
    : [['Grátis', GRATUITOS], ['Com IA, para assinantes', COM_IA]];

  return (
    <div className="layout-container">
      {celular && (
        <header className="topo-celular">
          <button type="button" className="botao-menu" onClick={() => setMenuAberto(true)} aria-label="Abrir menu" aria-expanded={menuAberto}>
            <Menu size={22} />
          </button>
          <Logo />
          <NotificationBell />
        </header>
      )}
      {celular && menuAberto && <div className="menu-fundo" onClick={fechar} />}

      <aside className={`sidebar ${menuAberto ? 'aberta' : ''}`}>
        <div className="sidebar-header">
          <Logo />
          {celular
            ? <button type="button" className="botao-menu" onClick={fechar} aria-label="Fechar menu"><X size={20} /></button>
            : <NotificationBell />}
        </div>

        <nav className="sidebar-nav" aria-label="Ferramentas">
          {!carregando && grupos.map(([titulo, itens]) => (
            <Fragment key={titulo}>
              <h2 className="nav-grupo">{titulo}</h2>
              {itens.map((r) => <Item key={r.rota} {...r} bloqueado={r.ia && !assinante} aoClicar={fechar} />)}
            </Fragment>
          ))}
        </nav>

        <div className="sidebar-footer">
          {assinatura && !assinante && !assinatura.confirmar_email && (
            <NavLink to="/planos" className="nav-item nav-assinar" onClick={fechar}>
              <Crown size={19} aria-hidden="true" /><span>Assinar</span>
            </NavLink>
          )}
          <Item rota="/indicadores-basicos" nome="Aprender" icone={BookOpen} aoClicar={fechar} />
          <Item rota="/configuracoes" nome="Configurações" icone={Settings} aoClicar={fechar} />
          <div className="user-profile">
            <div className="avatar">
              {perfil?.photo_url
                ? <img src={perfil.photo_url} alt="" referrerPolicy="no-referrer" />
                : nome.slice(0, 2).toUpperCase()}
            </div>
            <div className="user-info">
              <span className="user-name">{nome}</span>
              {assinatura && <span className="user-role">Plano {assinatura.nome_plano}</span>}
            </div>
            <button type="button" className="logout-btn" onClick={sair} title="Sair da conta" aria-label="Sair da conta">
              <LogOut size={17} />
            </button>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
