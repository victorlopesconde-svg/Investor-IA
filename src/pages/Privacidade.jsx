import { ShieldCheck } from 'lucide-react';
import { Link } from 'react-router-dom';
import Contato from '../components/Contato';
import { Cartao, Pagina } from '../components/ui';
import { TERMOS_ATUALIZADOS_EM } from '../config/site';
import './Legal.css';

const DADOS = [
  ['Nome, e-mail e senha', 'Criar sua conta e proteger o acesso. A senha é guardada de forma embaralhada: nem nós conseguimos lê-la.', 'Enquanto a conta existir'],
  ['Foto e preferências', 'Personalizar o site. São opcionais.', 'Enquanto a conta existir'],
  ['Carteira e alertas', 'Calcular seus resultados e avisar você.', 'Até você apagar'],
  ['Conversas, análises e documentos enviados', 'Responder com IA e deixar seu histórico disponível.', 'Até você apagar'],
  ['Dados da compra: e-mail, plano, valor e situação', 'Liberar o plano e cumprir obrigações fiscais. Não recebemos os dados do seu cartão.', 'Pelo prazo exigido por lei'],
  ['Registros de acesso: data, hora, IP e ação', 'Segurança e cumprimento do Marco Civil da Internet.', '12 meses'],
];

/* Modelo escrito a partir do que o código realmente faz. Peça a revisão de um advogado antes de publicar e
   atualize a lista de fornecedores se trocar a hospedagem, a IA ou o serviço de e-mail. */
export default function Privacidade() {
  return (
    <Pagina icone={ShieldCheck} titulo="Política de Privacidade" resumo={`Atualizada em ${TERMOS_ATUALIZADOS_EM}`} largura="estreito">
      <Cartao>
        <div className="legal">
          <p>Esta página explica quais dados pessoais usamos, para quê e quais são os seus direitos pela Lei Geral de Proteção de Dados (LGPD).</p>

          <h2>1. Quais dados usamos</h2>
          <div className="ui-tabela-caixa">
            <table className="ui-tabela">
              <thead><tr><th>Dado</th><th>Para quê</th><th>Por quanto tempo</th></tr></thead>
              <tbody>{DADOS.map(([d, p, t]) => <tr key={d}><td><strong>{d}</strong></td><td>{p}</td><td>{t}</td></tr>)}</tbody>
            </table>
          </div>
          <p>
            Usamos esses dados para cumprir o contrato com você, para cumprir obrigações legais e por legítimo interesse em manter o site
            seguro. <strong>Não vendemos seus dados e não mostramos anúncios.</strong>
          </p>

          <h2>2. O que vai para a inteligência artificial</h2>
          <p>
            Quando você usa uma ferramenta de IA, enviamos ao provedor o que ela precisa para responder: sua pergunta, trechos da conversa,
            do documento ou os números da carteira. Seu nome e seu e-mail não vão junto. <strong>Evite escrever CPF, senhas ou dados
            bancários</strong> nas conversas e nos documentos.
          </p>

          <h2>3. Com quem compartilhamos</h2>
          <ul>
            <li><strong>Provedores de IA</strong> (Groq, OpenAI e, se ativado, Google): geram as respostas.</li>
            <li><strong>Kiwify</strong>: processa pagamentos, cancelamentos e reembolsos.</li>
            <li><strong>Hospedagem e banco de dados</strong>: guardam o site e os dados.</li>
            <li><strong>Serviço de e-mail</strong>: entrega mensagens da conta, como a troca de senha.</li>
            <li><strong>Google</strong>, se você escolher entrar com ele, e <strong>Cloudflare</strong>, para barrar robôs no cadastro.</li>
            <li>Autoridades, quando a lei exigir.</li>
          </ul>
          <p>Alguns desses fornecedores ficam fora do Brasil. Nesses casos, seguimos as regras da LGPD para transferência internacional.</p>

          <h2>4. Cookies</h2>
          <p>
            Usamos só o necessário: um cookie para manter você conectado, que dura até 7 dias, e a sua preferência de tema, guardada no
            navegador. Não usamos cookies de propaganda nem de rastreamento.
          </p>

          <h2>5. Seus direitos</h2>
          <p>
            Você pode acessar, corrigir, levar embora ou apagar seus dados. Em <Link to="/configuracoes#dados">Configurações</Link> dá para baixar
            uma cópia de tudo e excluir a conta na hora. Ao excluir, apagamos o conteúdo da conta. Ficam só os registros de pagamento e de acesso
            que a lei manda guardar. Para outros pedidos, fale com a gente. Você também pode reclamar à ANPD, a autoridade brasileira de proteção de dados.
          </p>

          <h2>6. Segurança</h2>
          <p>
            A conexão é criptografada, as senhas são embaralhadas e cada pessoa só acessa os próprios dados. Nenhum sistema é infalível: se
            houver um incidente que possa afetar você, avisaremos você e a ANPD.
          </p>

          <h2>7. Menores de idade</h2>
          <p>O serviço é para maiores de 18 anos.</p>

          <h2>8. Contato</h2>
          <Contato />
        </div>
      </Cartao>
    </Pagina>
  );
}
