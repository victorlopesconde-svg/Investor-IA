import { useEffect, useRef } from 'react';

const ALCANCE = 130;
const CORES = ['57, 135, 229', '57, 135, 229', '57, 135, 229', '16, 185, 129']; // os nós azuis e verdes do logo

/**
 * Rede de pontos ligados, como no logo. Para quando sai da tela ou quando a aba fica escondida, e fica
 * parada para quem pediu menos movimento no sistema.
 */
export default function HeroParticles() {
  const tela = useRef(null);

  useEffect(() => {
    const canvas = tela.current;
    const ctx = canvas.getContext('2d');
    const parado = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const mouse = { x: -9999, y: -9999 };
    let pontos = [];
    let largura = 0;
    let altura = 0;
    let quadro = 0;
    let visivel = false;

    const desenhar = () => {
      ctx.clearRect(0, 0, largura, altura);
      for (let i = 0; i < pontos.length; i++) {
        const p = pontos[i];
        for (let j = i + 1; j < pontos.length; j++) {
          const d = Math.hypot(p.x - pontos[j].x, p.y - pontos[j].y);
          if (d < ALCANCE) {
            ctx.strokeStyle = `rgba(${p.cor}, ${0.28 * (1 - d / ALCANCE)})`;
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(pontos[j].x, pontos[j].y);
            ctx.stroke();
          }
        }
        ctx.fillStyle = `rgba(${p.cor}, .75)`;
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.raio, 0, Math.PI * 2);
        ctx.fill();
      }
    };

    const mover = () => {
      for (const p of pontos) {
        p.x += p.vx;
        p.y += p.vy;
        if (p.x < 0 || p.x > largura) p.vx *= -1;
        if (p.y < 0 || p.y > altura) p.vy *= -1;
        const d = Math.hypot(p.x - mouse.x, p.y - mouse.y);
        if (d < ALCANCE && d > 0) {
          p.x += ((p.x - mouse.x) / d) * 0.6;
          p.y += ((p.y - mouse.y) / d) * 0.6;
        }
        p.x = Math.min(Math.max(p.x, 0), largura);
        p.y = Math.min(Math.max(p.y, 0), altura);
      }
    };

    const animar = () => {
      mover();
      desenhar();
      quadro = requestAnimationFrame(animar);
    };

    const ligarOuDesligar = () => {
      cancelAnimationFrame(quadro);
      if (visivel && !document.hidden && !parado) quadro = requestAnimationFrame(animar);
    };

    const medir = () => {
      const caixa = canvas.getBoundingClientRect();
      const escala = Math.min(window.devicePixelRatio || 1, 2);
      largura = caixa.width;
      altura = caixa.height;
      canvas.width = Math.round(largura * escala);
      canvas.height = Math.round(altura * escala);
      ctx.setTransform(escala, 0, 0, escala, 0, 0);
      const quantos = Math.min(80, Math.round((largura * altura) / 14000));
      pontos = Array.from({ length: quantos }, (_, i) => ({
        x: Math.random() * largura, y: Math.random() * altura,
        vx: (Math.random() - 0.5) * 0.5, vy: (Math.random() - 0.5) * 0.5,
        raio: 1.4 + Math.random() * 1.8, cor: CORES[i % CORES.length],
      }));
      desenhar();
    };

    const aoMoverMouse = (e) => {
      const caixa = canvas.getBoundingClientRect();
      mouse.x = e.clientX - caixa.left;
      mouse.y = e.clientY - caixa.top;
    };

    const tamanho = new ResizeObserver(medir);
    const naTela = new IntersectionObserver(([e]) => { visivel = e.isIntersecting; ligarOuDesligar(); });
    tamanho.observe(canvas);
    naTela.observe(canvas);
    window.addEventListener('pointermove', aoMoverMouse, { passive: true });
    document.addEventListener('visibilitychange', ligarOuDesligar);
    return () => {
      cancelAnimationFrame(quadro);
      tamanho.disconnect();
      naTela.disconnect();
      window.removeEventListener('pointermove', aoMoverMouse);
      document.removeEventListener('visibilitychange', ligarOuDesligar);
    };
  }, []);

  return <canvas ref={tela} className="lp-rede" aria-hidden="true" />;
}
