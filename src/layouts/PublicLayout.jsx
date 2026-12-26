import { NavLink, Outlet } from 'react-router-dom';
import Logo from '../components/Logo';
import { Botao } from '../components/ui';
import './PublicLayout.css';

/** Topo simples para quem ainda não entrou: simuladores, mercado, aulas, planos e páginas legais. */
export default function PublicLayout() {
  return (
    <div className="pub-moldura">
      <header className="pub-topo">
        <Logo para="/landing" />
        <nav className="pub-nav" aria-label="Páginas abertas">
          <NavLink to="/simuladores">Simuladores</NavLink>
          <NavLink to="/mercado">Altas e Quedas</NavLink>
          <NavLink to="/indicadores-basicos">Aprender</NavLink>
          <NavLink to="/planos">Planos</NavLink>
        </nav>
        <div className="pub-acoes">
          <Botao tipo="texto" pequeno para="/login">Entrar</Botao>
          <Botao pequeno para="/login?modo=criar">Criar conta grátis</Botao>
        </div>
      </header>
      <main className="main-content"><Outlet /></main>
    </div>
  );
}
