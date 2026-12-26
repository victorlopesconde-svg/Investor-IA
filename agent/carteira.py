"""
carteira.py
Minha Carteira (gratuito): lucro, alocação, concentração e divisão de aportes, a partir das posições que a
pessoa digitou e de cotações públicas. São contas: aqui não entra IA (ver relatorios_ia.py).
"""
import logging
import math
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

import pandas as pd

import market_data
from erros import ErroUsuario
from market_data import SETORES, normalizar_ticker, numero, tipo_do_ativo

logger = logging.getLogger(__name__)

MAX_POSICOES = 60


def validar_posicoes(itens: List[Dict]) -> List[Dict]:
    """
    Confere o que veio da tela e devolve no formato do banco. O mesmo código em duas linhas vira uma
    posição só, com o preço médio ponderado.
    """
    if len(itens) > MAX_POSICOES:
        raise ErroUsuario(f"A carteira aceita até {MAX_POSICOES} ativos.")
    juntas: Dict[str, Dict] = {}
    for item in itens:
        ticker = normalizar_ticker(str(item.get("ticker") or ""), somente_b3=True)
        quantidade, preco = numero(item.get("quantidade")), numero(item.get("preco_medio"))
        meta = numero(item.get("meta"))
        if quantidade is None or not 0 < quantidade <= 1e9:
            raise ErroUsuario(f"{ticker}: informe uma quantidade maior que zero.")
        if preco is None or not 0 <= preco <= 1e7:
            raise ErroUsuario(f"{ticker}: informe o preço médio de compra.")
        if meta is not None and not 0 <= meta <= 100:
            raise ErroUsuario(f"{ticker}: a meta deve ficar entre 0% e 100%.")
        ja = juntas.get(ticker)
        if ja:
            total = ja["quantity"] + quantidade
            ja["avg_price"] = (ja["quantity"] * ja["avg_price"] + quantidade * preco) / total
            ja["quantity"] = total
            ja["target_pct"] = meta if meta is not None else ja["target_pct"]
        else:
            juntas[ticker] = {"ticker": ticker, "quantity": quantidade, "avg_price": preco, "target_pct": meta}
    if sum(p["target_pct"] or 0 for p in juntas.values()) > 100.5:
        raise ErroUsuario("A soma das metas passa de 100%. Ajuste os percentuais.")
    return list(juntas.values())


def _proventos(ticker: str) -> Dict:
    try:
        return market_data.dividendos(ticker)
    except Exception as e:  # um ativo sem dado não pode derrubar a carteira inteira
        logger.info("[Carteira] Dividendos de %s indisponíveis: %s", ticker, type(e).__name__)
        return {}


def _ajuste_pendente(desdobramentos: List[Dict], salva_em: Optional[str]) -> Optional[Dict]:
    """
    Grupamento, desdobramento ou bonificação depois da última edição da posição: a quantidade e o preço médio
    guardados ficaram velhos, e o resultado calculado com eles estaria errado.
    """
    novos = [d for d in desdobramentos if salva_em and d["data"] > salva_em[:10]]
    return {"data": novos[-1]["data"], "fator": math.prod(d["fator"] for d in novos)} if novos else None


def _pct(parte: float, todo: float) -> float:
    return round(parte / todo * 100, 2) if todo else 0.0


def _agrupar(itens: List[Dict], campo: str, total: float) -> List[Dict]:
    grupos: Dict[str, float] = {}
    for i in itens:
        grupos[i[campo]] = grupos.get(i[campo], 0) + i["valor"]
    ordem = sorted(grupos.items(), key=lambda g: -g[1])
    return [{"nome": nome, "valor": round(valor, 2), "pct": _pct(valor, total)} for nome, valor in ordem]


def resumo(posicoes: List[Dict]) -> Dict[str, Any]:
    """
    Retrato da carteira agora. Ativos sem cotação aparecem na lista, mas ficam fora de TODOS os totais (do
    valor e do custo): contar só o custo deles criaria um prejuízo que não existe.
    """
    tickers = [p["ticker"] for p in posicoes]
    infos = market_data.informacoes_de_varios(tickers) if tickers else {}
    cotacoes = market_data.cotacoes(tickers) if tickers else {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        proventos = dict(zip(tickers, pool.map(_proventos, tickers)))

    itens = []
    for p in posicoes:
        t, info, cotacao = p["ticker"], infos.get(p["ticker"]) or {}, cotacoes.get(p["ticker"])
        custo, tipo = p["quantity"] * p["avg_price"], tipo_do_ativo(t, info)
        setor = SETORES.get(info.get("sector"), info.get("sector")) or ("Vários setores" if tipo == "ETFs" else "Sem setor")
        item = {
            "ticker": t, "nome": info.get("longName") or info.get("shortName") or t, "tipo": tipo, "setor": setor,
            "quantidade": p["quantity"], "preco_medio": round(p["avg_price"], 4), "meta": p["target_pct"],
            "custo": round(custo, 2), "preco": None, "valor": None,
            "ajuste": _ajuste_pendente(proventos[t].get("desdobramentos", []), p.get("updated_at")),
        }
        if cotacao:
            valor = p["quantity"] * cotacao["preco"]
            anterior = cotacao["anterior"]
            por_acao = proventos[t].get("por_acao_12m")
            item.update({
                "preco": cotacao["preco"], "valor": valor, "variacao_dia": cotacao["variacao"],
                "ganho_dia": p["quantity"] * (cotacao["preco"] - anterior) if anterior else 0.0,
                "lucro": valor - custo, "lucro_pct": _pct(valor - custo, custo) if custo else None,
                "dividendos_12m": p["quantity"] * por_acao if por_acao is not None else None,
                "yield_sobre_custo": _pct(por_acao, p["avg_price"]) if por_acao is not None and p["avg_price"] else None,
            })
        itens.append(item)

    com_preco = [i for i in itens if i["valor"] is not None]
    total = sum(i["valor"] for i in com_preco)
    custo = sum(i["custo"] for i in com_preco)
    ganho_dia = sum(i["ganho_dia"] for i in com_preco)
    for i in com_preco:
        i["peso"] = _pct(i["valor"], total)
    pesos = [i["valor"] / total for i in com_preco] if total else []
    soma_quadrados = sum(w * w for w in pesos)
    maiores = sorted(com_preco, key=lambda i: -i["valor"])
    retorno = {
        "posicoes": sorted(itens, key=lambda i: -(i["valor"] or 0)),
        "totais": {
            "valor": round(total, 2), "custo": round(custo, 2), "lucro": round(total - custo, 2),
            "lucro_pct": _pct(total - custo, custo),
            "ganho_dia": round(ganho_dia, 2), "variacao_dia": _pct(ganho_dia, total - ganho_dia),
            "dividendos_12m": round(sum(i["dividendos_12m"] or 0 for i in com_preco), 2),
            "dividendos_pct": _pct(sum(i["dividendos_12m"] or 0 for i in com_preco), total),
        },
        "por_tipo": _agrupar(com_preco, "tipo", total),
        "por_setor": _agrupar(com_preco, "setor", total),
        "concentracao": {
            "maior": {"ticker": maiores[0]["ticker"], "pct": maiores[0]["peso"]} if maiores else None,
            "tres_maiores_pct": _pct(sum(i["valor"] for i in maiores[:3]), total),
            # Quantos ativos de peso igual dariam a mesma concentração (inverso do índice Herfindahl).
            "ativos_efetivos": round(1 / soma_quadrados, 1) if soma_quadrados else 0,
        },
        "sem_cotacao": [i["ticker"] for i in itens if i["valor"] is None],
        "soma_metas": round(sum(p["target_pct"] or 0 for p in posicoes), 2),
        "pregao": max((c["data"] for c in cotacoes.values()), default=None),
    }
    for i in com_preco:
        for campo in ("valor", "ganho_dia", "lucro", "dividendos_12m"):
            i[campo] = round(i[campo], 2) if i.get(campo) is not None else None
    return retorno


def risco(posicoes: List[Dict]) -> Dict[str, Any]:
    """
    Risco da carteira com as quantidades de hoje, nos últimos 12 meses, comparado ao Ibovespa. Recebe as
    posições já calculadas por resumo(). Ativo com menos de 6 meses de pregão fica de fora e é informado.
    """
    com_preco = [p for p in posicoes if p["valor"]]

    def fechamentos(ticker: str) -> Optional[pd.Series]:
        try:
            serie = market_data.historico(ticker, "2y")["Close"].copy()  # não mexer no que está em cache
        except Exception as e:
            logger.info("[Carteira] Histórico de %s indisponível: %s", ticker, type(e).__name__)
            return None
        serie.index = serie.index.strftime("%Y-%m-%d")
        return serie if len(serie) >= 126 else None

    tickers = [p["ticker"] for p in com_preco]
    with ThreadPoolExecutor(max_workers=6) as pool:
        series = dict(zip(tickers + ["^BVSP"], pool.map(fechamentos, tickers + ["^BVSP"])))
    ibov = series.pop("^BVSP")
    series = {t: s for t, s in series.items() if s is not None}
    if ibov is None or not series:
        return {}

    precos = pd.DataFrame(series).reindex(ibov.index).ffill().iloc[-253:].dropna()
    if len(precos) < 60:
        return {}
    quantidades = pd.Series({p["ticker"]: p["quantidade"] for p in com_preco})[precos.columns]
    valor = (precos * quantidades).sum(axis=1)
    ibov = ibov.reindex(precos.index)
    diario, diario_ibov = valor.pct_change().dropna(), ibov.pct_change().dropna()
    ano = 252 ** 0.5 * 100

    # Correlação só entre posições relevantes: duas de 0,5% andarem juntas não muda nada.
    relevantes = [p["ticker"] for p in com_preco if p["peso"] >= 3 and p["ticker"] in precos.columns]
    par = None
    if len(relevantes) >= 2:
        matriz = precos[relevantes].pct_change().corr()
        pares = [(a, b, float(matriz.loc[a, b])) for i, a in enumerate(relevantes) for b in relevantes[i + 1:]]
        par = max((x for x in pares if x[2] == x[2]), key=lambda x: x[2], default=None)
    return {
        "retorno_12m": round(float(valor.iloc[-1] / valor.iloc[0] - 1) * 100, 1),
        "ibov_12m": round(float(ibov.iloc[-1] / ibov.iloc[0] - 1) * 100, 1),
        "volatilidade": round(float(diario.std()) * ano, 1),
        "ibov_volatilidade": round(float(diario_ibov.std()) * ano, 1),
        "beta": round(float(diario.cov(diario_ibov) / diario_ibov.var()), 2),
        "maior_queda": round(abs(float((valor / valor.cummax() - 1).min())) * 100, 1),
        "pior_dia": round(abs(float(diario.min())) * 100, 1),
        "par": [par[0], par[1], round(par[2], 2)] if par else None,
        "pregoes": len(precos),
        "fora_da_conta": [t for t in tickers if t not in precos.columns],
        # Base 100, um ponto por semana: gráfico da carteira contra o Ibovespa.
        "serie": [{"data": d, "carteira": round(float(valor[d] / valor.iloc[0]) * 100, 1), "ibov": round(float(ibov[d] / ibov.iloc[0]) * 100, 1)}
                  for d in list(precos.index[::5]) + ([precos.index[-1]] if (len(precos) - 1) % 5 else [])],
    }


def dividir_aporte(posicoes: List[Dict], aporte: float) -> Dict[str, Any]:
    """
    Divide um aporte entre os ativos para chegar o mais perto possível das metas que a própria pessoa
    definiu, só comprando (vender para rebalancear costuma gerar imposto).

    Minimiza a soma dos quadrados dos desvios em relação à meta: cada ativo recebe max(0, falta - corte),
    com o corte escolhido para a soma dar o valor do aporte. Depois arredonda para quantidades inteiras.
    """
    if not 0 < aporte <= 1e9:
        raise ErroUsuario("Informe um valor de aporte maior que zero.")
    metas = {p["ticker"]: p["target_pct"] for p in posicoes if p["target_pct"]}
    if not metas:
        raise ErroUsuario("Defina a meta (%) de cada ativo para dividir o aporte.")
    if abs(sum(metas.values()) - 100) > 0.5:
        raise ErroUsuario(f"As metas somam {sum(metas.values()):.1f}%. Ajuste para que somem 100%.".replace(".", ",", 1))

    cotacoes = market_data.cotacoes([p["ticker"] for p in posicoes])
    sem_preco = [p["ticker"] for p in posicoes if p["ticker"] not in cotacoes]
    if sem_preco:
        raise ErroUsuario(f"Sem cotação agora para: {', '.join(sem_preco)}. Tente de novo mais tarde ou retire o ativo.", 503)

    precos = {t: c["preco"] for t, c in cotacoes.items()}
    valores = {p["ticker"]: p["quantity"] * precos[p["ticker"]] for p in posicoes}
    antes = sum(valores.values())
    depois = antes + aporte
    falta = {t: (metas.get(t, 0) / 100) * depois - v for t, v in valores.items()}

    ordenadas = sorted(falta.values(), reverse=True)
    acumulado, corte = 0.0, 0.0
    for n, f in enumerate(ordenadas, start=1):
        acumulado += f
        corte = (acumulado - aporte) / n
        if n == len(ordenadas) or ordenadas[n] <= corte:
            break
    compras = {t: math.floor(max(0.0, f - corte) / precos[t] + 1e-9) for t, f in falta.items()}

    # O troco do arredondamento compra mais uma unidade do que estiver mais longe da meta e couber.
    sobra = aporte - sum(q * precos[t] for t, q in compras.items())
    while True:
        cabem = [t for t in metas if precos[t] <= sobra + 1e-9 and falta[t] - compras[t] * precos[t] > 0]
        if not cabem:
            break
        t = max(cabem, key=lambda t: falta[t] - compras[t] * precos[t])
        compras[t] += 1
        sobra -= precos[t]

    novo_total = depois - sobra
    return {
        "aporte": round(aporte, 2),
        "sobra": round(sobra, 2),
        "itens": sorted(({
            "ticker": t, "quantidade": compras[t], "preco": precos[t], "valor": round(compras[t] * precos[t], 2),
            "meta": metas.get(t, 0), "peso_antes": _pct(valores[t], antes),
            "peso_depois": _pct(valores[t] + compras[t] * precos[t], novo_total),
        } for t in valores), key=lambda i: -i["valor"]),
    }


def dados_de_preco_justo(ticker: str) -> Dict[str, Any]:
    """
    Números para as contas de Graham e de Bazin. A conta é feita na tela, onde a pessoa muda as premissas
    e vê o efeito na hora.
    """
    info = market_data.informacoes(ticker)
    tipo = tipo_do_ativo(ticker, info)
    if tipo in ("ETFs", "Exterior"):
        raise ErroUsuario("Preço justo vale para ações, FIIs e BDRs da B3.")
    cotacao = market_data.cotacoes([ticker]).get(ticker, {})
    preco = cotacao.get("preco") or numero(info.get("currentPrice"))
    if not preco:
        raise ErroUsuario(f"Sem cotação de {ticker} agora. Tente de novo em alguns minutos.", 503)
    lucro, patrimonio = numero(info.get("trailingEps")), numero(info.get("bookValue"))
    proventos = market_data.dividendos(ticker)

    avisos = []
    if tipo == "FIIs":
        avisos.append("Fundos imobiliários são avaliados pela renda: a fórmula de Graham foi feita para empresas e não se aplica.")
    elif tipo == "BDRs":
        avisos.append("BDRs seguem o câmbio e o padrão contábil de fora: use o resultado com cautela redobrada.")
    elif market_data.e_unit(ticker, info):
        avisos.append("Este código é uma unit (um pacote de ações). Confira lucro e patrimônio por unit no último balanço.")
    if tipo != "FIIs" and (lucro is None or lucro <= 0):
        avisos.append("Sem lucro nos últimos 12 meses (ou sem o dado): a fórmula de Graham não se aplica.")
    if proventos["por_acao_12m"] == 0:
        avisos.append("Não houve dividendos nos últimos 12 meses: o método de Bazin fica sem base.")
    elif proventos["media_anual_5a"] and proventos["por_acao_12m"] > 1.5 * proventos["media_anual_5a"]:
        avisos.append("Os dividendos dos últimos 12 meses estão bem acima da média de 5 anos e podem não se repetir.")
    if info.get("financialCurrency") and info.get("financialCurrency") != info.get("currency"):
        avisos.append("A empresa publica o balanço em outra moeda: confira lucro e patrimônio por ação em reais.")
    return {
        "ticker": ticker, "nome": info.get("longName") or info.get("shortName") or ticker, "tipo": tipo,
        "setor": SETORES.get(info.get("sector"), info.get("sector")) or "—",
        "preco": round(preco, 2), "variacao_dia": cotacao.get("variacao"),
        "lucro_por_acao": round(lucro, 4) if lucro is not None else None,
        "patrimonio_por_acao": round(patrimonio, 4) if patrimonio is not None else None,
        "dividendos_12m": proventos["por_acao_12m"], "dividendos_media_5a": proventos["media_anual_5a"],
        "anos_de_dividendos": proventos["anos_considerados"],
        "aceita_graham": tipo != "FIIs", "avisos": avisos,
    }
