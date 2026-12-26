import { ScrollText } from 'lucide-react';
import { Link } from 'react-router-dom';
import Contato from '../components/Contato';
import { Cartao, Pagina } from '../components/ui';
import { GARANTIA_DIAS } from '../config/planos';
import { TERMOS_ATUALIZADOS_EM } from '../config/site';
import './Legal.css';

/* Modelo escrito para o funcionamento real do site. Peça a revisão de um advogado antes de publicar.
   Ao mudar o texto, mude também VERSAO_DOS_TERMOS em agent/config.py. */
export default function Termos() {
  return (
    <Pagina icone={ScrollText} titulo="Termos de Uso" resumo={`Atualizados em ${TERMOS_ATUALIZADOS_EM}`} largura="estreito">
      <Cartao>
        <div className="legal">
          <p>Ao criar uma conta ou assinar um plano, você concorda com as regras abaixo. Se não concordar, não use o serviço.</p>

          <h2>1. O que é o InvestorIA</h2>
          <p>
            Um site com ferramentas para estudar e acompanhar investimentos na B3. Parte delas é gratuita. As que usam inteligência artificial
            exigem assinatura.
          </p>

          <h2>2. Não é recomendação de investimento</h2>
          <p>
            Todo o conteúdo é educativo e informativo. O InvestorIA <strong>não é consultor, analista nem gestor de investimentos</strong>, não
            conhece seu perfil de risco e não recomenda comprar, vender ou manter nenhum ativo. As decisões são suas. Investimentos podem dar
            prejuízo, e rentabilidade passada não garante resultado futuro.
          </p>

          <h2>3. Dados e inteligência artificial podem errar</h2>
          <ul>
            <li>Cotações e indicadores vêm de fontes públicas de terceiros. Podem atrasar, faltar ou conter erros.</li>
            <li>Respostas de IA podem estar incompletas ou erradas, mesmo quando parecem seguras. Confira o que for importante em fontes oficiais, como a empresa, a CVM e a B3.</li>
            <li>Simulações são contas feitas com as premissas que você escolheu, não previsões.</li>
          </ul>

          <h2>4. Sua conta</h2>
          <ul>
            <li>Você precisa ter 18 anos ou mais e informar dados verdadeiros.</li>
            <li>A conta é pessoal. Guarde sua senha e avise se desconfiar de uso indevido.</li>
            <li>Você pode baixar seus dados ou excluir a conta quando quiser, em <Link to="/configuracoes#dados">Configurações</Link>.</li>
          </ul>

          <h2>5. Planos, pagamento e renovação</h2>
          <ul>
            <li>Preços e o que cada plano inclui estão na página de <Link to="/planos">Planos</Link>. O pagamento é processado pela Kiwify.</li>
            <li>A assinatura <strong>renova automaticamente</strong> ao fim de cada período, mensal ou anual, até você cancelar.</li>
            <li>O valor promocional do primeiro mês vale só para a primeira cobrança do plano mensal.</li>
            <li>Cada plano tem uma cota mensal de uso da IA. Ao acabar, ela volta a ficar cheia no ciclo seguinte, e a cota não usada não se acumula.</li>
            <li>Se o preço mudar, avisaremos antes da renovação.</li>
          </ul>

          <h2>6. Cancelamento e reembolso</h2>
          <ul>
            <li>Você pode cancelar quando quiser pela Kiwify. O acesso continua até o fim do período já pago.</li>
            <li>Nos primeiros {GARANTIA_DIAS} dias após a compra, você pode desistir e receber todo o dinheiro de volta, como garante o Código de Defesa do Consumidor. O acesso termina com o reembolso.</li>
          </ul>

          <h2>7. O que não é permitido</h2>
          <ul>
            <li>Compartilhar ou revender o acesso.</li>
            <li>Extrair dados em massa, usar robôs ou tentar contornar limites, cotas ou proteções.</li>
            <li>Enviar conteúdo ilegal, vírus ou documentos que você não tem o direito de usar.</li>
          </ul>
          <p>Podemos suspender contas que descumpram estas regras. Quando possível, avisaremos antes.</p>

          <h2>8. Seu conteúdo</h2>
          <p>
            Sua carteira, suas conversas e seus documentos continuam sendo seus. Usamos esse conteúdo só para prestar o serviço, como explica
            a <Link to="/privacidade">Política de Privacidade</Link>.
          </p>

          <h2>9. Disponibilidade</h2>
          <p>
            Trabalhamos para manter o site no ar, mas pode haver manutenção ou falha de fornecedores. Os alertas dependem de
            dados de terceiros, que podem atrasar ou falhar: não os use como única proteção de uma operação.
          </p>

          <h2>10. Mudanças e lei aplicável</h2>
          <p>
            Se mudarmos algo importante nestes termos, avisaremos no site ou por e-mail. Vale a lei brasileira, e você pode acionar a Justiça
            na cidade onde mora.
          </p>

          <h2>11. Contato</h2>
          <Contato />
        </div>
      </Cartao>
    </Pagina>
  );
}
