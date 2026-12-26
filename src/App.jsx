import { Compass } from 'lucide-react';
import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import LimiteDeErro from './components/LimiteDeErro';
import { SoAssinante } from './components/Paywall';
import TelaDeEspera from './components/TelaDeEspera';
import { Botao, Pagina, Vazio } from './components/ui';
import { ContaProvider, useConta } from './context/ContaContext';
import { ThemeProvider } from './context/ThemeContext';
import MainLayout from './layouts/MainLayout';
import PublicLayout from './layouts/PublicLayout';

// Cada tela é baixada só quando é aberta: a página inicial não carrega gráficos nem o chat.
const LandingPage = lazy(() => import('./pages/LandingPage'));
const Auth = lazy(() => import('./pages/Auth'));
const DefinirSenha = lazy(() => import('./pages/DefinirSenha'));
const ConfirmarEmail = lazy(() => import('./pages/ConfirmarEmail'));
const Obrigado = lazy(() => import('./pages/Obrigado'));
const Planos = lazy(() => import('./pages/Planos'));
const Termos = lazy(() => import('./pages/Termos'));
const Privacidade = lazy(() => import('./pages/Privacidade'));

const Carteira = lazy(() => import('./pages/Carteira'));
const PrecoJusto = lazy(() => import('./pages/PrecoJusto'));
const Market = lazy(() => import('./pages/Market'));
const Simuladores = lazy(() => import('./pages/Simuladores'));
const CompareStocks = lazy(() => import('./components/CompareStocks'));
const MagicFormula = lazy(() => import('./components/MagicFormula'));
const TechnicalAnalysis = lazy(() => import('./pages/TechnicalAnalysis'));
const Backtesting = lazy(() => import('./pages/Backtesting'));
const Insights = lazy(() => import('./pages/Insights'));
const Settings = lazy(() => import('./pages/Settings'));
const BasicIndicators = lazy(() => import('./pages/BasicIndicators'));
const LearnTechnicalAnalysis = lazy(() => import('./pages/LearnTechnicalAnalysis'));
const LearnBacktesting = lazy(() => import('./pages/LearnBacktesting'));
const LearnInsights = lazy(() => import('./pages/LearnInsights'));

const Chat = lazy(() => import('./pages/Chat'));
const RaioX = lazy(() => import('./pages/RaioX'));
const DoisLados = lazy(() => import('./pages/DoisLados'));
const Documentos = lazy(() => import('./pages/Documentos'));

/** Assinante começa no chat; quem usa de graça, na carteira. */
function Inicio() {
  const { logado, carregando, assinante } = useConta();
  if (!logado) return <Navigate to="/landing" replace />;
  if (carregando) return <TelaDeEspera />;
  return <Navigate to={assinante ? '/chat' : '/carteira'} replace />;
}

function SoLogado() {
  const { logado, motivoDaSaida } = useConta();
  const local = useLocation();
  if (logado) return <Outlet />;
  if (motivoDaSaida === 'saiu') return <Navigate to="/landing" replace />;
  return <Navigate to="/login" replace state={{ de: local.pathname + local.search + local.hash }} />;
}

/** Depois de entrar, volta para a tela que a pessoa tentou abrir. */
function SoVisitante() {
  const { logado } = useConta();
  const { state } = useLocation();
  return logado ? <Navigate to={state?.de || '/'} replace /> : <Outlet />;
}

/** Telas abertas a todos: com o menu completo para quem entrou, com o topo simples para quem não entrou. */
function LayoutAberto() {
  const { logado } = useConta();
  return logado ? <MainLayout /> : <PublicLayout />;
}

function NaoEncontrada() {
  return (
    <Pagina titulo="Página não encontrada" largura="estreito">
      <Vazio icone={Compass} titulo="Esta página não existe" acoes={<Botao para="/">Voltar ao início</Botao>}>
        O endereço pode ter mudado ou sido digitado errado.
      </Vazio>
    </Pagina>
  );
}

const assinantes = (rota, tela) => <Route path={rota} element={<SoAssinante rota={rota}>{tela}</SoAssinante>} />;

function Rotas() {
  return (
    <Suspense fallback={<TelaDeEspera />}>
      <Routes>
        <Route path="/" element={<Inicio />} />
        <Route path="/landing" element={<LandingPage />} />
        <Route path="/definir-senha" element={<DefinirSenha />} />
        <Route path="/confirmar-email" element={<ConfirmarEmail />} />
        <Route path="/obrigado" element={<Obrigado />} />

        <Route element={<SoVisitante />}>
          <Route path="/login" element={<Auth />} />
        </Route>

        <Route element={<LayoutAberto />}>
          <Route path="/planos" element={<Planos />} />
          <Route path="/simuladores" element={<Simuladores />} />
          <Route path="/mercado" element={<Market />} />
          <Route path="/indicadores-basicos" element={<BasicIndicators />} />
          <Route path="/aprender/analise-tecnica" element={<LearnTechnicalAnalysis />} />
          <Route path="/aprender/backtesting" element={<LearnBacktesting />} />
          <Route path="/aprender/insights" element={<LearnInsights />} />
          <Route path="/termos" element={<Termos />} />
          <Route path="/privacidade" element={<Privacidade />} />
          <Route path="*" element={<NaoEncontrada />} />
        </Route>

        <Route element={<SoLogado />}>
          <Route element={<MainLayout />}>
            <Route path="/carteira" element={<Carteira />} />
            <Route path="/preco-justo" element={<PrecoJusto />} />
            <Route path="/comparacao" element={<CompareStocks />} />
            <Route path="/formula-magica" element={<MagicFormula />} />
            <Route path="/analise-tecnica" element={<TechnicalAnalysis />} />
            <Route path="/backtesting" element={<Backtesting />} />
            <Route path="/insights" element={<Insights />} />
            <Route path="/configuracoes" element={<Settings />} />

            {/* Telas com IA: só para assinantes (o servidor também confere). */}
            {assinantes('/chat', <Chat />)}
            {assinantes('/raio-x', <RaioX />)}
            {assinantes('/dois-lados', <DoisLados />)}
            {assinantes('/documentos', <Documentos />)}
          </Route>
        </Route>
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <LimiteDeErro>
        <BrowserRouter>
          <ContaProvider>
            <Rotas />
          </ContaProvider>
        </BrowserRouter>
      </LimiteDeErro>
    </ThemeProvider>
  );
}

