import { Check } from 'lucide-react';
import { useState } from 'react';
import { acaoDoPlano, descontoAnual, esquecerTroca, lembrarTroca, linkDePagamento, PLANOS } from '../config/planos';
import { GRATUITOS } from '../config/recursos';
import { useConta } from '../context/ContaContext';
import { data, moeda } from '../lib/formato';
import { Aviso, Botao, Segmentos } from './ui';
import './CartoesDePlano.css';

const DE_GRACA = [`${GRATUITOS.length} ferramentas sem IA`, 'Alertas de preço, volume e RSI', 'Aulas para iniciantes'];

function Cartao({ nome, resumo, preco, detalhe, itens, destaque, children }) {
  return (
    <article className={`plano ${destaque ? 'plano-destaque' : ''}`}>
      <h3>{nome}</h3>
      <p className="plano-resumo">{resumo}</p>
      <p className="plano-preco">{preco}</p>
      <p className="plano-detalhe">{detalhe}</p>
      <ul>{itens.map((i) => <li key={i}><Check size={16} aria-hidden="true" /> {i}</li>)}</ul>
      {children}
    </article>
  );
}

/** Usado na página de planos e na página inicial. */
export default function CartoesDePlano() {
  const { logado, clientId, assinatura, assinante } = useConta();
  const [periodo, setPeriodo] = useState('mensal');
  const anual = periodo === 'anual';
  const desconto = Math.min(...PLANOS.map(descontoAnual));
  const acoes = PLANOS.map((p) => acaoDoPlano(p, periodo, assinatura));

  const botao = (p, acao) => {
    if (acao === 'atual') return <Botao tipo="secundario" para="/configuracoes#assinatura">Seu plano atual</Botao>;
    if (acao === 'ver') return <Botao tipo="secundario" para="/configuracoes#assinatura">Ver minha assinatura</Botao>;
    const mudar = acao === 'mudar';
    return (
      <Botao href={linkDePagamento(p, periodo, clientId)} onClick={() => (mudar ? lembrarTroca(p, periodo) : esquecerTroca())}>
        {!mudar ? `Assinar ${p.nome}` : p.id === assinatura.plano ? `Mudar para o ${p.nome} anual` : `Mudar para o ${p.nome}`}
      </Botao>
    );
  };

  return (
    <div className="planos">
      <Segmentos
        rotulo="Forma de pagamento" valor={periodo} aoMudar={setPeriodo}
        opcoes={[{ id: 'mensal', nome: 'Mensal' }, { id: 'anual', nome: `Anual, ${desconto}% mais barato` }]}
      />
      {acoes.includes('mudar') && (
        <Aviso tipo="info" titulo={`Você assina o plano ${assinatura.nome_plano}`}>
          O plano novo é outra assinatura e vale na hora, com a cota cheia. Depois de pagar, cancele a atual na Kiwify para não pagar pelas duas.
        </Aviso>
      )}
      {assinante && acoes.includes('assinar') && (
        <Aviso tipo="info" titulo={`Seu acesso atual vai até ${data(assinatura.acesso_ate)}`}>
          Se assinar agora, a cobrança é feita hoje e o novo período começa hoje.
        </Aviso>
      )}
      <div className="planos-grade">
        <Cartao nome="Gratuito" resumo="Para organizar a carteira e aprender a analisar." preco="R$ 0" detalhe="Sem cartão e sem prazo" itens={DE_GRACA}>
          {logado
            ? <Botao tipo="secundario" para="/carteira">{assinante ? 'Incluído no seu plano' : 'Seu plano atual'}</Botao>
            : <Botao tipo="secundario" para="/login?modo=criar">Criar conta grátis</Botao>}
        </Cartao>

        {PLANOS.map((p, i) => (
          <Cartao
            key={p.id} nome={p.nome} resumo={p.resumo} itens={p.itens} destaque={p.id === 'pro'}
            preco={<>{moeda(anual ? p.anual.preco / 12 : p.mensal.preco)}<small> por mês</small></>}
            detalhe={anual
              ? `${moeda(p.anual.preco)} cobrados uma vez por ano`
              : `Primeiro mês por ${moeda(p.mensal.primeiroMes)}. Depois, ${moeda(p.mensal.preco)} por mês`}
          >
            {botao(p, acoes[i])}
          </Cartao>
        ))}
      </div>
    </div>
  );
}
