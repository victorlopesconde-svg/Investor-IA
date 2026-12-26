"""
Testes do servidor. Precisam de um PostgreSQL qualquer em que o usuário possa criar bancos:

    set TEST_DATABASE_URL=postgresql://investoria:investoria_dev@localhost:5432/investoria_dev
    python -m pytest tests

Cada execução cria um banco próprio e o apaga no fim: seus dados não são tocados. Nada aqui usa a internet,
a IA de verdade nem as chaves do .env.
"""
import hashlib
import hmac
import json
import os
import sys
import time
import uuid
from concurrent.futures import wait
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import psycopg
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agent"))

URL = os.getenv("TEST_DATABASE_URL")
if not URL:
    pytest.exit("Defina TEST_DATABASE_URL (veja tests/conftest.py).", returncode=2)
BANCO = f"investoria_teste_{uuid.uuid4().hex[:10]}"
TOKEN_KIWIFY = "kiwify-token-de-teste"

# Impede que o .env do projeto (chaves reais) entre nos testes.
import dotenv
dotenv.load_dotenv = lambda *a, **k: False
_rsa = rsa.generate_private_key(public_exponent=65537, key_size=2048)
for nome in ("RENDER", "APP_ENV", "RESEND_API_KEY", "SMTP_HOST", "EMAIL_FROM", "KIWIFY_PRODUCT_MAP", "KIWIFY_WEBHOOK_TOKEN_ANTERIOR",
             "TURNSTILE_SECRET_KEY", "TURNSTILE_SITE_KEY", "VITE_TURNSTILE_SITE_KEY", "CLIENT_IP_HEADER", "TRUSTED_PROXY_HOPS",
             "BILLING_GRACE_DAYS", "GOOGLE_API_KEY", "MODEL_PROVIDER", "ALLOWED_ORIGINS"):
    os.environ.pop(nome, None)
os.environ.update(
    DATABASE_URL=psycopg.conninfo.make_conninfo(URL, dbname=BANCO), OPENAI_API_KEY="sk-teste", GROQ_API_KEY="gsk-teste",
    OPENAI_BASE_URL="http://127.0.0.1:9/v1", GROQ_BASE_URL="http://127.0.0.1:9",  # se algo escapar da IA falsa, não sai daqui
    KIWIFY_WEBHOOK_TOKEN=TOKEN_KIWIFY, COOKIE_SECURE="false", GOOGLE_CLIENT_ID="teste.apps.googleusercontent.com",
    RSA_PRIVATE_KEY=_rsa.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode(),
    RSA_PUBLIC_KEY=_rsa.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
)
with psycopg.connect(URL, autocommit=True) as _c:
    _c.execute(f'CREATE DATABASE "{BANCO}"')

from fastapi.testclient import TestClient  # noqa: E402

import agent  # noqa: E402
import ai_client  # noqa: E402
import analises  # noqa: E402
import api  # noqa: E402
import auth  # noqa: E402
import email_service  # noqa: E402
import market_data  # noqa: E402
import notifications_db as db  # noqa: E402
from erros import NaoEncontrado  # noqa: E402

SENHA = "Senha-forte-123"
_gensalt = auth.bcrypt.gensalt
auth.bcrypt.gensalt = lambda: _gensalt(4)  # o custo normal (12) deixaria os testes lentos
_HASH = auth.get_password_hash(SENHA)


@pytest.fixture(scope="session")
def _servidor():
    with TestClient(api.app) as c:
        yield c
    with psycopg.connect(URL, autocommit=True) as conexao:
        conexao.execute(f'DROP DATABASE IF EXISTS "{BANCO}" WITH (FORCE)')


@pytest.fixture
def cliente(_servidor):
    """Navegador limpo (sem cookies). O limite de requisições fica desligado, a não ser que o teste o ligue."""
    api.limiter.enabled = False
    api.limiter.reset()
    _servidor.cookies.clear()
    yield _servidor
    api.limiter.enabled = False


class Conta:
    def __init__(self, cliente, email=None, verificado=True, senha=True):
        self.cliente, self.id = cliente, str(uuid.uuid4())
        self.email = email or f"pessoa-{uuid.uuid4().hex[:10]}@exemplo.com"
        assert db.create_user(self.id, "Pessoa de Teste", self.email, _HASH if senha else "", email_verified=verificado)

    @property
    def h(self):
        return {"Authorization": "Bearer " + api._access_token(db.get_user_by_id(self.id))}

    def pedir(self, metodo, rota, **k):
        return self.cliente.request(metodo, rota, headers=self.h, **k)

    def get(self, rota, **k):
        return self.pedir("GET", rota, **k)

    def post(self, rota, corpo=None, **k):
        return self.pedir("POST", rota, json=corpo, **k)

    @property
    def assinatura(self):
        return self.get("/api/assinatura").json()

    @property
    def plano(self):
        return self.assinatura["plano"]

    def esperar(self, resposta):
        """Espera a tarefa de IA terminar e devolve o resultado."""
        assert resposta.status_code == 200, resposta.text
        for _ in range(200):
            t = self.get(f"/api/ia/tarefa/{resposta.json()['task_id']}").json()
            if t["status"] != "processing":
                return t
            time.sleep(0.02)
        raise AssertionError("a tarefa não terminou")


@pytest.fixture
def conta(cliente):
    return lambda **k: Conta(cliente, **k)


@pytest.fixture
def assinante(cliente):
    import billing

    def criar(plano="pro", **k):
        c = Conta(cliente, **k)
        billing.conceder_cortesia(db.get_user_by_id(c.id), plano, 30)
        return c
    return criar


# ── Kiwify ────────────────────────────────────────────────────────────────────────────────────────────────────

def dias(n):
    return (datetime.now(timezone.utc) + timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def evento(tipo="order_approved", email="", *, pedido=None, assinatura=None, plano="Pro Mensal", valor=4990, ate=None,
           status="paid", frequencia="monthly", acesso=True, s1=None, **extra):
    """Mesmo formato que a Kiwify envia (docs.kiwify.com.br/api-reference/webhooks)."""
    assinatura = assinatura or str(uuid.uuid4())
    return {
        "order_id": pedido or str(uuid.uuid4()), "order_status": status, "webhook_event_type": tipo,
        "Product": {"product_id": "p1", "product_name": "InvestorIA"},
        "Customer": {"full_name": "Cliente Pagante", "email": email, "CPF": "11122233344"},
        "Commissions": {"charge_amount": valor}, "TrackingParameters": {"s1": s1}, "subscription_id": assinatura,
        "Subscription": {"id": assinatura, "status": "active", "next_payment": ate or dias(30),
                         "plan": {"id": "x", "name": plano, "frequency": frequencia},
                         "customer_access": {"has_access": acesso, "active_period": acesso, "access_until": ate or dias(30)}},
        **extra,
    }


def assinar(corpo, token=TOKEN_KIWIFY):
    return hmac.new(token.encode(), corpo, hashlib.sha1).hexdigest()


@pytest.fixture
def kiwify(cliente):
    def enviar(payload, token=TOKEN_KIWIFY, status=200):
        corpo = json.dumps(payload, ensure_ascii=False).encode()
        r = cliente.post(f"/api/webhooks/create-user?signature={assinar(corpo, token)}", content=corpo)
        assert r.status_code == status, r.text
        return r.json().get("resultado")
    return enviar


@pytest.fixture
def caixa(monkeypatch):
    """Liga o envio de e-mails e guarda as mensagens em vez de mandá-las."""
    enviados = []
    monkeypatch.setenv("EMAIL_FROM", "InvestorIA <nao-responda@exemplo.com>")
    monkeypatch.setenv("RESEND_API_KEY", "re_teste")
    monkeypatch.setattr(email_service, "_enviar", lambda para, assunto, texto, html: enviados.append(
        SimpleNamespace(para=para, assunto=assunto, texto=texto, token=texto.split("#t=")[1].split()[0].split("&")[0] if "#t=" in texto else "")) or True)
    return enviados


# ── IA falsa ──────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def ia(monkeypatch):
    """Troca os provedores de IA por um falso que conta as chamadas e responde `resposta`."""
    estado = SimpleNamespace(chamadas=[], resposta="Resposta da IA.", falhar=False, tokens=1000)

    def completar(**k):
        estado.chamadas.append(k)
        if estado.falhar:
            raise ai_client.openai.OpenAIError("provedor fora do ar sk-proj-segredo")
        texto = estado.resposta if isinstance(estado.resposta, str) else json.dumps(estado.resposta)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=texto))], usage=SimpleNamespace(total_tokens=estado.tokens))

    def vetores(**k):
        estado.chamadas.append(k)
        return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, len(t) % 7]) for t in k["input"]], usage=SimpleNamespace(total_tokens=10))

    class OpenAIFalso:
        def __init__(self, **k):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=completar))
            self.embeddings = SimpleNamespace(create=vetores)

    class AgenteFalso:
        def __init__(self, **k):
            self.opcoes = k

        def run(self, mensagens, stream=False):
            estado.chamadas.append({"agente": self.opcoes, "mensagens": mensagens})
            if estado.falhar:
                raise RuntimeError("provedor fora do ar")
            fala = SimpleNamespace(role="assistant", tool_calls=None, get_content_string=lambda: estado.resposta)
            return SimpleNamespace(status=None, messages=[fala], content=estado.resposta, metrics=SimpleNamespace(total_tokens=estado.tokens))

    monkeypatch.setattr(ai_client, "_em_pausa", {})
    monkeypatch.setattr(ai_client.openai, "OpenAI", OpenAIFalso)
    monkeypatch.setattr(agent, "Agent", AgenteFalso)
    tarefas, enviar = [], api._executor_ia.submit

    def submeter(*a):
        tarefas.append(enviar(*a))
        return tarefas[-1]

    monkeypatch.setattr(api._executor_ia, "submit", submeter)
    yield estado
    wait(tarefas, timeout=10)  # a leitura de um documento continua depois da resposta: não pode alcançar a IA de verdade


# ── Mercado falso ─────────────────────────────────────────────────────────────────────────────────────────────

DESDOBRAMENTOS = {}  # ticker -> [{"data", "fator"}]; o teste que usar limpa no fim
PRECOS = {"PETR4": 40.0, "VALE3": 60.0, "ITUB4": 30.0, "HGLG11": 150.0, "BBAS3": 25.0, "WEGE3": 50.0}


def _historico(ticker, periodo="2y", ajustado=True):
    if ticker != "^BVSP" and ticker not in PRECOS:
        raise NaoEncontrado(f"Não encontramos dados de {ticker}. Confira o código (ex.: PETR4, VALE3, ITUB4).")
    n, final = 520, PRECOS.get(ticker, 130_000.0)
    fase = sum(map(ord, ticker)) % 20
    onda = 1 + 0.12 * np.sin((np.arange(n) + fase) / 17) + 0.02 * np.sin(np.arange(n) * 1.7 + fase)
    c = pd.Series(onda / onda[-1] * final, index=pd.bdate_range(end=pd.Timestamp.now(tz="America/Sao_Paulo").normalize(), periods=n, name="Date"))
    proventos = pd.Series(0.0, index=c.index)
    proventos.iloc[-40:-39] = final * 0.03
    return pd.DataFrame({"Open": c * 0.995, "High": c * 1.01, "Low": c * 0.985, "Close": c, "Volume": 1_000_000.0 + np.arange(n), "Dividends": proventos})


def _informacoes(ticker):
    if ticker not in PRECOS:
        raise NaoEncontrado(f"Não encontramos dados de {ticker}.")
    p = PRECOS[ticker]
    return {"longName": f"Empresa {ticker}", "quoteType": "EQUITY", "sector": "Real Estate" if ticker.endswith("11") else "Energy", "currentPrice": p,
            "trailingEps": p / 8, "bookValue": p / 1.5, "trailingPE": 8.0, "priceToBook": 1.5, "returnOnEquity": 0.2, "returnOnAssets": 0.08,
            "profitMargins": 0.15, "grossMargins": 0.4, "ebitdaMargins": 0.3, "marketCap": 1e11, "totalRevenue": 5e10, "netIncomeToCommon": 7.5e9,
            "ebitda": 1.5e10, "totalDebt": 4e10, "totalCash": 1e10, "revenueGrowth": 0.1, "earningsGrowth": 0.05, "patrimonioLiquido": 6e10,
            "enterpriseValue": 1.3e11, "currency": "BRL", "financialCurrency": "BRL"}


def _cotacoes(tickers):
    hoje = datetime.now(market_data.FUSO_B3).strftime("%Y-%m-%d")
    return {t: {"preco": PRECOS[t], "anterior": PRECOS[t] / 0.9, "variacao": -10.0, "volume": 3_000_000, "data": hoje} for t in tickers if t in PRECOS}


def _dividendos(ticker):
    if ticker not in PRECOS:
        raise ConnectionError("fonte fora do ar")
    return {"por_acao_12m": PRECOS[ticker] * 0.06, "yield_12m": 6.0, "media_anual_5a": PRECOS[ticker] * 0.05, "anos_considerados": 5.0,
            "desdobramentos": DESDOBRAMENTOS.get(ticker, [])}


@pytest.fixture(autouse=True)
def mercado(monkeypatch):
    dublês = {
        "historico": _historico, "informacoes": _informacoes, "cotacoes": _cotacoes,
        "informacoes_de_varios": lambda ts: {t: _informacoes(t) if t in PRECOS else None for t in ts},
        "dividendos": _dividendos,
        "noticias": lambda t, limite=8: [{"titulo": f"Notícia sobre {t}", "data": "2026-12-20T10:00:00+00:00", "url": "https://exemplo.com/n", "fonte": "Jornal"}],
        "taxas": lambda: {"selic": {"valor": 13.75, "data": "22/12/2026"}, "cdi": {"valor": 13.65, "data": "22/12/2026"},
                          "ipca_12m": {"valor": 4.82, "data": "01/11/2026"}, "poupanca_mes": {"valor": 0.6696, "data": "21/12/2026"}, "fonte": "Banco Central"},
        "altas_e_quedas": lambda: {"altas": [], "quedas": [], "subindo": 0, "caindo": 0, "total": 0, "pregao": None, "atualizado_em": ""},
    }
    for modulo in (market_data, analises):
        for nome, funcao in dublês.items():
            if hasattr(modulo, nome):
                monkeypatch.setattr(modulo, nome, funcao)
