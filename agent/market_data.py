"""
market_data.py
Dados de mercado (Yahoo Finance e Banco Central) com cache em memória.

Por que cache: o Yahoo limita quem faz muitas consultas, principalmente a partir de servidores na nuvem.
Com cache, mil pessoas abrindo PETR4 custam uma consulta. E se a fonte falhar, devolvemos o último
valor bom em vez de um erro.

Quando a fonte TRAVA (não responde nem recusa), o perigo é outro: cada pedido esperando ocupa uma vaga do
servidor, e em segundos nem a página inicial abre. Por isso nada aqui espera sem limite: a conexão tem prazo
curto, um disjuntor para de insistir depois de falhas seguidas e quem tem um valor antigo não fica na fila.
"""
import copy
import logging
import math
import re
import threading
import time
import warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
import yfinance as yf
from curl_cffi import requests as curl
from yfinance.data import YfData

from erros import ErroUsuario, NaoEncontrado

logger = logging.getLogger(__name__)
# O yfinance registra como erro cada código inexistente que alguém digita.
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

MINUTO, HORA = 60, 3600
FUSO_B3 = ZoneInfo("America/Sao_Paulo")


# ══════════════════════════════════════════════════════════════════════════════
# CACHE
# ══════════════════════════════════════════════════════════════════════════════

class Cache:
    """Guarda resultados por um tempo. Pedidos simultâneos da mesma chave esperam uma única consulta."""

    ESPERA_COM_ANTIGO, ESPERA_SEM_ANTIGO = 2, 15    # segundos na fila de quem já está consultando
    PAUSA_APOS_ERRO, PAUSA_SE_NAO_EXISTE = 30, 2 * MINUTO

    def __init__(self, maximo: int = 1500):
        self._itens: Dict[str, tuple] = {}
        self._falhas: Dict[str, tuple] = {}  # chave -> (não tentar antes de, erro)
        self._travas: Dict[str, threading.Lock] = {}
        self._guarda = threading.Lock()
        self._maximo = maximo

    def ver(self, chave: str, validade: float) -> Any:
        item = self._itens.get(chave)
        return item[1] if item and time.monotonic() - item[0] < validade else None

    def guardar(self, chave: str, valor: Any) -> None:
        with self._guarda:
            if len(self._itens) >= self._maximo and chave not in self._itens:
                for antiga in sorted(self._itens, key=lambda k: self._itens[k][0])[: self._maximo // 10]:
                    self._itens.pop(antiga, None)
                    self._travas.pop(antiga, None)
            self._itens[chave] = (time.monotonic(), valor)

    def obter(self, chave: str, validade: float, buscar: Callable[[], Any]) -> Any:
        valor = self.ver(chave, validade)
        if valor is not None:
            return valor
        with self._guarda:
            trava = self._travas.setdefault(chave, threading.Lock())
        if not trava.acquire(timeout=self.ESPERA_COM_ANTIGO if chave in self._itens else self.ESPERA_SEM_ANTIGO):
            return self._antigo_ou(chave, _sem_resposta())
        try:
            valor = self.ver(chave, validade)
            if valor is not None:
                return valor
            ate, erro = self._falhas.get(chave, (0, None))
            if time.monotonic() < ate:
                return self._antigo_ou(chave, erro)
            try:
                valor = buscar()
            except NaoEncontrado as e:
                self._lembrar_falha(chave, e, self.PAUSA_SE_NAO_EXISTE)
                return self._antigo_ou(chave, e)  # existia há pouco? É um soluço da fonte, e não um código errado
            except Exception as e:
                logger.warning("[Mercado] Falha em %s: %s: %s", chave, type(e).__name__, str(e)[:200])
                self._lembrar_falha(chave, _sem_resposta(), self.PAUSA_APOS_ERRO)
                return self._antigo_ou(chave, _sem_resposta())
            self._falhas.pop(chave, None)
            self.guardar(chave, valor)
            return valor
        finally:
            trava.release()

    def _lembrar_falha(self, chave: str, erro: ErroUsuario, pausa: float) -> None:
        with self._guarda:
            if len(self._falhas) >= self._maximo:  # alguém testando milhares de códigos que não existem
                self._falhas.clear()
                self._travas = {k: t for k, t in self._travas.items() if k in self._itens}
            # Uma cópia: o erro original aponta para tudo o que estava na memória quando ele aconteceu.
            self._falhas[chave] = (time.monotonic() + pausa, copy.copy(erro))

    def _antigo_ou(self, chave: str, erro: ErroUsuario) -> Any:
        antigo = self._itens.get(chave)
        if antigo:
            return antigo[1]
        raise copy.copy(erro)


def _sem_resposta() -> ErroUsuario:
    return ErroUsuario("A fonte de dados de mercado não respondeu. Tente de novo em alguns minutos.", 503)


cache = Cache()


# ══════════════════════════════════════════════════════════════════════════════
# CONEXÃO COM O YAHOO
# ══════════════════════════════════════════════════════════════════════════════

class Disjuntor:
    """Depois de falhas de conexão seguidas, para de consultar a fonte e, de tempos em tempos, testa com UM pedido."""

    FALHAS, PAUSA = 3, 30

    def __init__(self):
        self._trava, self._seguidas, self._testar_em = threading.Lock(), 0, 0.0

    def liberado(self) -> bool:
        with self._trava:
            if self._seguidas < self.FALHAS:
                return True
            if time.monotonic() < self._testar_em:
                return False
            self._testar_em = time.monotonic() + self.PAUSA
            return True

    def registrar(self, respondeu: bool) -> None:
        with self._trava:
            if not respondeu:
                self._testar_em = time.monotonic() + self.PAUSA
            self._seguidas = 0 if respondeu else self._seguidas + 1
            if self._seguidas == self.FALHAS:
                logger.error("[Mercado] O Yahoo não responde: pausa de %s s, usando os últimos valores.", self.PAUSA)


disjuntor = Disjuntor()
_rede = threading.local()  # .erro: a última falha de conexão desta consulta (o yfinance às vezes a esconde)


class _SessaoDoYahoo(curl.Session):
    """
    Conexão usada pelo yfinance. Sozinho, ele espera até 30 s por resposta e faz de 2 a 7 pedidos por consulta,
    todos atrás de uma trava única: com o Yahoo travado, uma pessoa prendia todas as outras por minutos.
    """

    def request(self, method, url, **opcoes):
        if not disjuntor.liberado():
            _rede.erro = curl.exceptions.ConnectionError("Yahoo em pausa depois de falhas seguidas")
            raise _rede.erro
        try:
            resposta = super().request(method, url, **{**opcoes, "timeout": (2, 10)})  # conectar, responder
        except curl.exceptions.RequestException as e:
            _rede.erro = e
            disjuntor.registrar(False)
            raise
        if resposta.status_code == 429 or resposta.status_code >= 500:
            _rede.erro = curl.exceptions.ConnectionError(f"Yahoo respondeu {resposta.status_code}")
        # 429 é "vocês estão pedindo demais": insistir piora. Já um 500 pode ser defeito de um ativo só.
        disjuntor.registrar(resposta.status_code != 429)
        return resposta


_SESSAO = _SessaoDoYahoo(impersonate="chrome")


def _yahoo(codigo: str) -> yf.Ticker:
    _rede.erro = None
    return yf.Ticker(codigo, session=_SESSAO)


# ══════════════════════════════════════════════════════════════════════════════
# CÓDIGOS
# ══════════════════════════════════════════════════════════════════════════════

_B3 = re.compile(r"^[A-Z][A-Z0-9]{3}[0-9]{1,2}$")
_OUTROS = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")


def normalizar_ticker(texto: str, somente_b3: bool = False) -> str:
    """PETR4, petr4, PETR4.SA e PETR4F (fracionário) viram PETR4. Lança ErroUsuario se não for um código."""
    t = (texto or "").strip().upper().removesuffix(".SA")
    if _B3.match(t.removesuffix("F")):
        return t.removesuffix("F")
    if _OUTROS.match(t) and not somente_b3:
        return t
    raise ErroUsuario("Código inválido. Use o código da B3, como PETR4, VALE3 ou HGLG11.")


def normalizar_lista(texto: str, minimo: int, maximo: int) -> List[str]:
    codigos = list(dict.fromkeys(normalizar_ticker(p, somente_b3=True) for p in texto[:300].split(",") if p.strip()))
    if not minimo <= len(codigos) <= maximo:
        quantos = f"{minimo}" if minimo == maximo else f"de {minimo} a {maximo}"
        raise ErroUsuario(f"Informe {quantos} códigos diferentes, separados por vírgula (ex.: PETR4, VALE3).")
    return codigos


def _candidatos(ticker: str) -> List[str]:
    if ticker.startswith("^"):  # índices, como ^BVSP
        return [ticker]
    return [f"{ticker}.SA"] if _B3.match(ticker) else [f"{ticker}.SA", ticker]


def numero(valor: Any) -> Optional[float]:
    """Número finito ou None. O Yahoo devolve None, NaN, Infinity e até o texto 'Infinity'."""
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


# ══════════════════════════════════════════════════════════════════════════════
# YAHOO FINANCE
# ══════════════════════════════════════════════════════════════════════════════

def historico(ticker: str, periodo: str = "2y", ajustado: bool = True) -> pd.DataFrame:
    """
    Pregões diários (Open, High, Low, Close, Volume, Dividends), sem linhas vazias.
    `ajustado` desconta dividendos dos preços antigos (certo para rentabilidade); sem ajuste, mostra o
    preço que de fato foi negociado.
    """
    def buscar():
        ultimo_erro = None
        for codigo in _candidatos(ticker):
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    h = _yahoo(codigo).history(period=periodo, interval="1d", auto_adjust=ajustado)
                if (h is None or h.empty) and _rede.erro:  # tabela vazia por falta de conexão, e não de dados
                    raise _rede.erro
            except Exception as e:
                ultimo_erro = e
                continue
            if h is not None and not h.empty:
                validas = h["Close"] > 0  # falso também para NaN
                sem_preco = h[~validas]
                h = h[validas].copy()
                if not h.empty and "Dividends" in h:
                    # O pregão mais recente às vezes vem sem fechamento: o provento dele não pode sumir junto.
                    h.iloc[-1, h.columns.get_loc("Dividends")] += sem_preco["Dividends"][sem_preco.index > h.index[-1]].sum()
                # O Yahoo às vezes manda abertura, máxima ou mínima zerada: usa o fechamento no lugar.
                for coluna in ("Open", "High", "Low"):
                    h[coluna] = h[coluna].where(h[coluna] > 0, h["Close"])
                h["Volume"] = h["Volume"].fillna(0)
                if not h.empty:
                    return h
        if ultimo_erro:
            raise ultimo_erro
        raise NaoEncontrado(f"Não encontramos dados de {ticker}. Confira o código (ex.: PETR4, VALE3, ITUB4).")

    return cache.obter(f"hist:{ticker}:{periodo}:{ajustado}", 15 * MINUTO, buscar)


# Units são pacotes de ações da mesma empresa: unit -> (ação de referência, quantas ações há no pacote).
_UNITS = {
    "TAEE11": ("TAEE4", 3), "KLBN11": ("KLBN4", 5), "SANB11": ("SANB4", 2), "BPAC11": ("BPAC5", 3),
    "SAPR11": ("SAPR4", 5), "ENGI11": ("ENGI4", 5), "ALUP11": ("ALUP4", 3), "BRBI11": ("BRBI11", 3),
}

SETORES = {
    "Energy": "Energia", "Financial Services": "Financeiro", "Basic Materials": "Materiais básicos",
    "Consumer Cyclical": "Consumo cíclico", "Consumer Defensive": "Consumo não cíclico", "Healthcare": "Saúde",
    "Industrials": "Indústria", "Technology": "Tecnologia", "Communication Services": "Comunicações",
    "Utilities": "Energia elétrica e saneamento", "Real Estate": "Imobiliário",
}


def informacoes(ticker: str) -> Dict[str, Any]:
    """Cadastro e fundamentos da empresa, já com os valores por ação na mesma base do preço."""
    return cache.obter(f"ajustado:{ticker}", 6 * HORA, lambda: _ajustar_por_acao(ticker, _informacoes_do_yahoo(ticker)))


def _ajustar_por_acao(ticker: str, dados: Dict[str, Any]) -> Dict[str, Any]:
    """
    Corrige trocas de base do Yahoo em empresas com units, conferidas contra os balanços:
      - na unit, o lucro vem POR AÇÃO, mas o preço é do pacote (BPAC11 aparecia com P/L 88; o certo é ~11),
        e o valor de mercado multiplica o preço do pacote pelo número de ações;
      - em várias ações dessas empresas, o patrimônio vem POR UNIT (SAPR4 aparecia com P/VP 0,16).
    """
    d = dict(dados)
    preco = numero(d.get("currentPrice")) or numero(d.get("regularMarketPrice"))
    acoes, por_pacote = numero(d.get("impliedSharesOutstanding")) or numero(d.get("sharesOutstanding")), 1
    if ticker in _UNITS:
        referencia, por_pacote = _UNITS[ticker]
        acao = dados if referencia == ticker else _informacoes_do_yahoo(referencia)
        lucro = numero(acao.get("trailingEps"))
        d["trailingEps"] = round(lucro * por_pacote, 4) if lucro is not None else None
        for campo in ("marketCap", "enterpriseValue", "enterpriseToEbitda"):
            d[campo] = acao.get(campo)
        acoes = numero(acao.get("impliedSharesOutstanding"))
    elif e_unit(ticker, dados):
        d["trailingEps"] = None  # composição desconhecida: melhor não mostrar do que mostrar errado
    else:
        unit = next((u for u in _UNITS if u[:4] == ticker[:4]), None)
        if unit:
            patrimonio, da_unit = numero(d.get("bookValue")), numero(_informacoes_do_yahoo(unit).get("bookValue"))
            if patrimonio and da_unit and abs(patrimonio / da_unit - 1) < 0.02:
                d["bookValue"] = round(patrimonio / _UNITS[unit][1], 4)
    lucro, patrimonio = numero(d.get("trailingEps")), numero(d.get("bookValue"))
    d["trailingPE"] = preco / lucro if preco and lucro and lucro > 0 else None
    d["priceToBook"] = preco / patrimonio if preco and patrimonio and patrimonio > 0 else None
    # Todas as classes de ação (ON + PN): com só uma delas, o patrimônio da Petrobras saía pela metade.
    d["patrimonioLiquido"] = patrimonio / por_pacote * acoes if patrimonio and acoes else None
    return d


def e_unit(ticker: str, info: Dict[str, Any]) -> bool:
    return tipo_do_ativo(ticker, info) == "Ações" and ticker.endswith("11")


def tipo_do_ativo(ticker: str, info: Optional[Dict[str, Any]]) -> str:
    """Ações, FIIs, ETFs, BDRs ou Exterior. O final 11 serve a FII, ETF e unit: quem separa é o cadastro."""
    if not _B3.match(ticker):
        return "Exterior"
    if re.search(r"3[1-9]$", ticker):
        return "BDRs"
    if not ticker.endswith("11"):
        return "Ações"
    info = info or {}
    if str(info.get("industry") or "").startswith("REIT"):
        return "FIIs"
    return "Ações" if info.get("sector") else "ETFs"


def _informacoes_do_yahoo(ticker: str) -> Dict[str, Any]:
    def buscar():
        ultimo_erro = None
        for codigo in _candidatos(ticker):
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    dados = _yahoo(codigo).info or {}
            except Exception as e:
                ultimo_erro = e
                continue
            if dados.get("longName") or dados.get("shortName"):
                return dados
        if ultimo_erro and "404" not in str(ultimo_erro):
            raise ultimo_erro
        raise NaoEncontrado(f"Não encontramos {ticker}. Confira o código (ex.: PETR4, VALE3, ITUB4).")

    return cache.obter(f"info:{ticker}", 6 * HORA, buscar)


def informacoes_de_varios(tickers: List[str]) -> Dict[str, Optional[Dict]]:
    """Busca em paralelo; quem falhar vem como None em vez de derrubar o grupo."""
    def uma(t):
        try:
            return informacoes(t)
        except ErroUsuario:
            return None
    with ThreadPoolExecutor(max_workers=6) as pool:
        return dict(zip(tickers, pool.map(uma, tickers)))


def cotacoes(tickers: List[str]) -> Dict[str, Dict]:
    """
    Último preço e variação do dia: {"PETR4": {"preco", "anterior", "variacao", "volume", "data"}}.
    Códigos sem cotação ficam de fora. Os dados têm atraso de cerca de 15 minutos.
    """
    prontas = {t: c for t in tickers if (c := cache.ver(f"cot:{t}", 5 * MINUTO))}
    faltam = [t for t in dict.fromkeys(tickers) if t not in prontas]
    ao_vivo = _cotacoes_ao_vivo(faltam) if faltam else {}
    sem_resposta = [t for t in faltam if t not in ao_vivo]
    tabela = _tabela_da_semana(sem_resposta) if sem_resposta else None
    for t in sem_resposta:
        # De madrugada o Yahoo retira o último pregão da tabela por algumas horas, enquanto consolida os dados.
        # Por isso vale a mais recente entre a tabela, a ficha da empresa e a última que já tínhamos.
        opcoes = [_cotacao_da_tabela(tabela, t), _cotacao_da_ficha(cache.ver(f"info:{t}", 24 * HORA)), cache.ver(f"cot:{t}", 24 * HORA)]
        if cotacao := max((c for c in opcoes if c), key=lambda c: c["data"], default=None):
            ao_vivo[t] = cotacao
    for t, cotacao in ao_vivo.items():
        cache.guardar(f"cot:{t}", cotacao)
    return {**prontas, **ao_vivo}


def _cotacoes_ao_vivo(tickers: List[str]) -> Dict[str, Dict]:
    """
    Cotação de até 100 códigos por chamada. É mais rápida que a tabela diária (que faz uma chamada por código)
    e não perde o último pregão de madrugada. Usa uma parte interna do yfinance: se ela mudar numa versão nova,
    a tabela diária assume.
    """
    achadas = {}
    try:
        for i in range(0, len(tickers), 100):
            codigos = ",".join(f"{t}.SA" for t in tickers[i:i + 100])
            resposta = YfData(session=_SESSAO).get_raw_json(
                "https://query1.finance.yahoo.com/v7/finance/quote", params={"symbols": codigos, "formatted": "false"})
            for ficha in resposta["quoteResponse"]["result"]:
                if cotacao := _cotacao_da_ficha(ficha):
                    achadas[ficha["symbol"].removesuffix(".SA")] = cotacao
    except Exception as e:
        logger.warning("[Mercado] Cotação ao vivo indisponível (%s): usando a tabela diária.", type(e).__name__)
    return achadas


def _tabela_da_semana(tickers: List[str]):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return yf.download([f"{t}.SA" for t in tickers], period="7d", interval="1d", group_by="ticker",
                               auto_adjust=False, progress=False, threads=True, session=_SESSAO)
    except Exception as e:
        logger.error("[Mercado] Falha ao baixar cotações: %s", type(e).__name__)
        return None


def _cotacao_da_tabela(tabela, ticker: str) -> Optional[Dict]:
    try:
        dados = tabela[f"{ticker}.SA"].dropna(subset=["Close"])
    except (KeyError, TypeError):
        return None
    if dados.empty:
        return None
    preco = numero(dados["Close"].iloc[-1])
    if not preco:
        return None
    # No dia em que a ação fica "ex", a B3 desconta o provento do fechamento anterior. O "Adj Close" já faz
    # isso; com o preço cheio, o pagamento de um dividendo pareceria uma queda (e dispararia alertas falsos).
    ajustado = [numero(x) for x in dados["Adj Close"].iloc[-2:]] if "Adj Close" in dados else []
    variacao = ajustado[1] / ajustado[0] - 1 if len(ajustado) == 2 and all(ajustado) else None
    return {
        "preco": round(preco, 2),
        "anterior": round(preco / (1 + variacao), 4) if variacao is not None else None,
        "variacao": round(variacao * 100, 2) if variacao is not None else None,
        "volume": int(numero(dados["Volume"].iloc[-1]) or 0),
        "data": dados.index[-1].strftime("%Y-%m-%d"),
    }


def _cotacao_da_ficha(ficha: Optional[Dict]) -> Optional[Dict]:
    """Lê a cotação de uma ficha do Yahoo. Sem negócio há mais de um mês, o preço não vale como atual."""
    info = ficha or {}
    preco, quando = numero(info.get("regularMarketPrice")), numero(info.get("regularMarketTime"))
    if not preco or not quando or quando < time.time() - 30 * 24 * HORA:
        return None
    variacao = numero(info.get("regularMarketChangePercent"))
    return {
        "preco": round(preco, 2),
        "anterior": round(preco / (1 + variacao / 100), 4) if variacao is not None else None,
        "variacao": round(variacao, 2) if variacao is not None else None,
        "volume": int(numero(info.get("regularMarketVolume")) or 0),
        "data": datetime.fromtimestamp(quando, FUSO_B3).strftime("%Y-%m-%d"),
    }


def dividendos(ticker: str) -> Dict[str, Any]:
    """
    Dividendos e JCP por ação, somados do histórico de pagamentos: últimos 12 meses e média de 5 anos. Traz
    também os desdobramentos, grupamentos e bonificações do período (fator 0,1 = cada 10 ações viraram 1).
    O campo dividendYield do Yahoo não serve: a unidade já mudou de fração para porcentagem e, em
    alguns bancos, o valor vem errado.
    """
    return cache.obter(f"div:{ticker}", 12 * HORA, lambda: _somar_dividendos(ticker))


def _somar_dividendos(ticker: str) -> Dict[str, Any]:
    h = historico(ticker, "5y", ajustado=False)
    preco = numero(h["Close"].iloc[-1]) or 0
    pagos = h["Dividends"] if "Dividends" in h else pd.Series(dtype=float)
    fim = h.index[-1]
    doze_meses = float(pagos[pagos.index > fim - pd.DateOffset(years=1)].sum())
    anos = min(5.0, max(1.0, (fim - h.index[0]).days / 365.25))
    fatores = h["Stock Splits"] if "Stock Splits" in h else pd.Series(dtype=float)
    return {
        "por_acao_12m": round(doze_meses, 4),
        "yield_12m": round(doze_meses / preco * 100, 2) if preco else None,
        "media_anual_5a": round(float(pagos.sum()) / anos, 4),
        "anos_considerados": round(anos, 1),
        "desdobramentos": [{"data": d.strftime("%Y-%m-%d"), "fator": float(f)} for d, f in fatores.items() if f > 0 and f != 1],
    }


def noticias(ticker: str, limite: int = 8) -> List[Dict]:
    def buscar():
        itens = []
        for codigo in _candidatos(ticker)[:1]:
            for item in _yahoo(codigo).news or []:
                c = item.get("content") if isinstance(item.get("content"), dict) else item
                link = (c.get("canonicalUrl") or {}).get("url") if isinstance(c.get("canonicalUrl"), dict) else c.get("link")
                titulo = str(c.get("title") or "").strip()
                if titulo:
                    fonte = c.get("provider")
                    itens.append({
                        "titulo": titulo[:300],
                        "data": str(c.get("pubDate") or ""),
                        # Só http(s): um link "javascript:" executaria código na página
                        "url": link if isinstance(link, str) and re.match(r"^https?://", link) else None,
                        "fonte": str(fonte.get("displayName") if isinstance(fonte, dict) else c.get("publisher") or "Yahoo Finance"),
                    })
        return itens

    try:
        return cache.obter(f"news:{ticker}", 30 * MINUTO, buscar)[:limite]
    except ErroUsuario:
        return []  # notícia é complemento: a falta dela não derruba a tela


# ══════════════════════════════════════════════════════════════════════════════
# ALTAS E QUEDAS DO DIA
# ══════════════════════════════════════════════════════════════════════════════

# Ações entre as mais negociadas da B3. Um código que deixe de existir é simplesmente ignorado.
MAIS_NEGOCIADAS = {
    "PETR4": "Petrobras", "PETR3": "Petrobras", "VALE3": "Vale", "ITUB4": "Itaú Unibanco", "BBDC4": "Bradesco",
    "BBAS3": "Banco do Brasil", "SANB11": "Santander Brasil", "ITSA4": "Itaúsa", "B3SA3": "B3", "BPAC11": "BTG Pactual",
    "BBSE3": "BB Seguridade", "CXSE3": "Caixa Seguridade", "ABEV3": "Ambev", "WEGE3": "WEG", "SUZB3": "Suzano",
    "KLBN11": "Klabin", "GGBR4": "Gerdau", "GOAU4": "Metalúrgica Gerdau", "CSNA3": "CSN", "USIM5": "Usiminas",
    "CMIN3": "CSN Mineração", "PRIO3": "Prio", "RECV3": "PetroReconcavo", "BRAV3": "Brava Energia", "UGPA3": "Ultrapar",
    "VBBR3": "Vibra", "CSAN3": "Cosan", "EQTL3": "Equatorial", "ENEV3": "Eneva", "CPFE3": "CPFL Energia",
    "CMIG4": "Cemig", "TAEE11": "Taesa", "EGIE3": "Engie Brasil", "ENGI11": "Energisa", "SBSP3": "Sabesp",
    "CSMG3": "Copasa", "SAPR11": "Sanepar", "VIVT3": "Vivo", "TIMS3": "TIM", "RENT3": "Localiza", "RAIL3": "Rumo",
    "LREN3": "Lojas Renner", "MGLU3": "Magazine Luiza", "ASAI3": "Assaí", "PCAR3": "GPA (Pão de Açúcar)",
    "RADL3": "RD Saúde", "HAPV3": "Hapvida", "RDOR3": "Rede D'Or", "FLRY3": "Fleury", "HYPE3": "Hypera", "TOTS3": "Totvs",
    "CYRE3": "Cyrela", "MRVE3": "MRV", "EZTC3": "EZTEC", "DIRR3": "Direcional", "MULT3": "Multiplan",
    "SMTO3": "São Martinho", "SLCE3": "SLC Agrícola", "YDUQ3": "Yduqs", "COGN3": "Cogna",
}


def altas_e_quedas() -> Dict[str, Any]:
    def buscar():
        dados = cotacoes(list(MAIS_NEGOCIADAS))
        # Compara todos no mesmo pregão (o mais comum): misturar dias daria um ranking sem sentido.
        pregoes = Counter(c["data"] for c in dados.values())
        ultima = pregoes.most_common(1)[0][0] if pregoes else None
        validas = [{"ticker": t, "nome": MAIS_NEGOCIADAS[t], **c} for t, c in dados.items() if c["variacao"] is not None and c["data"] == ultima]
        if len(validas) < 10:
            raise RuntimeError("cotações insuficientes")
        ordem = sorted(validas, key=lambda c: c["variacao"], reverse=True)
        return {
            "altas": [c for c in ordem if c["variacao"] > 0][:10],
            "quedas": [c for c in reversed(ordem) if c["variacao"] < 0][:10],
            "subindo": sum(c["variacao"] > 0 for c in validas),
            "caindo": sum(c["variacao"] < 0 for c in validas),
            "total": len(validas),
            "pregao": ultima,
            "atualizado_em": datetime.now(timezone.utc).isoformat(),
        }

    return cache.obter("altas_e_quedas", 10 * MINUTO, buscar)


# ══════════════════════════════════════════════════════════════════════════════
# TAXAS DO BANCO CENTRAL
# ══════════════════════════════════════════════════════════════════════════════

# Séries públicas do SGS/BCB. O segundo valor só é usado se o BC estiver fora do ar e não houver cache.
_SERIES_BCB = {"selic": (432, 13.75), "cdi": (4389, 13.65), "ipca_12m": (13522, 4.82), "poupanca_mes": (195, 0.67)}


def _ultimo_do_bc(serie: int) -> Dict[str, Any]:
    ultimo_erro = None
    # O cache do BC às vezes devolve por horas uma resposta 304 vazia para um endereço: pedir 2 valores muda o endereço.
    for quantos in (1, 2):
        try:
            r = httpx.get(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados/ultimos/{quantos}", params={"formato": "json"}, timeout=5)
            r.raise_for_status()
            dia, valor = max((datetime.strptime(i["data"], "%d/%m/%Y").date(), float(i["valor"])) for i in r.json())
            # A meta da Selic já vem publicada até a próxima reunião do Copom: mostra a data de hoje.
            return {"valor": valor, "data": min(dia, datetime.now(FUSO_B3).date()).strftime("%d/%m/%Y")}
        except httpx.TimeoutException:
            raise
        except Exception as e:
            ultimo_erro = e
    raise ultimo_erro


def taxas() -> Dict[str, Any]:
    """Selic (meta), CDI anualizado e IPCA de 12 meses, em % ao ano; poupança em % ao mês. Cada uma é buscada à parte."""
    def uma(nome):
        serie, reserva = _SERIES_BCB[nome]
        try:
            return cache.obter(f"bc:{nome}", 6 * HORA, lambda: _ultimo_do_bc(serie))
        except ErroUsuario:
            return {"valor": reserva, "data": None}

    with ThreadPoolExecutor(max_workers=len(_SERIES_BCB)) as pool:
        lidas = dict(zip(_SERIES_BCB, pool.map(uma, _SERIES_BCB)))
    fonte = "Banco Central do Brasil"
    if any(t["data"] is None for t in lidas.values()):
        fonte = "Valores de dezembro de 2026 em parte das taxas (o Banco Central não respondeu agora)"
    return {**lidas, "fonte": fonte}
