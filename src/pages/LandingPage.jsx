import { ArrowRight, Check, Pause, Play, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import CartoesDePlano from '../components/CartoesDePlano';
import Contato from '../components/Contato';
import Logo from '../components/Logo';
import { Botao, Campo } from '../components/ui';
import { DUVIDAS_DE_PLANOS } from '../config/duvidas';
import { COM_IA, GRATUITOS } from '../config/recursos';
import { GARANTIA_DIAS } from '../config/planos';
import { AVISO_LEGAL, EMPRESA } from '../config/site';
import { useConta } from '../context/ContaContext';
import { useBusca } from '../hooks/useBusca';
import { useCampos } from '../hooks/useCampos';
import { api } from '../lib/api';
import { mesesAteRenda, patrimonioNecessario } from '../lib/calculos';
import { moeda, pct } from '../lib/formato';
import HeroParticles from './HeroParticles';
import './LandingPage.css';

const FAZ = [
  'Busca cotações, indicadores e notícias antes de responder',
  'Mostra o que pesa a favor e o que pesa contra',
  'Explica qualquer termo no nível que você pedir',
  'Diz quando não encontrou um dado',
];

const NAO_FAZ = [
  'Não manda comprar nem vender',
  'Não promete lucro nem prevê preço',
  'Não acessa sua corretora nem faz ordens',
  'Não acerta sempre: os números usados ficam à vista para você conferir',
];

const CAMINHOS = [
  ['Estou começando', 'Entenda o básico e veja quanto precisa guardar.', [['/indicadores-basicos', 'Indicadores básicos'], ['/simuladores', 'Simuladores']]],
  ['Já tenho ações', 'Veja lucro, dividendos e risco do que você já comprou.', [['/carteira', 'Minha Carteira'], ['/preco-justo', 'Preço Justo']]],
  ['Gosto de testar', 'Experimente uma regra no passado antes de usar dinheiro de verdade.', [['/backtesting', 'Backtesting'], ['/analise-tecnica', 'Análise Técnica']]],
];

const DUVIDAS = [
  ['O que é grátis?', `As ${GRATUITOS.length} ferramentas sem inteligência artificial, os alertas e as aulas. Basta criar uma conta, sem cartão. Os simuladores e o ranking de altas e quedas nem conta pedem.`],
  ['Preciso entender de investimentos?', 'Não. Cada número vem com uma explicação curta, há aulas para iniciantes e, no plano com IA, você pode perguntar em português do jeito que falaria com um amigo.'],
  ['A IA investe por mim?', 'Não. O InvestorIA não acessa sua corretora e não faz ordens. Ele organiza os dados e mostra os dois lados. A decisão é sempre sua.'],
  ['De onde vêm os dados?', 'Cotações, balanços e notícias vêm do Yahoo Finance e podem ter atraso. Selic, CDI e inflação vêm do Banco Central.'],
  ...DUVIDAS_DE_PLANOS,
];

const DIVIDENDO = 6;

/** Conta de verdade, sem cadastro: a melhor propaganda das ferramentas gratuitas. */
function ContaDeDividendos() {
  const { campos, valores: v, validos } = useCampos({ renda: { valor: 2000, min: 1, max: 1e7 }, aporte: { valor: 500, max: 1e7 } });
  const taxas = useBusca((sinal) => api('/api/mercado/taxas', { publico: true, sinal }));
  const { executar } = taxas;
  useEffect(() => { executar(); }, [executar]);
  const inflacao = taxas.dados?.ipca_12m.valor ?? 4.5;
  const meses = validos ? mesesAteRenda({ inicial: 0, aporte: v.aporte, dividendoAnual: DIVIDENDO, valorizacaoAnual: inflacao, inflacao }, v.renda) : null;
  const anos = Math.ceil(meses / 12);

  return (
    <div className="lp-conta">
      <div className="lp-conta-campos">
        <Campo rotulo="Quero receber por mês" prefixo="R$" {...campos.renda} />
        <Campo rotulo="Consigo investir por mês" prefixo="R$" {...campos.aporte} />
      </div>
      <div className="lp-conta-resultado" aria-live="polite">
        {validos ? (
          <>
            <p>Você precisa ter investido</p>
            <strong>{moeda(patrimonioNecessario(v.renda, DIVIDENDO), 0)}</strong>
            <p>{meses === null ? `Com ${moeda(v.aporte, 0)} por mês, levaria mais de 60 anos.` : `Com ${moeda(v.aporte, 0)} por mês, você chega lá em cerca de ${anos} ${anos === 1 ? 'ano' : 'anos'}.`}</p>
          </>
        ) : <p>Preencha os dois valores para ver o resultado.</p>}
      </div>
      <p className="lp-conta-nota">
        Em dinheiro de hoje, com dividendos de {DIVIDENDO}% ao ano reinvestidos e ações que só acompanham a inflação de {pct(inflacao)}. É uma simulação, não uma promessa.
      </p>
      <Botao tipo="secundario" icone={ArrowRight} para="/simuladores">Mudar as premissas no simulador</Botao>
    </div>
  );
}

/** Só baixa e toca quando aparece na tela, sem som, e pode ser pausado. */
function Video() {
  const video = useRef(null);
  const [tocando, setTocando] = useState(false);
  useEffect(() => {
    const elemento = video.current;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const naTela = new IntersectionObserver(([e]) => { if (e.isIntersecting) elemento.play().catch(() => {}); else elemento.pause(); }, { threshold: 0.4 });
    naTela.observe(elemento);
    return () => naTela.disconnect();
  }, []);
  return (
    <div className="lp-video">
      <video
        ref={video} src="/videos/AI_teaching_man_to_invest.mp4" poster="/videos/AI_teaching_man_to_invest.jpg" width="1280" height="720"
        muted loop playsInline preload="none" onPlay={() => setTocando(true)} onPause={() => setTocando(false)}
        aria-label="Ilustração: uma assistente virtual mostra gráficos a um investidor"
      />
      <button type="button" onClick={() => (tocando ? video.current.pause() : video.current.play().catch(() => {}))} aria-label={tocando ? 'Pausar o vídeo' : 'Tocar o vídeo'}>
        {tocando ? <Pause size={18} aria-hidden="true" /> : <Play size={18} aria-hidden="true" />}
      </button>
    </div>
  );
}

function Topo() {
  const { logado } = useConta();
  return (
    <header className="lp-topo">
      <Logo para="/landing" />
      <nav aria-label="Seções da página">
        <a href="#gratis">Grátis</a>
        <a href="#ia">Com IA</a>
        <a href="#planos">Planos</a>
        <a href="#duvidas">Dúvidas</a>
      </nav>
      <div>
        {logado ? <Botao pequeno para="/">Abrir o painel</Botao> : (
          <>
            <Botao tipo="texto" pequeno para="/login">Entrar</Botao>
            <Botao pequeno para="/login?modo=criar">Criar conta grátis</Botao>
          </>
        )}
      </div>
    </header>
  );
}

export default function LandingPage() {
  const { logado } = useConta();
  const comecar = logado ? '/' : '/login?modo=criar';
  useEffect(() => { document.title = 'InvestorIA: ferramentas gratuitas e IA para investir na B3'; }, []);

  return (
    <div className="lp" data-theme="dark">
      <Topo />
      <main>
        <section className="lp-hero">
          <HeroParticles />
          <div className="lp-hero-texto">
            <h1>De investidor perdido <em>para estrategista</em></h1>
            <p>
              Acompanhe sua carteira, calcule o preço justo de uma ação e teste estratégias de graça. Quando quiser ir mais fundo, a IA lê os números
              da empresa e mostra os dois lados.
            </p>
            <div className="lp-acoes">
              <Botao para={comecar}>{logado ? 'Abrir o painel' : 'Criar conta grátis'}</Botao>
              <Botao tipo="secundario" href="#gratis">Ver as ferramentas</Botao>
            </div>
            <small>Não pedimos cartão. Você só paga se quiser as análises com IA.</small>
          </div>
          <figure className="lp-tela">
            <img src="/images/tela-carteira.webp" width="1440" height="900" alt="Tela Minha Carteira do InvestorIA com total investido, lucro, dividendos e a divisão por ativo" fetchPriority="high" />
            <figcaption>Minha Carteira, com uma carteira de exemplo</figcaption>
          </figure>
        </section>

        <section className="lp-secao lp-duas">
          <div className="lp-titulo">
            <h2>Quanto falta para viver de dividendos?</h2>
            <p>Faça a conta agora, sem cadastro. O simulador completo mostra o caminho ano a ano e compara a renda fixa já descontando o imposto.</p>
          </div>
          <ContaDeDividendos />
        </section>

        <section className="lp-secao" id="gratis">
          <div className="lp-titulo">
            <h2>{GRATUITOS.length} ferramentas grátis</h2>
            <p>Sem prazo e sem cartão. Crie a conta e use todas.</p>
          </div>
          <ul className="lp-ferramentas">
            {GRATUITOS.map((r) => (
              <li key={r.rota}>
                <Link to={r.rota}>
                  <r.icone size={24} aria-hidden="true" />
                  <strong>{r.nome}</strong>
                  <span>{r.resumo}</span>
                  {r.publica && <small>Abre sem conta <ArrowRight size={14} aria-hidden="true" /></small>}
                </Link>
              </li>
            ))}
          </ul>
        </section>

        <section className="lp-secao" id="ia">
          <div className="lp-titulo">
            <h2>Com IA, para assinantes</h2>
            <p>Quatro jeitos de entender uma empresa ou a sua carteira sem passar horas em planilhas.</p>
          </div>
          <div className="lp-ias">
            {COM_IA.map((r) => (
              <article key={r.rota}>
                <h3><r.icone size={22} aria-hidden="true" /> {r.nome}</h3>
                <p>{r.resumo}</p>
                <div className="lp-exemplo">
                  <h4>{r.exemplo.titulo}</h4>
                  <ul>{r.exemplo.itens.map((i) => <li key={i}>{i}</li>)}</ul>
                </div>
              </article>
            ))}
          </div>
        </section>

        <section className="lp-secao lp-duas">
          <Video />
          <div className="lp-limites">
            <h2>O que a IA faz e o que ela não faz</h2>
            <ul>{FAZ.map((f) => <li key={f}><Check size={18} aria-label="Faz:" role="img" /> {f}</li>)}</ul>
            <ul className="lp-nao">{NAO_FAZ.map((f) => <li key={f}><X size={18} aria-hidden="true" /> {f}</li>)}</ul>
          </div>
        </section>

        <section className="lp-secao">
          <div className="lp-titulo"><h2>Por onde você começa?</h2></div>
          <div className="lp-caminhos">
            {CAMINHOS.map(([titulo, texto, links]) => (
              <article key={titulo}>
                <h3>{titulo}</h3>
                <p>{texto}</p>
                {links.map(([rota, nome]) => <Link key={rota} to={rota}>{nome} <ArrowRight size={15} aria-hidden="true" /></Link>)}
              </article>
            ))}
          </div>
        </section>

        <section className="lp-secao" id="planos">
          <div className="lp-titulo">
            <h2>Comece grátis. Assine se a IA fizer falta.</h2>
            <p>Pagamento pela Kiwify, com {GARANTIA_DIAS} dias para pedir o dinheiro de volta.</p>
          </div>
          <CartoesDePlano />
        </section>

        <section className="lp-secao lp-duvidas" id="duvidas">
          <div className="lp-titulo"><h2>Dúvidas comuns</h2></div>
          <div className="planos-duvidas">
            {DUVIDAS.map(([p, r]) => <details key={p}><summary>{p}</summary><p>{r}</p></details>)}
          </div>
        </section>

        <section className="lp-secao lp-final">
          <h2>Sua próxima decisão pode ter números por trás</h2>
          <Botao para={comecar} icone={ArrowRight}>{logado ? 'Abrir o painel' : 'Criar conta grátis'}</Botao>
        </section>
      </main>

      <footer className="lp-rodape">
        <div>
          <Logo para="/landing" />
          <Contato />
        </div>
        <nav aria-label="Rodapé">
          <Link to="/simuladores">Simuladores</Link>
          <Link to="/mercado">Altas e Quedas</Link>
          <Link to="/indicadores-basicos">Indicadores básicos</Link>
          <Link to="/planos">Planos</Link>
          <Link to="/termos">Termos de Uso</Link>
          <Link to="/privacidade">Privacidade</Link>
        </nav>
        <p>{AVISO_LEGAL}</p>
        <p>© {new Date().getFullYear()} {EMPRESA.nome || 'InvestorIA'}</p>
      </footer>
    </div>
  );
}
