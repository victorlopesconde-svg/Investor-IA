"""O site não pode parar quando o Yahoo, o Banco Central ou o banco de dados param."""
import inspect
import threading
import time
from types import SimpleNamespace

import httpx
import psycopg
import pytest
from curl_cffi import requests as curl
from psycopg_pool import PoolTimeout

import api
import market_data
import notifications_db as db
from erros import ErroUsuario, NaoEncontrado
from market_data import Cache, Disjuntor, historico, taxas  # as de verdade: o conftest troca as do módulo


@pytest.fixture(autouse=True)
def do_zero(monkeypatch):
    monkeypatch.setattr(market_data, "cache", Cache())
    monkeypatch.setattr(market_data, "disjuntor", Disjuntor())


def test_com_a_fonte_travada_quem_tem_valor_antigo_nao_espera():
    cache = Cache()
    cache.ESPERA_COM_ANTIGO = 0.05
    cache.guardar("x", "de antes")
    comecou, solta = threading.Event(), threading.Event()

    def buscar():
        comecou.set()
        solta.wait(5)
        return "novo"

    preso = threading.Thread(target=cache.obter, args=("x", 0, buscar))
    preso.start()
    comecou.wait(5)
    inicio = time.monotonic()
    assert cache.obter("x", 0, buscar) == "de antes" and time.monotonic() - inicio < 1
    solta.set()
    preso.join()
    assert cache.obter("x", 60, buscar) == "novo"


@pytest.mark.parametrize("erro", [ConnectionError("sem rede"), NaoEncontrado("Não encontramos ZZZZ9.")])
def test_depois_de_um_erro_ninguem_insiste_por_um_tempo(erro):
    cache, vezes = Cache(), []

    def falhar():
        vezes.append(1)
        raise erro

    for _ in range(4):
        with pytest.raises(ErroUsuario):
            cache.obter("x", 60, falhar)
    assert len(vezes) == 1
    cache.guardar("x", "de antes")
    assert cache.obter("x", 0, falhar) == "de antes"


def test_disjuntor_para_testa_e_volta():
    d = Disjuntor()
    d.PAUSA = 0.3
    for _ in range(d.FALHAS):
        assert d.liberado()
        d.registrar(False)
    assert not d.liberado()
    time.sleep(0.4)
    assert d.liberado() and not d.liberado()  # um pedido só testa a fonte
    d.registrar(True)
    assert d.liberado() and d.liberado()


def test_sem_conexao_nao_diz_que_o_codigo_nao_existe(monkeypatch):
    prazos = []

    def sem_rede(self, method, url, **opcoes):
        prazos.append(opcoes["timeout"])
        raise curl.exceptions.ConnectTimeout("sem rede")

    monkeypatch.setattr(curl.Session, "request", sem_rede)
    for ticker in ("PETR4", "VALE3", "ITUB4", "BBAS3", "WEGE3"):
        with pytest.raises(ErroUsuario) as e:
            historico(ticker)
        assert e.value.status == 503 and not isinstance(e.value, NaoEncontrado)
    assert prazos == [(2, 10)] * Disjuntor.FALHAS  # depois disso ninguém mais espera


@pytest.mark.parametrize("codigo, pausa", [(500, False), (429, True)])
def test_so_o_excesso_de_pedidos_pausa_a_fonte_para_todos(monkeypatch, codigo, pausa):
    monkeypatch.setattr(curl.Session, "request", lambda *_, **__: SimpleNamespace(status_code=codigo))
    for _ in range(Disjuntor.FALHAS):
        assert market_data._SESSAO.request("GET", "https://exemplo.com").status_code == codigo
        assert "respondeu" in str(market_data._rede.erro)
    assert market_data.disjuntor.liberado() is not pausa


def test_milhares_de_codigos_inexistentes_nao_enchem_a_memoria():
    cache = Cache(maximo=50)
    cache.guardar("bom", 1)
    cache.obter("bom", 60, lambda: 1)

    def nao_existe():
        raise NaoEncontrado("Não encontramos.")

    for i in range(1000):
        with pytest.raises(NaoEncontrado):
            cache.obter(f"x{i}", 60, nao_existe)
    assert len(cache._falhas) <= 50 and len(cache._travas) <= 52
    with pytest.raises(NaoEncontrado, match="Não encontramos"):
        cache.obter("x999", 60, nao_existe)
    assert all(erro.__traceback__ is None and erro.__context__ is None for _, erro in cache._falhas.values())


def test_uma_taxa_com_defeito_nao_derruba_as_outras(monkeypatch):
    def banco_central(url, **_):
        pedido = httpx.Request("GET", url)
        if "4389" in url and url.endswith("/1"):  # aconteceu em 23/12/2026: 304 vazio, sem ninguém ter perguntado
            return httpx.Response(304, request=pedido)
        if "13522" in url:
            raise httpx.ConnectTimeout("sem resposta")
        return httpx.Response(200, request=pedido, json=[{"data": "18/12/2026", "valor": "8.8"}, {"data": "21/12/2026", "valor": "9.9"}])

    monkeypatch.setattr(market_data.httpx, "get", banco_central)
    t = taxas()
    assert t["selic"] == t["cdi"] == {"valor": 9.9, "data": "21/12/2026"}
    assert t["ipca_12m"]["data"] is None and "não respondeu" in t["fonte"]


def test_verificacao_de_saude_nao_disputa_vaga():
    assert inspect.iscoroutinefunction(api.health)


def test_banco_fora_do_ar_pede_para_tentar_de_novo(conta, monkeypatch):
    c = conta()
    token = c.h

    def sem_conexao(*_):
        raise PoolTimeout("couldn't get a connection after 8.00 sec")

    monkeypatch.setattr(db, "get_user_by_id", sem_conexao)
    r = c.cliente.get("/api/carteira", headers=token)
    assert (r.status_code, r.json()["code"]) == (503, "instabilidade")  # nunca 401: isso deslogaria a pessoa


def test_consulta_presa_e_cancelada_e_a_conexao_continua_boa(cliente):
    with db.transacao() as conn:
        assert conn.execute("SHOW statement_timeout").fetchone()["statement_timeout"] == "30s"
    with pytest.raises(psycopg.errors.QueryCanceled), db.transacao() as conn:
        conn.execute("SET LOCAL statement_timeout = '50ms'")
        conn.execute("SELECT pg_sleep(5)")
    with db.transacao() as conn:
        assert conn.execute("SELECT 1 AS um").fetchone()["um"] == 1


def test_site_espera_o_banco_e_nao_demora_a_perceber_que_ele_voltou(cliente, monkeypatch):
    # com o padrão da biblioteca (300), 70 segundos de banco parado viravam 114 de site fora
    assert db._get_pool().reconnect_timeout <= 10
    falhas = [PoolTimeout("sem conexão")] * 3

    def conectar():
        if falhas:
            raise falhas.pop()
        return SimpleNamespace(close=lambda: None)

    monkeypatch.setattr(db, "_connect", conectar)
    db._esperar_banco()
    falhas = [PoolTimeout("sem conexão")] * 9
    with pytest.raises(PoolTimeout):
        db._esperar_banco()
