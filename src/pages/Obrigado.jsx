import { MailCheck, PartyPopper } from 'lucide-react';
import { useEffect, useState } from 'react';
import DuasCobrancas from '../components/DuasCobrancas';
import Logo from '../components/Logo';
import { Aviso, Botao, Carregando } from '../components/ui';
import { esquecerTroca, trocaPendente } from '../config/planos';
import { COM_IA } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import './Obrigado.css';

/**
 * Página de obrigado: configure https://SEU-DOMINIO/obrigado na Kiwify. Quem já tem conta vê o plano ser
 * liberado aqui; quem comprou sem conta é orientado a abrir o e-mail.
 * Abrir esta página não libera nada: só o aviso assinado da Kiwify faz isso.
 */
export default function Obrigado() {
  const { logado, assinante, assinatura, recarregar } = useConta();
  const [tentativas, setTentativas] = useState(0);
  const mudando = assinante && trocaPendente(assinatura);
  const liberado = assinante && !mudando;
  const esperando = logado && !liberado && tentativas < 40;

  useEffect(() => { document.title = 'Obrigado · InvestorIA'; }, []);
  useEffect(() => { if (liberado) esquecerTroca(); }, [liberado]);
  useEffect(() => {
    if (!esperando) return undefined;
    const tempo = setTimeout(async () => { await recarregar(); setTentativas((t) => t + 1); }, 3000);
    return () => clearTimeout(tempo);
  }, [esperando, tentativas, recarregar]);

  return (
    <div className="obr-tela">
      <Logo />
      {logado && liberado ? (
        <main className="obr-caixa">
          <PartyPopper size={40} aria-hidden="true" />
          <h1>Plano {assinatura.nome_plano} liberado</h1>
          <DuasCobrancas />
          <p>Obrigado por assinar. Por onde você quer começar?</p>
          <div className="obr-opcoes">
            {COM_IA.map((r) => (
              <Botao key={r.rota} tipo="secundario" icone={r.icone} para={r.rota}>{r.nome}</Botao>
            ))}
          </div>
        </main>
      ) : logado ? (
        <main className="obr-caixa">
          <h1>Confirmando seu pagamento</h1>
          {esperando ? <Carregando texto="Isso costuma levar alguns segundos…" /> : (
            <Aviso tipo="info" titulo="A confirmação ainda não chegou">
              No Pix e no cartão ela chega em minutos. No boleto, em até 3 dias úteis. Pode fechar esta página: o acesso é liberado sozinho.
              Se você pagou com outro e-mail, confira também a caixa de entrada dele.
            </Aviso>
          )}
          {mudando
            ? <Botao tipo="secundario" para="/chat">Continuar no plano {assinatura.nome_plano} enquanto isso</Botao>
            : <Botao tipo="secundario" para="/carteira">Usar as ferramentas gratuitas enquanto isso</Botao>}
        </main>
      ) : (
        <main className="obr-caixa">
          <MailCheck size={40} aria-hidden="true" />
          <h1>Obrigado pela compra</h1>
          <p>
            Assim que o pagamento for confirmado, enviaremos um e-mail para o endereço usado na compra, com o link para criar sua senha.
            Confira também o spam.
          </p>
          <Botao para="/login">Já tenho conta: entrar</Botao>
        </main>
      )}
    </div>
  );
}
