import { ClipboardPaste, Pencil, Plus, ShoppingCart, Trash2, WalletCards } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import Barras from '../components/Barras';
import ConviteIA from '../components/ConviteIA';
import Janela from '../components/Janela';
import StockModal from '../components/StockModal';
import {
  Aviso, Botao, Campo, Carregando, Cartao, Falha, Indicador, Pagina, Vazio, Variacao,
} from '../components/ui';
import { useBusca } from '../hooks/useBusca';
import { api } from '../lib/api';
import { codigoDaB3, posicaoAjustada, somarCompra } from '../lib/ativo';
import { data, lerNumero, moeda, numero, paraCampo, pct } from '../lib/formato';
import { lerPosicoes } from '../lib/importar';
import './Carteira.css';

const quantia = (v) => numero(v, Number.isInteger(v) ? 0 : 4).replace(/,(\d*?)0+$/, (_, d) => (d ? `,${d}` : ''));
const soOQueSalva = ({ ticker, quantidade, preco_medio, meta, conferida }) => ({ ticker, quantidade, preco_medio, meta, conferida });

// ── INCLUIR E EDITAR ─────────────────────────────────────────────────────────

function JanelaDoAtivo({ posicao, posicoes, salvar, fechar }) {
  const [campos, setCampos] = useState({
    ticker: posicao?.ticker || '', quantidade: paraCampo(posicao?.quantidade, 8), preco: paraCampo(posicao?.preco_medio, 4), meta: paraCampo(posicao?.meta),
  });
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [confirmarRemocao, setConfirmarRemocao] = useState(false);

  const mudar = (nome) => (e) => { setCampos((c) => ({ ...c, [nome]: e.target.value })); setError(''); };
  const ticker = codigoDaB3(campos.ticker);
  const [quantidade, preco] = [lerNumero(campos.quantidade), lerNumero(campos.preco)];
  const jaTem = !posicao && posicoes.find((p) => p.ticker === ticker);
  const somada = jaTem && quantidade > 0 && preco >= 0 ? somarCompra(posicaoAjustada(jaTem), quantidade, preco) : null;

  const gravar = async (lista) => {
    setIsLoading(true);
    try {
      await salvar(lista);
      fechar();
    } catch (e) {
      setError(e.message);
      setIsLoading(false);
    }
  };

  const enviar = (e) => {
    e.preventDefault();
    const meta = campos.meta.trim() ? lerNumero(campos.meta) : null;
    if (!ticker) return setError('Use o código da B3, como PETR4 ou HGLG11.');
    if (!(quantidade > 0)) return setError('Informe uma quantidade maior que zero.');
    if (!(preco >= 0)) return setError('Informe o preço médio que você pagou.');
    if (meta !== null && !(meta >= 0 && meta <= 100)) return setError('A meta deve ficar entre 0% e 100%.');
    const nova = somada ? { ...somada, meta: meta ?? jaTem.meta } : { ticker, quantidade, preco_medio: preco, meta, conferida: true };
    const existe = posicoes.some((p) => p.ticker === ticker);
    return gravar(existe ? posicoes.map((p) => (p.ticker === ticker ? nova : p)) : [...posicoes, nova]);
  };

  return (
    <Janela titulo={posicao ? `Editar ${posicao.ticker}` : 'Adicionar ativo'} aoFechar={fechar}>
      <form className="cart-form" onSubmit={enviar}>
        {!posicao && (
          <Campo rotulo="Código do ativo" value={campos.ticker} onChange={mudar('ticker')} placeholder="PETR4" maxLength={10} autoCapitalize="characters" autoComplete="off" required dica="Ações, FIIs, ETFs e BDRs da B3." />
        )}
        {posicao?.recalculada && <Aviso tipo="info">Já recalculamos a quantidade e o preço médio. Confira com o extrato da corretora e salve.</Aviso>}
        <div className="ui-formulario">
          <Campo rotulo="Quantidade" value={campos.quantidade} onChange={mudar('quantidade')} inputMode="decimal" placeholder="100" maxLength={16} required />
          <Campo rotulo="Preço médio pago" prefixo="R$" value={campos.preco} onChange={mudar('preco')} inputMode="decimal" placeholder="32,50" maxLength={16} required />
          <Campo rotulo="Meta na carteira" sufixo="%" value={campos.meta} onChange={mudar('meta')} inputMode="decimal" maxLength={6} dica="Opcional" />
        </div>
        {somada && (
          <Aviso tipo="info">
            Você já tem {quantia(jaTem.quantidade)} de {ticker}. A compra será somada: {quantia(somada.quantidade)} unidades com preço médio de {moeda(somada.preco_medio)}.
          </Aviso>
        )}
        {posicao && <p className="ui-nota">Vendeu uma parte? Diminua só a quantidade: o preço médio não muda na venda.</p>}
        {error && <Aviso tipo="erro">{error}</Aviso>}
        <div className="cart-form-acoes">
          <Botao type="submit" carregando={isLoading}>{posicao ? 'Salvar' : 'Adicionar'}</Botao>
          {posicao && (confirmarRemocao
            ? <Botao tipo="perigo" icone={Trash2} disabled={isLoading} onClick={() => gravar(posicoes.filter((p) => p.ticker !== posicao.ticker))}>Confirmar remoção</Botao>
            : <Botao tipo="texto" icone={Trash2} disabled={isLoading} onClick={() => setConfirmarRemocao(true)}>Remover da carteira</Botao>)}
        </div>
      </form>
    </Janela>
  );
}

function JanelaDaLista({ posicoes, salvar, fechar }) {
  const [texto, setTexto] = useState('');
  const [trocarTudo, setTrocarTudo] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const { posicoes: lidas, recusadas } = useMemo(() => lerPosicoes(texto), [texto]);

  const enviar = async (e) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');
    const novas = new Map((trocarTudo ? [] : posicoes).map((p) => [p.ticker, p]));
    lidas.forEach((p) => novas.set(p.ticker, { ...p, meta: p.meta ?? novas.get(p.ticker)?.meta ?? null }));
    try {
      await salvar([...novas.values()]);
      fechar();
    } catch (err) {
      setError(err.message);
      setIsLoading(false);
    }
  };

  return (
    <Janela titulo="Colar de uma planilha" aoFechar={fechar}>
      <form className="cart-form" onSubmit={enviar}>
        <Campo rotulo="Uma linha por ativo: código, quantidade e preço médio" dica="Copie as colunas direto do Excel, do Google Planilhas ou do extrato da corretora. Se quiser, inclua a meta (%) no fim.">
          {(atributos) => (
            <textarea {...atributos} rows={7} maxLength={20000} spellCheck={false} value={texto} onChange={(e) => { setTexto(e.target.value); setError(''); }} placeholder={'PETR4   100   32,50\nITSA4   500   9,80\nHGLG11   20   158,00'} />
          )}
        </Campo>
        {lidas.length > 0 && (
          <div className="cart-lidas">
            <strong>{lidas.length === 1 ? '1 ativo reconhecido' : `${lidas.length} ativos reconhecidos`}</strong>
            <ul>{lidas.map((p) => <li key={p.ticker}><b>{p.ticker}</b> {quantia(p.quantidade)} a {moeda(p.preco_medio)}{p.meta != null && `, meta ${pct(p.meta, { casas: 0 })}`}</li>)}</ul>
          </div>
        )}
        {recusadas.length > 0 && (
          <Aviso tipo="atencao" titulo="Estas linhas ficaram de fora">
            {recusadas.slice(0, 5).map((r) => <div key={r.linha}>{r.linha}: {r.motivo}</div>)}
            {recusadas.length > 5 && `e mais ${recusadas.length - 5}`}
          </Aviso>
        )}
        {posicoes.length > 0 && (
          <label className="ui-marcar">
            <input type="checkbox" checked={trocarTudo} onChange={(e) => setTrocarTudo(e.target.checked)} />
            <span>Apagar da carteira o que não estiver nesta lista. Sem marcar, os ativos com o mesmo código são atualizados e os outros ficam como estão.</span>
          </label>
        )}
        {error && <Aviso tipo="erro">{error}</Aviso>}
        <div className="cart-form-acoes">
          <Botao type="submit" carregando={isLoading} disabled={!lidas.length}>Salvar na carteira</Botao>
        </div>
      </form>
    </Janela>
  );
}

// ── PRÓXIMO APORTE ───────────────────────────────────────────────────────────

function Aporte({ posicoes, salvar }) {
  const [edicoes, setEdicoes] = useState({}); // só as metas que a pessoa mexeu e ainda não salvou
  const [valor, setValor] = useState('');
  const [aviso, setAviso] = useState('');
  const [registrando, setRegistrando] = useState(false);
  const textoDa = (p) => edicoes[p.ticker] ?? paraCampo(p.meta);
  const metaDa = (p) => (textoDa(p).trim() ? lerNumero(textoDa(p)) : 0);
  const soma = posicoes.reduce((s, p) => s + metaDa(p), 0);
  const fechou = Math.abs(soma - 100) <= 0.5;

  const { dados, isLoading, error, executar, definir } = useBusca(async (sinal, aporte) => {
    if (Object.keys(edicoes).length) {
      await salvar(posicoes.map((p) => ({ ...p, meta: textoDa(p).trim() ? metaDa(p) : null })));
      setEdicoes({});
    }
    return api('/api/carteira/aporte', { metodo: 'POST', corpo: { aporte }, sinal });
  });

  const dividirIgual = () => {
    const cada = Math.floor(10000 / posicoes.length) / 100;
    setEdicoes(Object.fromEntries(posicoes.map((p) => [p.ticker, paraCampo(cada)])));
    setAviso('');
  };

  const calcular = (e) => {
    e.preventDefault();
    const aporte = lerNumero(valor);
    setAviso('');
    if (posicoes.some((p) => !(metaDa(p) >= 0 && metaDa(p) <= 100))) return setAviso('Cada meta deve ficar entre 0% e 100%.');
    if (!fechou) return setAviso(`As metas somam ${pct(soma, { casas: 1 })}. Ajuste para que somem 100%.`);
    if (!(aporte > 0)) return setAviso('Informe quanto você vai investir.');
    return executar(aporte);
  };

  const registrar = async () => {
    setRegistrando(true);
    setAviso('');
    const compras = new Map(dados.itens.filter((i) => i.quantidade > 0).map((i) => [i.ticker, i]));
    try {
      await salvar(posicoes.map((p) => (compras.has(p.ticker) ? somarCompra(posicaoAjustada(p), compras.get(p.ticker).quantidade, compras.get(p.ticker).preco) : p)));
      definir(null);
      setValor('');
    } catch (e) {
      setAviso(e.message);
    } finally {
      setRegistrando(false);
    }
  };

  return (
    <Cartao titulo="Onde colocar o próximo aporte" descricao="Diga quanto cada ativo deve pesar na carteira. Calculamos quantas unidades comprar para chegar mais perto disso, sem vender nada.">
      <form className="cart-form" onSubmit={calcular}>
        <div className="cart-metas">
          {posicoes.map((p) => (
            <label key={p.ticker} className="cart-meta">
              <span>{p.ticker}<small>hoje {pct(p.peso, { casas: 0 })}</small></span>
              <input inputMode="decimal" maxLength={6} value={textoDa(p)} placeholder="0" onChange={(e) => { setEdicoes((m) => ({ ...m, [p.ticker]: e.target.value })); setAviso(''); }} />
              <span aria-hidden="true">%</span>
            </label>
          ))}
        </div>
        <div className="cart-soma">
          <span className={fechou ? 'ui-lucro' : 'ui-neutro'}>
            Soma das metas: <strong>{pct(soma, { casas: soma % 1 ? 1 : 0 })}</strong>
            {!fechou && Number.isFinite(soma) && (soma < 100 ? `, faltam ${pct(100 - soma, { casas: 1 })}` : `, passou ${pct(soma - 100, { casas: 1 })}`)}
          </span>
          <Botao tipo="texto" pequeno onClick={dividirIgual}>Dividir igualmente</Botao>
        </div>
        <div className="cart-aporte">
          <Campo rotulo="Quanto vou investir" prefixo="R$" value={valor} onChange={(e) => { setValor(e.target.value); setAviso(''); }} inputMode="decimal" placeholder="1.000,00" maxLength={16} />
          <Botao type="submit" carregando={isLoading}>Calcular</Botao>
        </div>
        {(aviso || error) && <Aviso tipo="erro">{aviso || error.message}</Aviso>}
      </form>

      {dados && (
        <div className="cart-resultado">
          <div className="ui-tabela-caixa">
            <table className="ui-tabela">
              <thead><tr><th>Ativo</th><th>Comprar</th><th>Preço</th><th>Total</th><th>Peso hoje</th><th>Peso depois</th><th>Meta</th></tr></thead>
              <tbody>
                {dados.itens.map((i) => (
                  <tr key={i.ticker}>
                    <td><strong>{i.ticker}</strong></td>
                    <td>{i.quantidade ? <strong>{numero(i.quantidade, 0)}</strong> : <span className="ui-neutro">nada</span>}</td>
                    <td>{moeda(i.preco)}</td><td>{i.quantidade ? moeda(i.valor) : '—'}</td>
                    <td>{pct(i.peso_antes, { casas: 1 })}</td><td>{pct(i.peso_depois, { casas: 1 })}</td><td>{pct(i.meta, { casas: 1 })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="cart-form-acoes">
            {dados.itens.some((i) => i.quantidade > 0) && <Botao tipo="secundario" icone={ShoppingCart} carregando={registrando} onClick={registrar}>Já comprei: somar à carteira</Botao>}
            <span className="ui-nota">Sobram {moeda(dados.sobra)}. A conta segue as metas que você definiu e não é uma recomendação.</span>
          </div>
        </div>
      )}
    </Cartao>
  );
}

// ── PÁGINA ───────────────────────────────────────────────────────────────────

function Tabela({ posicoes, abrir, editar }) {
  return (
    <div className="ui-tabela-caixa cart-tabela">
      <table className="ui-tabela">
        <thead>
          <tr>
            <th>Ativo</th><th className="cart-largo">Quantidade</th><th className="cart-largo">Preço médio</th><th className="cart-largo">Preço atual</th><th>Valor</th><th>Resultado</th>
            <th className="cart-largo">Dividendos em 12 meses</th><th className="cart-largo">Peso</th><th><span className="somente-leitor">Editar</span></th>
          </tr>
        </thead>
        <tbody>
          {posicoes.map((p) => (
            <tr key={p.ticker}>
              <td>
                <button type="button" className="ui-link" onClick={() => abrir(p.ticker)}>{p.ticker}</button>
                <span className="ui-sub cart-nome cart-largo">{p.nome}</span>
                <span className="ui-sub cart-estreito">{quantia(p.quantidade)} a {moeda(p.preco_medio)}</span>
              </td>
              <td className="cart-largo">{quantia(p.quantidade)}</td>
              <td className="cart-largo">{moeda(p.preco_medio)}</td>
              <td className="cart-largo">{moeda(p.preco)}<span className="ui-sub"><Variacao valor={p.variacao_dia} icone={false} /></span></td>
              <td>{moeda(p.valor)}<span className="ui-sub cart-estreito"><Variacao valor={p.variacao_dia} icone={false} /></span></td>
              <td><Variacao valor={p.lucro} formatar={moeda} icone={false} /><span className="ui-sub"><Variacao valor={p.lucro_pct} icone={false} /></span></td>
              <td className="cart-largo">{moeda(p.dividendos_12m)}<span className="ui-sub">{p.yield_sobre_custo > 0 ? `${pct(p.yield_sobre_custo, { casas: 1 })} do que pagou` : ''}</span></td>
              <td className="cart-largo">{pct(p.peso, { casas: 1 })}<span className="ui-sub">{p.meta != null ? `meta ${pct(p.meta, { casas: 1 })}` : ''}</span></td>
              <td><button type="button" className="cart-editar" onClick={() => editar(p)} aria-label={`Editar ${p.ticker}`}><Pencil size={16} /></button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function comoMudou(fator) {
  if (fator < 1) return `cada ${numero(1 / fator, Number.isInteger(1 / fator) ? 0 : 2)} viraram 1`;
  return Number.isInteger(fator) ? `cada uma virou ${fator}` : `cada 100 viraram ${numero(100 * fator, 0)}`;
}

/** Grupamento, desdobramento ou bonificação depois da última edição: os números guardados ficaram velhos. */
function AvisoDeAjuste({ posicao, acertar, confirmar }) {
  const [estado, setEstado] = useState({ isLoading: false, error: '' });
  const jaEstaCerta = async () => {
    setEstado({ isLoading: true, error: '' });
    try {
      await confirmar();
    } catch (e) {
      setEstado({ isLoading: false, error: e.message });
    }
  };
  return (
    <Aviso
      tipo="atencao" titulo={`A quantidade de ${posicao.ticker} mudou em ${data(posicao.ajuste.data)}: ${comoMudou(posicao.ajuste.fator)}`}
      acoes={(
        <>
          <Botao pequeno onClick={acertar}>Acertar</Botao>
          <Botao tipo="secundario" pequeno carregando={estado.isLoading} onClick={jaEstaCerta}>Já está certa</Botao>
        </>
      )}
    >
      {estado.error || 'Houve grupamento, desdobramento ou bonificação depois da sua última edição. Até você acertar, o resultado desta posição fica errado.'}
    </Aviso>
  );
}

const grupos = (lista) => lista.map((g) => ({ nome: g.nome, valor: g.pct, texto: pct(g.pct, { casas: 1 }), detalhe: moeda(g.valor) }));

function Resumo({ dados }) {
  const t = dados.totais;
  return (
    <>
      <div className="ui-indicadores">
        <Indicador rotulo="Valor atual" valor={moeda(t.valor)} detalhe={`${moeda(t.custo)} investidos`} />
        <Indicador rotulo="Resultado, sem contar dividendos" valor={<Variacao valor={t.lucro} formatar={moeda} icone={false} />} detalhe={<Variacao valor={t.lucro_pct} />} />
        <Indicador rotulo="No último pregão" valor={<Variacao valor={t.ganho_dia} formatar={moeda} icone={false} />} detalhe={<Variacao valor={t.variacao_dia} />} />
        <Indicador rotulo="Dividendos em 12 meses" valor={moeda(t.dividendos_12m)} detalhe={`${pct(t.dividendos_pct, { casas: 1 })} do valor, média de ${moeda(t.dividendos_12m / 12)} por mês`} />
      </div>
      {dados.sem_cotacao.length > 0 && (
        <Aviso tipo="atencao">Sem cotação agora para {dados.sem_cotacao.join(', ')}. {dados.sem_cotacao.length > 1 ? 'Eles ficaram' : 'Ele ficou'} fora dos totais.</Aviso>
      )}
    </>
  );
}

function Divisao({ dados }) {
  const c = dados.concentracao;
  if (!c.maior) return null;
  return (
    <div className="cart-divisao">
      <div>
        <Cartao titulo="Por tipo"><Barras rotulo="Peso por tipo de ativo" total={100} itens={grupos(dados.por_tipo)} /></Cartao>
        <Cartao titulo="Concentração">
          <dl className="cart-concentracao">
            <div><dt>Maior posição</dt><dd>{c.maior.ticker}, {pct(c.maior.pct, { casas: 1 })}</dd></div>
            <div><dt>Três maiores juntas</dt><dd>{pct(c.tres_maiores_pct, { casas: 1 })}</dd></div>
            <div><dt>Diversificação real</dt><dd>{numero(c.ativos_efetivos, 1)} ativos</dd></div>
          </dl>
          <p className="ui-nota">
            Você tem {dados.posicoes.length} {dados.posicoes.length > 1 ? 'ativos' : 'ativo'}, mas os pesos equivalem a uma carteira com {numero(c.ativos_efetivos, 1)} de
            tamanho igual. Quanto menor esse número, mais o resultado depende de poucos.
          </p>
        </Cartao>
      </div>
      <Cartao titulo="Por setor"><Barras rotulo="Peso por setor" total={100} itens={grupos(dados.por_setor)} /></Cartao>
    </div>
  );
}

export default function Carteira() {
  const { dados, error, executar, definir } = useBusca((sinal) => api('/api/carteira', { sinal }));
  const [janela, setJanela] = useState(null); // 'novo' | 'lista' | { posicao }
  const [ativoAberto, setAtivoAberto] = useState(null);
  useEffect(() => { executar(); }, [executar]);

  const salvar = async (posicoes) => definir(await api('/api/carteira', { metodo: 'PUT', corpo: { posicoes: posicoes.map(soOQueSalva) } }));
  const fechar = () => setJanela(null);
  const posicoes = dados?.posicoes || [];
  const botoes = (
    <>
      <Botao icone={Plus} onClick={() => setJanela('novo')}>Adicionar ativo</Botao>
      <Botao tipo="secundario" icone={ClipboardPaste} onClick={() => setJanela('lista')}>Colar de uma planilha</Botao>
    </>
  );

  return (
    <Pagina icone={WalletCards} titulo="Minha Carteira" resumo="Só você vê estes dados.">
      <Falha erro={error} repetir={executar} />
      {!dados && !error && <Carregando linhas={5} texto="Buscando sua carteira e as cotações…" />}

      {dados && posicoes.length === 0 && (
        <Cartao>
          <Vazio icone={WalletCards} titulo="Monte sua carteira" acoes={botoes}>
            Informe o que você tem e veja quanto ganhou, quanto recebeu de dividendos e onde está concentrado. Não pedimos acesso à sua corretora.
          </Vazio>
        </Cartao>
      )}

      {posicoes.length > 0 && (
        <>
          <Resumo dados={dados} />
          {posicoes.filter((p) => p.ajuste).map((p) => (
            <AvisoDeAjuste
              key={p.ticker} posicao={p} acertar={() => setJanela({ posicao: { ...posicaoAjustada(p), recalculada: true } })}
              confirmar={() => salvar(posicoes.map((x) => (x === p ? { ...p, conferida: true } : x)))}
            />
          ))}
          <Cartao titulo="Seus ativos" descricao={dados.pregao ? `Cotações de ${data(dados.pregao)}, que podem ter atraso` : null} acoes={botoes} className="cart-ativos">
            <Tabela posicoes={posicoes} abrir={setAtivoAberto} editar={(posicao) => setJanela({ posicao })} />
            <p className="ui-nota">Dividendos: o que cada ativo pagou nos últimos 12 meses vezes a quantidade que você tem hoje, antes do imposto.</p>
          </Cartao>
          <Divisao dados={dados} />
          <ConviteIA rota="/raio-x" titulo="Raio-X da Carteira">
            A IA lê seus números e mostra riscos que a tabela não mostra, como ativos que sobem e caem juntos.
          </ConviteIA>
          <Aporte posicoes={posicoes} salvar={salvar} />
        </>
      )}

      {janela === 'novo' && <JanelaDoAtivo posicoes={posicoes} salvar={salvar} fechar={fechar} />}
      {janela?.posicao && <JanelaDoAtivo posicao={janela.posicao} posicoes={posicoes} salvar={salvar} fechar={fechar} />}
      {janela === 'lista' && <JanelaDaLista posicoes={posicoes} salvar={salvar} fechar={fechar} />}
      {ativoAberto && <StockModal ticker={ativoAberto} onClose={() => setAtivoAberto(null)} />}
    </Pagina>
  );
}
