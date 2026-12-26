"""
api.py
Servidor do InvestorIA (FastAPI). Aqui ficam só as rotas: os cálculos estão em analises.py, carteira.py e
market_data.py; a IA, em agent.py, relatorios_ia.py e documentos.py; os pagamentos, em billing.py.

Regras para qualquer rota nova:
  1. Precisa de login: parâmetro `user: Usuario`.
  2. Usa IA: `user: ComIA` (assinatura + cota) e a execução passa por _iniciar_tarefa_ia.
  3. Texto livre que vai para a IA: protect_ai_route(texto).
  4. É `def`, não `async def`: o FastAPI a executa fora do event loop, então banco e cotações não travam o
     servidor. As exceções são o webhook (lê o corpo cru) e as notificações.
  5. Tem @limiter.limit se grava no banco ou busca dado externo.
"""
import asyncio
import base64
import binascii
import json
import logging
import os
import re
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Callable, Dict, List, Literal, Optional
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()  # antes dos módulos do projeto: alguns leem o ambiente ao serem importados

import anyio.to_thread
import psycopg
from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

import agent
import analises
import auth
import billing
import carteira
import documentos
import email_service
import market_data
import notifications_db as db
import oauth
import relatorios_ia
import token_manager
from ai_client import embeddings_disponiveis
from ai_firewall import protect_ai_route
from audit_log import get_client_ip, log_action
from bot_protection import check_honeypot, turnstile_site_key, verify_captcha
from config import VERSAO_DOS_TERMOS, origens_permitidas, validate_environment
from doc_extract import extrair
from erros import ErroUsuario, NaoEncontrado
from http_security import CabecalhosSeguranca, LimiteDeCorpo
from monitor_agent import CONDICOES, check_all_alerts
from notification_state import abrir_canal, dispatch_notification, fechar_canal
from rbac import exigir_assinatura, exigir_ia, require_permission
from security_logger import setup_security_logger

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)  # registrava a URL de cada chamada às APIs de IA
logger = logging.getLogger("investoria.api")

ARQUIVO_MAX = 15 * 1024 * 1024
MAX_ALERTAS = 50
MAX_CONVERSAS = 300


# ══════════════════════════════════════════════════════════════════════════════
# APLICAÇÃO
# ══════════════════════════════════════════════════════════════════════════════

def _preparar_banco() -> None:
    db.init_db()
    billing.migrar_planos_antigos()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_security_logger()
    validate_environment()
    # Pedidos atendidos ao mesmo tempo (o padrão é 40). Quem espera uma fonte externa ocupa vaga, mas não processador.
    anyio.to_thread.current_default_thread_limiter().total_tokens = 100
    await run_in_threadpool(_preparar_banco)

    from scheduler import create_scheduler
    agendador = create_scheduler()
    agendador.start()
    yield
    agendador.shutdown(wait=False)
    await run_in_threadpool(_encerrar_tarefas_ia)
    db.fechar_pool()


def _chave_do_limite(request: Request) -> str:
    """Conta por pessoa quando há login (várias podem dividir o mesmo IP) e por IP quando não há."""
    esquema, _, token = request.headers.get("authorization", "").partition(" ")
    if esquema.lower() == "bearer" and token:
        dados = auth.decode_access_token(token)
        if dados:
            return f"user:{dados.get('client_id')}"
    return f"ip:{get_client_ip(request)}"


# key_style="endpoint": com o padrão ("url"), /api/acao/PETR4 e /api/acao/VALE3 tinham contadores separados,
# e bastava trocar o código da ação para nunca chegar ao limite.
limiter = Limiter(key_func=_chave_do_limite, key_style="endpoint")

app = FastAPI(title="InvestorIA", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.state.limiter = limiter

# O último adicionado é o primeiro a rodar: cabeçalhos → CORS → limite de tamanho → rotas.
app.add_middleware(LimiteDeCorpo, padrao=1024 * 1024, por_rota={"/api/paginas/upload": ARQUIVO_MAX + 1024 * 1024})
app.add_middleware(
    CORSMiddleware, allow_origins=origens_permitidas(), allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(CabecalhosSeguranca)


# ── Erros: a pessoa vê uma frase em português; o detalhe técnico fica só no log ───────────────────────────────

@app.exception_handler(ErroUsuario)
def _erro_do_usuario(_: Request, e: ErroUsuario):
    return JSONResponse({"detail": e.mensagem, "code": e.codigo}, status_code=e.status)


@app.exception_handler(RateLimitExceeded)
def _erro_de_limite(_: Request, e: RateLimitExceeded):
    return JSONResponse({"detail": "Muitas tentativas em pouco tempo. Espere um minuto e tente de novo.",
                         "code": "limite_de_requisicoes"}, status_code=429, headers={"Retry-After": "60"})


_CAMPOS = {"name": "nome", "email": "e-mail", "password": "senha", "senha_nova": "nova senha", "message": "mensagem",
           "mensagem": "mensagem", "ticker": "código do ativo", "tickers": "códigos dos ativos", "settings": "preferências",
           "initial_capital": "capital inicial", "commission": "taxa por operação", "fast_ma": "média rápida",
           "slow_ma": "média lenta", "rsi_period": "período do RSI", "rsi_oversold": "limite de sobrevenda",
           "rsi_overbought": "limite de sobrecompra", "bb_period": "período das bandas", "bb_std": "desvio das bandas",
           "threshold": "limite do alerta", "alerts": "alertas", "aporte": "valor do aporte", "text": "texto da mensagem"}


@app.exception_handler(RequestValidationError)
def _erro_de_validacao(_: Request, exc: RequestValidationError):
    # A resposta padrão do FastAPI devolve o que foi digitado, inclusive a senha.
    e = exc.errors()[0]
    nome = next((p for p in reversed(e["loc"]) if isinstance(p, str) and p not in ("body", "query", "path")), "")
    campo, ctx = _CAMPOS.get(nome, nome) or "dados", e.get("ctx") or {}
    if e["type"] == "missing":
        texto = f"Faltou informar: {campo}."
    elif e["type"] == "string_too_long":
        texto = f"Texto longo demais em {campo}: use até {ctx.get('max_length')} caracteres."
    elif "ge" in ctx or "gt" in ctx:
        texto = f"Valor muito baixo em {campo}: use a partir de {ctx.get('ge', ctx.get('gt')):g}."
    elif "le" in ctx or "lt" in ctx:
        texto = f"Valor muito alto em {campo}: use até {ctx.get('le', ctx.get('lt')):g}."
    else:
        texto = f"Valor inválido em {campo}."
    return JSONResponse({"detail": texto, "code": "dados_invalidos"}, status_code=422)


@app.exception_handler(psycopg.OperationalError)
def _erro_do_banco(request: Request, e: psycopg.OperationalError):
    """Banco reiniciando ou fora do ar: costuma passar sozinho, e a pessoa precisa saber que pode tentar de novo."""
    logger.error("[Banco] %s %s: %s: %s", request.method, request.url.path, type(e).__name__, str(e)[:200])
    return JSONResponse({"detail": "O site está com instabilidade agora. Tente de novo em alguns segundos.", "code": "instabilidade"},
                        status_code=503, headers={"Retry-After": "10"})


@app.exception_handler(Exception)
def _erro_interno(_: Request, e: Exception):
    return JSONResponse({"detail": "Algo deu errado do nosso lado. Tente de novo em instantes.", "code": "erro_interno"}, status_code=500)


# ══════════════════════════════════════════════════════════════════════════════
# QUEM ESTÁ PEDINDO
# ══════════════════════════════════════════════════════════════════════════════

_bearer = HTTPBearer(auto_error=False)


def get_current_user(request: Request, cred: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_bearer)]) -> dict:
    """
    Usuário do token, com o plano calculado agora em user["plano"]. `versao` muda quando a senha é trocada:
    os tokens emitidos antes param de valer na hora.
    """
    dados = auth.decode_access_token(cred.credentials) if cred else None
    user = db.get_user_by_id(dados.get("client_id") or "") if dados else None
    if not user or dados.get("versao") != (user.get("session_version") or 0):
        raise HTTPException(401, "Sua sessão expirou. Entre de novo.")
    user["assinatura"] = billing.assinatura_atual(user)
    user["plano"] = user["assinatura"]["plano"]
    request.state.current_user = user  # lido por rbac.py
    return user


Usuario = Annotated[dict, Depends(get_current_user)]


def _assinante(request: Request, _: Usuario) -> dict:
    return exigir_assinatura(request)


def _com_ia(request: Request, _: Usuario) -> dict:
    return exigir_ia(request)


Assinante = Annotated[dict, Depends(_assinante)]  # conteúdo pago que não gasta cota
ComIA = Annotated[dict, Depends(_com_ia)]         # tudo que chama a IA


def _so_o_dono(client_id: str, user: dict) -> None:
    if client_id != user["client_id"]:
        raise HTTPException(403, "Acesso negado.")


def _auditar(tarefas: BackgroundTasks, request: Request, actor: str, acao: str, recurso: str = "", novo: Optional[str] = None) -> None:
    tarefas.add_task(log_action, actor_id=actor, action=acao, resource_id=recurso or actor,
                     ip_address=get_client_ip(request), status="success", new_value=novo)


def _auditar_falha(request: Request, actor: str, acao: str) -> None:
    """Direto, e não em BackgroundTasks: quando a rota termina em erro, as tarefas agendadas não rodam."""
    log_action(actor_id=actor, action=acao, ip_address=get_client_ip(request), status="failure")


# ══════════════════════════════════════════════════════════════════════════════
# CONTA E SESSÃO
# ══════════════════════════════════════════════════════════════════════════════

# O refresh token (7 dias) vive num cookie httpOnly: um script injetado na página não consegue lê-lo. O access
# token (15 min) vai no cabeçalho Authorization.
REFRESH_COOKIE_NAME = "investoria_refresh_token"
REFRESH_COOKIE_ID_NAME = "investoria_refresh_token_id"
_OPCOES_DO_COOKIE = dict(httponly=True, secure=os.getenv("COOKIE_SECURE", "true").lower() != "false",
                         samesite="lax", path="/api/auth")


def _gravar_cookies(response: Response, bruto: str, token_id: str) -> None:
    validade = auth.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    response.set_cookie(REFRESH_COOKIE_NAME, bruto, max_age=validade, **_OPCOES_DO_COOKIE)
    response.set_cookie(REFRESH_COOKIE_ID_NAME, token_id, max_age=validade, **_OPCOES_DO_COOKIE)


def _apagar_cookies(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE_NAME, **_OPCOES_DO_COOKIE)
    response.delete_cookie(REFRESH_COOKIE_ID_NAME, **_OPCOES_DO_COOKIE)


def _access_token(user: dict) -> str:
    return auth.create_access_token({"sub": user["client_id"], "client_id": user["client_id"], "versao": user.get("session_version") or 0})


def _abrir_sessao(response: Response, client_id: str) -> dict:
    user = db.get_user_by_id(client_id)
    _gravar_cookies(response, *auth.create_refresh_token(client_id))
    return {"access_token": _access_token(user), "token_type": "bearer", "client_id": client_id, "name": user.get("name") or ""}


def _nome_limpo(nome: str) -> str:
    return re.sub(r"\s+", " ", "".join(c for c in nome if c.isprintable() or c.isspace())).strip()[:80]


def _mandar_confirmacao(email: str) -> None:
    if db.count_recent_auth_tokens(email, "confirmar", 60) < 3:  # não encher a caixa de ninguém
        email_service.enviar_confirmacao(email, auth.criar_link_token(email, "confirmar", 24 * 60))


class _ComAntiRobo(BaseModel):
    hp: Optional[str] = Field("", max_length=200)              # campo-armadilha: só um robô preenche
    captcha_token: Optional[str] = Field(None, max_length=4096)

    def conferir(self, request: Request) -> None:
        check_honeypot(self.hp)
        verify_captcha(self.captcha_token, get_client_ip(request))


class RegisterRequest(_ComAntiRobo):
    name: str = Field(max_length=200)
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    accept_terms: bool = False


@app.post("/api/auth/register")
@limiter.limit("10/minute", key_func=get_client_ip)  # muita gente divide o mesmo IP em redes de celular e escolas
def register(request: Request, req: RegisterRequest, tarefas: BackgroundTasks):
    req.conferir(request)
    nome, email = _nome_limpo(req.name), db.normalizar_email(req.email)
    if len(nome) < 2:
        raise HTTPException(400, "Informe o seu nome.")
    if not auth.email_valido(email):
        raise HTTPException(400, "Confira o e-mail: o formato não é válido.")
    problema = auth.erro_de_senha(req.password, email)
    if problema:
        raise HTTPException(400, problema)
    if not req.accept_terms:
        raise HTTPException(400, "Para criar a conta, aceite os Termos de Uso e a Política de Privacidade.")

    client_id = str(uuid.uuid4())
    if not db.create_user(client_id, nome, email, auth.get_password_hash(req.password), email_verified=False, terms_version=VERSAO_DOS_TERMOS):
        raise HTTPException(400, "Este e-mail já tem conta. Entre com ele ou use 'Esqueci minha senha'.")
    if email_service.email_configurado():
        tarefas.add_task(_mandar_confirmacao, email)
    _auditar(tarefas, request, client_id, "REGISTER")
    return {"message": "Conta criada com sucesso."}


class LoginRequest(_ComAntiRobo):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


_JANELA_DE_LOGIN = 15  # minutos


def _conferir_tentativas(email: str, ip: str) -> None:
    """Trava por e-mail além do limite por IP: um ataque vindo de muitos IPs também para."""
    do_ip, total = db.count_failed_logins(email, ip, _JANELA_DE_LOGIN)
    if do_ip >= 8 or total >= 40:
        raise ErroUsuario("Muitas tentativas com senha errada. Espere 15 minutos ou use 'Esqueci minha senha'.", 429, "muitas_tentativas")


@app.post("/api/auth/login")
@limiter.limit("10/minute", key_func=get_client_ip)
def login(request: Request, req: LoginRequest, response: Response, tarefas: BackgroundTasks):
    req.conferir(request)
    email, ip = db.normalizar_email(req.email), get_client_ip(request)
    _conferir_tentativas(email, ip)
    user = db.get_user_by_email(email)
    if not auth.conferir_login(req.password, user["password_hash"] if user else None):
        db.register_failed_login(email, ip)
        _auditar_falha(request, user["client_id"] if user else "desconhecido", "LOGIN")
        raise HTTPException(401, "E-mail ou senha incorretos.")
    db.clear_failed_logins(email)
    _auditar(tarefas, request, user["client_id"], "LOGIN")
    return _abrir_sessao(response, user["client_id"])


class GoogleLoginRequest(BaseModel):
    id_token: str = Field(max_length=4096)


@app.post("/api/auth/google")
@limiter.limit("10/minute", key_func=get_client_ip)
def google_login(request: Request, req: GoogleLoginRequest, response: Response, tarefas: BackgroundTasks):
    dados = oauth.verify_google_token(req.id_token)
    if not dados:
        _auditar_falha(request, "desconhecido", "LOGIN_GOOGLE")
        raise HTTPException(401, "Não foi possível confirmar sua conta do Google. Tente de novo.")
    user = oauth.get_or_create_user_from_google(dados, VERSAO_DOS_TERMOS)
    _auditar(tarefas, request, user["client_id"], "LOGIN_GOOGLE")
    return _abrir_sessao(response, user["client_id"])


class RefreshRequest(BaseModel):
    # Para clientes que não são navegador; o site usa o cookie httpOnly.
    refresh_token: Optional[str] = Field(None, max_length=200)
    refresh_token_id: Optional[str] = Field(None, max_length=200)


@app.post("/api/auth/refresh")
@limiter.limit("30/minute", key_func=get_client_ip)
def refresh_endpoint(request: Request, response: Response, req: Optional[RefreshRequest] = None):
    bruto = request.cookies.get(REFRESH_COOKIE_NAME) or (req and req.refresh_token)
    token_id = request.cookies.get(REFRESH_COOKIE_ID_NAME) or (req and req.refresh_token_id)
    client_id, novo = auth.renovar_sessao(bruto, token_id) if bruto and token_id else (None, None)
    user = db.get_user_by_id(client_id) if client_id else None
    if not user:
        raise HTTPException(401, "Sua sessão expirou. Entre de novo.")
    if novo:
        _gravar_cookies(response, *novo)
    return {"access_token": _access_token(user), "token_type": "bearer"}


@app.post("/api/auth/logout")
@limiter.limit("30/minute", key_func=get_client_ip)
def logout(request: Request, response: Response, tarefas: BackgroundTasks):
    """Encerra a sessão também no servidor: um cookie copiado antes da saída para de funcionar."""
    client_id = auth.encerrar_sessao(request.cookies.get(REFRESH_COOKIE_NAME) or "", request.cookies.get(REFRESH_COOKIE_ID_NAME) or "")
    if client_id:
        _auditar(tarefas, request, client_id, "LOGOUT")
    _apagar_cookies(response)
    return {"message": "Sessão encerrada."}


# ── Senha e confirmação de e-mail ─────────────────────────────────────────────────────────────────────────────

def _mandar_link_de_senha(email: str) -> None:
    if db.count_recent_auth_tokens(email, "senha", 60) >= 3:
        return
    if db.get_user_by_email(email):
        email_service.enviar_redefinicao(email, auth.criar_link_token(email, "senha", 60))
        return
    plano = billing.plano_sem_conta(email)
    if plano:  # comprou e perdeu o e-mail de ativação
        email_service.enviar_ativacao(email, billing.NOMES_DOS_PLANOS[plano], auth.criar_link_token(email, "senha", 7 * 24 * 60))


class EsqueciSenhaRequest(_ComAntiRobo):
    email: str = Field(max_length=254)


@app.post("/api/auth/esqueci-senha")
@limiter.limit("5/minute", key_func=get_client_ip)
def esqueci_senha(request: Request, req: EsqueciSenhaRequest, tarefas: BackgroundTasks):
    req.conferir(request)
    if not email_service.email_configurado():
        raise HTTPException(503, "O envio de e-mails está fora do ar no momento. Fale com o suporte.")
    email = db.normalizar_email(req.email)
    if auth.email_valido(email):
        tarefas.add_task(_mandar_link_de_senha, email)
    # A mesma resposta exista ou não a conta: do contrário, daria para descobrir quem é cliente.
    return {"message": "Se este e-mail tiver uma conta ou uma compra, o link chega em alguns minutos. Confira também o spam."}


class DefinirSenhaRequest(BaseModel):
    token: str = Field(max_length=200)
    senha: str = Field(max_length=200)
    name: str = Field("", max_length=200)
    accept_terms: bool = False


@app.post("/api/auth/definir-senha")
@limiter.limit("10/minute", key_func=get_client_ip)
def definir_senha(request: Request, req: DefinirSenhaRequest, response: Response, tarefas: BackgroundTasks):
    """Usa o link do e-mail: troca a senha ou, para quem comprou antes de se cadastrar, cria a conta."""
    vencido = HTTPException(400, "Este link não vale mais: ele vence e só funciona uma vez. Peça outro em 'Esqueci minha senha'.")
    email = auth.email_do_link(req.token, "senha")
    if not email:
        raise vencido
    problema = auth.erro_de_senha(req.senha, email)
    if problema:
        raise HTTPException(400, problema)
    user = db.get_user_by_email(email)
    if not user and not req.accept_terms:
        raise HTTPException(400, "Para criar a conta, aceite os Termos de Uso e a Política de Privacidade.")
    if auth.usar_link_token(req.token, "senha") != email:  # dois cliques ao mesmo tempo
        raise vencido

    senha = auth.get_password_hash(req.senha)
    if user:
        client_id = user["client_id"]
        db.set_password(client_id, senha, verify_email=True)
        tarefas.add_task(email_service.enviar_senha_alterada, email)
    else:
        client_id = str(uuid.uuid4())
        nome = _nome_limpo(req.name) or email.split("@")[0][:80]
        if not db.create_user(client_id, nome, email, senha, email_verified=True, terms_version=VERSAO_DOS_TERMOS):
            raise vencido
    db.clear_failed_logins(email)
    _auditar(tarefas, request, client_id, "SET_PASSWORD" if user else "REGISTER")
    return _abrir_sessao(response, client_id)


class AlterarSenhaRequest(BaseModel):
    senha_atual: str = Field(max_length=200)
    senha_nova: str = Field(max_length=200)


@app.post("/api/auth/alterar-senha")
@limiter.limit("5/minute")
def alterar_senha(request: Request, req: AlterarSenhaRequest, user: Usuario, response: Response, tarefas: BackgroundTasks):
    if not user.get("password_hash"):
        raise HTTPException(400, "Sua conta entra pelo Google. Para criar uma senha, use 'Esqueci minha senha' na tela de entrada.")
    ip = get_client_ip(request)
    _conferir_tentativas(user["email"], ip)
    if not auth.verify_password(req.senha_atual, user["password_hash"]):
        db.register_failed_login(user["email"], ip)
        _auditar_falha(request, user["client_id"], "CHANGE_PASSWORD")
        raise HTTPException(400, "A senha atual está incorreta.")
    problema = auth.erro_de_senha(req.senha_nova, user["email"])
    if problema:
        raise HTTPException(400, problema)
    db.set_password(user["client_id"], auth.get_password_hash(req.senha_nova))
    if email_service.email_configurado():
        tarefas.add_task(email_service.enviar_senha_alterada, user["email"])
    _auditar(tarefas, request, user["client_id"], "CHANGE_PASSWORD")
    return _abrir_sessao(response, user["client_id"])  # as outras sessões caíram; esta continua


class TokenRequest(BaseModel):
    token: str = Field(max_length=200)


@app.post("/api/auth/confirmar-email")
@limiter.limit("10/minute", key_func=get_client_ip)
def confirmar_email(request: Request, req: TokenRequest, tarefas: BackgroundTasks):
    email = auth.usar_link_token(req.token, "confirmar")
    user = db.get_user_by_email(email) if email else None
    if not user:
        raise HTTPException(400, "Este link não vale mais. Entre na sua conta e peça outro em Configurações.")
    db.mark_email_verified(user["client_id"])
    _auditar(tarefas, request, user["client_id"], "CONFIRM_EMAIL")
    return {"message": "E-mail confirmado."}


@app.post("/api/auth/reenviar-confirmacao")
@limiter.limit("3/minute")
def reenviar_confirmacao(request: Request, user: Usuario, tarefas: BackgroundTasks):
    if user.get("email_verified"):
        return {"message": "Seu e-mail já está confirmado."}
    if not email_service.email_configurado():
        raise HTTPException(503, "O envio de e-mails está fora do ar no momento. Fale com o suporte.")
    tarefas.add_task(_mandar_confirmacao, user["email"])
    return {"message": "Enviamos o link de confirmação. Confira também o spam."}


@app.get("/api/config/publica")
def config_publica():
    """O que o site precisa saber antes do login. Nada aqui é segredo."""
    return {"google_client_id": oauth.google_client_id(), "turnstile_site_key": turnstile_site_key(),
            "email_ativo": email_service.email_configurado()}


# ── Meus dados (LGPD) ─────────────────────────────────────────────────────────────────────────────────────────

@app.get("/api/conta/exportar")
@limiter.limit("5/hour")
def exportar_conta(request: Request, user: Usuario, tarefas: BackgroundTasks):
    corpo = json.dumps(db.export_user_data(user["client_id"]), ensure_ascii=False, indent=2, default=str)
    _auditar(tarefas, request, user["client_id"], "EXPORT_DATA")
    return Response(corpo, media_type="application/json", headers={"Content-Disposition": 'attachment; filename="meus-dados-investoria.json"'})


class ExcluirContaRequest(BaseModel):
    senha: str = Field("", max_length=200)
    email: str = Field("", max_length=254)
    ciente_da_assinatura: bool = False


@app.post("/api/conta/excluir")
@limiter.limit("5/minute")
def excluir_conta(request: Request, req: ExcluirContaRequest, user: Usuario, response: Response, tarefas: BackgroundTasks):
    if user.get("password_hash"):
        ip = get_client_ip(request)
        _conferir_tentativas(user["email"], ip)
        if not auth.verify_password(req.senha, user["password_hash"]):
            db.register_failed_login(user["email"], ip)
            raise HTTPException(400, "Senha incorreta.")
    elif db.normalizar_email(req.email) != db.normalizar_email(user["email"]):
        raise HTTPException(400, "Digite o e-mail da conta para confirmar.")
    if user["assinatura"]["renova"] and not req.ciente_da_assinatura:
        raise ErroUsuario("Sua assinatura continua ativa na Kiwify e será cobrada mesmo sem a conta. Cancele a assinatura antes "
                          "ou confirme que está ciente.", 409, "assinatura_ativa")
    db.delete_user_account(user["client_id"])
    _apagar_cookies(response)
    _auditar(tarefas, request, user["client_id"], "DELETE_ACCOUNT")
    return {"message": "Conta e dados excluídos."}


# ══════════════════════════════════════════════════════════════════════════════
# ASSINATURA E PAGAMENTOS
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/assinatura")
def minha_assinatura(user: Usuario):
    return {**user["assinatura"], "cota": token_manager.situacao_cota(user, user["plano"]), "email": user["email"],
            "email_verificado": bool(user.get("email_verified")), "documentos_ativos": embeddings_disponiveis(),
            "link_cancelar": billing.LINK_CANCELAR, "link_reembolso": billing.LINK_REEMBOLSO}


def _avisar_compra(r: dict) -> None:
    plano = billing.NOMES_DOS_PLANOS[r["plano"]]
    if r["avisar"] == "ativar_conta":
        email_service.enviar_ativacao(r["email"], plano, auth.criar_link_token(r["email"], "senha", 7 * 24 * 60))
        return
    user = db.get_user_by_id(r["client_id"])
    atual = billing.assinatura_atual(user)
    token = auth.criar_link_token(user["email"], "confirmar", 24 * 60) if atual["confirmar_email"] else ""
    antigo = atual["outras_cobrancas"][0]["nome_plano"] if atual["outras_cobrancas"] else ""
    email_service.enviar_assinatura_ativa(user["email"], plano, token, antigo)


@app.post("/api/webhooks/create-user")
@limiter.limit("300/minute", key_func=get_client_ip)
async def webhook_kiwify(request: Request, tarefas: BackgroundTasks, signature: str = Query("", max_length=200)):
    """
    Eventos da Kiwify. Só vale o que vier assinado com o token do webhook (HMAC-SHA1 em ?signature=). Uma
    resposta diferente de 2xx faz a Kiwify tentar de novo.
    """
    corpo = await request.body()
    if not billing.tokens_do_webhook():
        logger.critical("[Pagamentos] Evento recebido, mas KIWIFY_WEBHOOK_TOKEN não está configurado.")
        raise HTTPException(503, "Webhook não configurado.")
    if not billing.assinatura_valida(corpo, signature):
        await run_in_threadpool(_auditar_falha, request, "kiwify", "WEBHOOK_KIWIFY")
        raise HTTPException(401, "Assinatura inválida.")
    try:
        payload = json.loads(corpo)
    except ValueError:
        raise HTTPException(400, "Corpo inválido.")
    if not isinstance(payload, dict):
        raise HTTPException(400, "Corpo inválido.")

    r = await run_in_threadpool(billing.processar_evento, payload)
    logger.info("[Pagamentos] %s → %s", str(payload.get("webhook_event_type"))[:60], r["resultado"])
    if r["resultado"] == "plano_nao_identificado":
        raise HTTPException(422, "Plano não identificado: configure KIWIFY_PRODUCT_MAP e reenvie este evento.")
    if r["resultado"] not in ("ignorado", "duplicado"):
        _auditar(tarefas, request, "kiwify", "WEBHOOK_KIWIFY", r.get("client_id") or "sem_conta",
                 json.dumps({"evento": payload.get("webhook_event_type"), "pedido": payload.get("order_id"),
                             "resultado": r["resultado"], "plano": r.get("plano")}, ensure_ascii=False)[:500])
    if r.get("avisar"):
        tarefas.add_task(_avisar_compra, r)
    return {"status": "ok", "resultado": r["resultado"]}


# ══════════════════════════════════════════════════════════════════════════════
# IA (SÓ ASSINANTES)
# ══════════════════════════════════════════════════════════════════════════════

_executor_ia = ThreadPoolExecutor(max_workers=8, thread_name_prefix="ia")
_em_andamento: Dict[str, Future] = {}


def _iniciar_tarefa_ia(client_id: str, funcao: Callable, *args) -> dict:
    """Roda em segundo plano: a IA pode levar mais tempo do que os proxies mantêm uma conexão aberta."""
    task_id = str(uuid.uuid4())
    if not db.create_ai_task(task_id, client_id):
        raise ErroUsuario("A IA ainda está trabalhando nos seus pedidos anteriores. Espere um deles terminar.", 429, "ia_ocupada")
    tarefa = _executor_ia.submit(_executar_tarefa_ia, task_id, funcao, *args)
    _em_andamento[task_id] = tarefa
    tarefa.add_done_callback(lambda _: _em_andamento.pop(task_id, None))
    return {"task_id": task_id, "status": "processing"}


def _encerrar_tarefas_ia(espera: float = 12) -> None:
    """Numa publicação nova, o servidor antigo ainda entrega as respostas que estão a caminho e avisa quem ficou sem."""
    tarefas = dict(_em_andamento)
    _executor_ia.shutdown(wait=False, cancel_futures=True)
    wait(tarefas.values(), timeout=espera)
    for task_id, tarefa in tarefas.items():
        if tarefa.cancelled() or not tarefa.done():
            db.complete_ai_task(task_id, "", "error", "O site foi atualizado no meio desta resposta. Envie de novo.")


def _executar_tarefa_ia(task_id: str, funcao: Callable, *args) -> None:
    try:
        db.complete_ai_task(task_id, json.dumps(funcao(*args), ensure_ascii=False))
    except ErroUsuario as e:
        db.complete_ai_task(task_id, "", "error", e.mensagem)
    except Exception:
        logger.exception("[IA] A tarefa %s falhou.", task_id)
        db.complete_ai_task(task_id, "", "error", "Algo deu errado ao gerar a resposta. Tente de novo.")


def _ler_tarefa(task_id: str, client_id: str) -> Dict[str, Any]:
    tarefa = db.get_ai_task(task_id, client_id)
    if not tarefa:
        raise NaoEncontrado("Tarefa não encontrada.")
    if tarefa["status"] == "completed":
        return {"status": "completed", "resultado": json.loads(tarefa["result"])}
    if tarefa["status"] == "error":
        return {"status": "error", "error": tarefa["error"]}
    return {"status": "processing"}


@app.get("/api/ia/tarefa/{task_id}")
def situacao_da_tarefa(task_id: str, user: Usuario):
    return _ler_tarefa(task_id, user["client_id"])


# ── Chat ──────────────────────────────────────────────────────────────────────────────────────────────────────

_ID_LIVRE = r"^[A-Za-z0-9_\-]{1,80}$"


def _texto_para_ia(texto: str) -> str:
    texto = texto.strip()
    if not texto:
        raise HTTPException(400, "Escreva uma mensagem.")
    protect_ai_route(texto)
    return texto


class ChatRequest(BaseModel):
    message: str = Field(max_length=4000)
    session_id: str = Field(pattern=_ID_LIVRE)


@app.post("/api/chat")
@limiter.limit("10/minute")
def chat_endpoint(request: Request, req: ChatRequest, user: ComIA, tarefas: BackgroundTasks):
    """Enfileira a pergunta e devolve o task_id; a resposta sai em /api/chat/status e fica salva na conversa."""
    client_id = user["client_id"]
    mensagem = _texto_para_ia(req.message)
    dono = db.get_conversation_owner(req.session_id)
    if dono not in (None, client_id):
        raise NaoEncontrado("Conversa não encontrada.")
    if dono is None and db.count_conversations(client_id) >= MAX_CONVERSAS:
        raise ErroUsuario(f"Você chegou a {MAX_CONVERSAS} conversas salvas. Apague algumas para criar outras.", 409, "limite_de_conversas")
    tarefa = _iniciar_tarefa_ia(client_id, agent.responder, client_id, req.session_id, mensagem)
    _auditar(tarefas, request, client_id, "CHAT_MESSAGE", tarefa["task_id"])
    return tarefa


@app.get("/api/chat/status/{task_id}")
def chat_status(task_id: str, user: Usuario):
    tarefa = _ler_tarefa(task_id, user["client_id"])
    if tarefa["status"] == "completed":
        return {"status": "completed", **tarefa["resultado"]}
    return tarefa


@app.get("/api/chat/conversas/{client_id}")
def get_conversas(client_id: str, user: Usuario):
    _so_o_dono(client_id, user)
    return {"conversations": db.get_user_conversations(client_id)}


@app.get("/api/chat/conversa/{conv_id}")
def get_conversa(conv_id: str, user: Usuario):
    conversa = db.get_conversation(conv_id, user["client_id"])
    if not conversa:
        raise NaoEncontrado("Conversa não encontrada.")
    return conversa


@app.delete("/api/chat/conversa/{conv_id}")
@limiter.limit("30/minute")
def delete_conversa(conv_id: str, request: Request, user: Usuario, tarefas: BackgroundTasks):
    if not db.delete_conversation(conv_id, user["client_id"]):
        raise NaoEncontrado("Conversa não encontrada.")
    _auditar(tarefas, request, user["client_id"], "DELETE_CONVERSATION", conv_id)
    return {"status": "ok"}


# ── Relatórios ────────────────────────────────────────────────────────────────────────────────────────────────

class DoisLadosRequest(BaseModel):
    ticker: str = Field(max_length=20)
    novo: bool = False


class RaioXRequest(BaseModel):
    novo: bool = False


class ComparacaoIARequest(BaseModel):
    tickers: str = Field(max_length=60)
    novo: bool = False


@app.post("/api/ia/dois-lados")
@limiter.limit("10/minute")
def ia_dois_lados(request: Request, req: DoisLadosRequest, user: ComIA):
    ticker = market_data.normalizar_ticker(req.ticker, somente_b3=True)
    return _iniciar_tarefa_ia(user["client_id"], relatorios_ia.dois_lados, user["client_id"], ticker, req.novo)


@app.post("/api/ia/raio-x")
@limiter.limit("10/minute")
def ia_raio_x(request: Request, req: RaioXRequest, user: ComIA):
    return _iniciar_tarefa_ia(user["client_id"], relatorios_ia.raio_x, user["client_id"], req.novo)


@app.post("/api/ia/comparacao")
@limiter.limit("10/minute")
def ia_comparacao(request: Request, req: ComparacaoIARequest, user: ComIA):
    tickers = ",".join(market_data.normalizar_lista(req.tickers, 2, 2))
    return _iniciar_tarefa_ia(user["client_id"], relatorios_ia.leitura_da_comparacao, user["client_id"], tickers, req.novo)


@app.get("/api/ia/relatorios")
def listar_relatorios(user: Assinante, tipo: Literal["dois_lados", "raio_x", "comparacao"]):
    return {"relatorios": db.list_reports(user["client_id"], tipo)}


@app.get("/api/ia/relatorios/{report_id}")
def abrir_relatorio(report_id: str, user: Assinante):
    """Reabrir um relatório não gasta cota."""
    relatorio = db.get_report(report_id, user["client_id"])
    if not relatorio:
        raise NaoEncontrado("Relatório não encontrado.")
    return relatorio


# ── Documentos com IA ─────────────────────────────────────────────────────────────────────────────────────────

# Ler um arquivo grande usa muita memória: no máximo dois ao mesmo tempo no servidor inteiro.
_vagas_de_leitura = threading.BoundedSemaphore(2)
_enviando: set = set()  # e um por vez por pessoa: cada espera ocupa uma vaga do servidor
_trava_de_envio = threading.Lock()


def _indexar(client_id: str, session_id: str, texto: str) -> None:
    try:
        documentos.indexar(client_id, session_id, texto)
    except Exception as e:  # a busca por palavras continua funcionando
        logger.warning("[Documentos] Indexação não concluída: %s", type(e).__name__)


@app.post("/api/paginas/upload")
@limiter.limit("10/minute")
def paginas_upload(request: Request, user: ComIA, file: UploadFile = File(...)):
    client_id = user["client_id"]
    if db.count_documents(client_id) >= documentos.MAX_DOCUMENTOS:
        raise ErroUsuario(f"Você chegou a {documentos.MAX_DOCUMENTOS} documentos. Apague algum para enviar outro.", 409, "limite_de_documentos")
    conteudo = file.file.read(ARQUIVO_MAX + 1)
    if len(conteudo) > ARQUIVO_MAX:
        raise ErroUsuario(f"O arquivo passa de {ARQUIVO_MAX // 1024 // 1024} MB.", 413)
    nome = _nome_limpo(re.split(r"[\\/]", file.filename or "")[-1]) or "documento"
    if len(file.filename or "") > 80 and "." in file.filename:  # o corte do nome não pode levar a extensão
        nome = f"{nome[:70]}.{file.filename.rsplit('.', 1)[-1][:8]}"
    with _trava_de_envio:
        if client_id in _enviando:
            raise ErroUsuario("Espere o arquivo anterior terminar de ser lido.", 409, "envio_em_andamento")
        _enviando.add(client_id)
    try:
        if not _vagas_de_leitura.acquire(timeout=20):
            raise ErroUsuario("Há muitos arquivos na fila agora. Tente de novo em um minuto.", 503)
        try:
            dados = extrair(conteudo, nome)
        finally:
            _vagas_de_leitura.release()
    finally:
        _enviando.discard(client_id)
    if not dados["texto"].strip():
        raise ErroUsuario("Não encontramos texto neste arquivo. Se for um PDF escaneado, ele só tem imagens.", 422)

    sid = str(uuid.uuid4())
    db.save_document_session(sid, client_id, nome, dados["info"], dados["texto"])
    _executor_ia.submit(_indexar, client_id, sid, dados["texto"])
    return {"session_id": sid, "filename": nome, "info": dados["info"], "preview": dados["texto"][:300], "cortado": dados["cortado"]}


@app.get("/api/paginas/cliente/{client_id}")
def get_paginas_cliente(client_id: str, user: Usuario):
    _so_o_dono(client_id, user)
    return {"documents": db.get_user_documents(client_id)}


@app.delete("/api/paginas/sessao/{session_id}")
@limiter.limit("30/minute")
def delete_pagina_sessao(session_id: str, request: Request, user: Usuario):
    if not db.delete_document_session(session_id, user["client_id"]):
        raise NaoEncontrado("Documento não encontrado.")
    return {"status": "ok"}


class TurnoDoDocumento(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=6000)


class PaginasChatPayload(BaseModel):
    session_id: str = Field(max_length=80)
    message: str = Field(max_length=2000)
    history: List[TurnoDoDocumento] = Field([], max_length=40)


@app.post("/api/paginas/chat")
@limiter.limit("15/minute")
def paginas_chat(request: Request, payload: PaginasChatPayload, user: ComIA):
    pergunta = _texto_para_ia(payload.message)
    return _iniciar_tarefa_ia(user["client_id"], documentos.responder, user["client_id"], payload.session_id, pergunta,
                              [t.model_dump() for t in payload.history])


# ══════════════════════════════════════════════════════════════════════════════
# ANÁLISES (GRÁTIS, SEM IA)
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/acao/{ticker}")
@limiter.limit("30/minute")
def get_stock_data(request: Request, ticker: str, user: Usuario, _=Depends(require_permission("analysis"))):
    """Indicadores fundamentalistas e últimas notícias."""
    return analises.indicadores(market_data.normalizar_ticker(ticker))


@app.get("/api/analise-tecnica/{ticker}")
@limiter.limit("30/minute")
def get_technical_analysis(request: Request, ticker: str, user: Usuario, period: Literal["1mo", "3mo", "6mo", "1y"] = "3mo",
                           _=Depends(require_permission("analysis"))):
    return analises.analise_tecnica(market_data.normalizar_ticker(ticker), period)


@app.get("/api/insights/{ticker}")
@limiter.limit("20/minute")
def get_insights(request: Request, ticker: str, user: Usuario, _=Depends(require_permission("insights"))):
    return analises.insights(market_data.normalizar_ticker(ticker))


@app.get("/api/backtesting/{ticker}")
@limiter.limit("20/minute")
def run_backtesting(
    request: Request, ticker: str, user: Usuario,
    period: Literal["1y", "2y", "5y"] = "2y",
    strategy: Literal["ma_crossover", "rsi", "bollinger", "buy_hold"] = "ma_crossover",
    fast_ma: int = Query(20, ge=2, le=100),
    slow_ma: int = Query(50, ge=5, le=250),
    rsi_period: int = Query(14, ge=2, le=50),
    rsi_oversold: int = Query(30, ge=5, le=50),
    rsi_overbought: int = Query(70, ge=50, le=95),
    bb_period: int = Query(20, ge=5, le=100),
    bb_std: float = Query(2.0, ge=0.5, le=4, allow_inf_nan=False),
    initial_capital: float = Query(10_000, ge=100, le=1_000_000_000, allow_inf_nan=False),
    commission: float = Query(0.001, ge=0, le=0.05, allow_inf_nan=False),
    _=Depends(require_permission("backtesting")),
):
    """Simula uma estratégia em dados históricos."""
    if strategy == "ma_crossover" and fast_ma >= slow_ma:
        raise HTTPException(400, "A média rápida precisa ter menos dias que a média lenta.")
    return analises.backtesting(market_data.normalizar_ticker(ticker), period, strategy, {
        "fast_ma": fast_ma, "slow_ma": slow_ma, "rsi_period": rsi_period, "rsi_oversold": rsi_oversold,
        "rsi_overbought": rsi_overbought, "bb_period": bb_period, "bb_std": bb_std,
        "initial_capital": initial_capital, "commission": commission,
    })


@app.get("/api/formula-magica")
@limiter.limit("15/minute")
def get_magic_formula(request: Request, user: Usuario, tickers: str = Query(max_length=200), _=Depends(require_permission("magic_formula"))):
    return analises.formula_magica(tickers)


@app.get("/api/comparar")
@limiter.limit("15/minute")
def compare_stocks(request: Request, user: Usuario, tickers: str = Query(max_length=60), _=Depends(require_permission("compare"))):
    """Números lado a lado. A explicação escrita pela IA é outra rota: /api/ia/comparacao."""
    return analises.comparar(tickers)


# ── Minha Carteira ────────────────────────────────────────────────────────────────────────────────────────────

class Posicao(BaseModel):
    ticker: str = Field(max_length=20)
    quantidade: float
    preco_medio: float
    meta: Optional[float] = None
    conferida: bool = False  # a pessoa editou ou conferiu esta posição agora


class CarteiraRequest(BaseModel):
    posicoes: List[Posicao] = Field(max_length=200)


class AporteRequest(BaseModel):
    aporte: float = Field(gt=0, le=1_000_000_000, allow_inf_nan=False)


@app.get("/api/carteira")
@limiter.limit("30/minute")
def ver_carteira(request: Request, user: Usuario, _=Depends(require_permission("portfolio"))):
    return carteira.resumo(db.get_positions(user["client_id"]))


@app.put("/api/carteira")
@limiter.limit("30/minute")
def salvar_carteira(request: Request, req: CarteiraRequest, user: Usuario, _=Depends(require_permission("portfolio"))):
    posicoes = carteira.validar_posicoes([p.model_dump() for p in req.posicoes])
    conferidas = {market_data.normalizar_ticker(p.ticker) for p in req.posicoes if p.conferida}
    db.replace_positions(user["client_id"], posicoes, conferidas)
    return carteira.resumo(db.get_positions(user["client_id"]))


@app.post("/api/carteira/aporte")
@limiter.limit("30/minute")
def dividir_aporte(request: Request, req: AporteRequest, user: Usuario, _=Depends(require_permission("portfolio"))):
    return carteira.dividir_aporte(db.get_positions(user["client_id"]), req.aporte)


@app.get("/api/preco-justo/{ticker}")
@limiter.limit("30/minute")
def preco_justo(request: Request, ticker: str, user: Usuario, _=Depends(require_permission("analysis"))):
    return carteira.dados_de_preco_justo(market_data.normalizar_ticker(ticker))


# ── Mercado (público: a página inicial e os simuladores funcionam sem login) ──────────────────────────────────

@app.get("/api/mercado/taxas")
@limiter.limit("60/minute")
def mercado_taxas(request: Request):
    return market_data.taxas()


@app.get("/api/mercado/altas-e-quedas")
@limiter.limit("60/minute")
def mercado_altas_e_quedas(request: Request):
    return market_data.altas_e_quedas()


# ══════════════════════════════════════════════════════════════════════════════
# ALERTAS E NOTIFICAÇÕES (GRÁTIS)
# ══════════════════════════════════════════════════════════════════════════════

_FAIXAS = {"price_drop": (0.1, 50, "%"), "price_rise": (0.1, 50, "%"), "volume_spike": (1, 50, "x"),
           "rsi_oversold": (1, 99, ""), "rsi_overbought": (1, 99, "")}


class Alerta(BaseModel):
    id: str | int
    ticker: str = Field(max_length=20)
    condition: Literal[CONDICOES]
    threshold: float = Field(allow_inf_nan=False)
    active: bool = True


class AlertSyncPayload(BaseModel):
    client_id: str
    alerts: List[Alerta] = Field(max_length=MAX_ALERTAS)


@app.get("/api/alertas")
def listar_alertas(user: Usuario):
    return {"alerts": db.get_alerts(user["client_id"])}


@app.post("/api/alertas/sync")
@limiter.limit("30/minute")
def sync_alerts_endpoint(request: Request, payload: AlertSyncPayload, user: Usuario, tarefas: BackgroundTasks,
                         _=Depends(require_permission("alerts"))):
    """Recebe a lista completa de alertas da tela de Configurações."""
    _so_o_dono(payload.client_id, user)
    alertas = []
    for a in payload.alerts:
        minimo, maximo, unidade = _FAIXAS[a.condition]
        ticker = market_data.normalizar_ticker(a.ticker)
        if not minimo <= a.threshold <= maximo:
            faixa = f"{minimo:g}{unidade} e {maximo:g}{unidade}".replace(".", ",")
            raise HTTPException(400, f"{ticker}: o limite do alerta deve ficar entre {faixa}.")
        alertas.append({**a.model_dump(), "id": str(a.id)[:80], "ticker": ticker})
    db.sync_alerts(user["client_id"], alertas)
    _auditar(tarefas, request, user["client_id"], "SYNC_ALERTS", novo=json.dumps({"count": len(alertas)}))
    return {"status": "ok", "synced": len(alertas)}


@app.get("/api/notificacoes/historico/{client_id}")
def get_notification_history(client_id: str, user: Usuario, limit: int = Query(30, ge=1, le=100), marcar_lidas: bool = False):
    """
    Avisos recentes. Só ficam como lidos quando a pessoa abre o sino (`marcar_lidas`): antes, carregar o
    site já marcava tudo, e quem estava fora quando o alerta disparou não ficava sabendo.
    """
    _so_o_dono(client_id, user)
    historico = db.get_history(client_id, limit)
    if marcar_lidas:
        db.mark_all_read(client_id)
    return {"notifications": historico, "total": len(historico)}


@app.post("/api/notificacoes/testar/{client_id}")
@limiter.limit("5/minute")
async def test_notification(client_id: str, request: Request, user: Usuario):
    _so_o_dono(client_id, user)
    aviso = {"client_id": client_id, "ticker": "TESTE", "title": "Alertas funcionando",
             "body": "Os avisos chegam aqui enquanto o InvestorIA estiver aberto.", "severity": "info", "condition": "test",
             "value": 0.0, "price": 0.0, "timestamp": datetime.now(timezone.utc).isoformat()}
    await run_in_threadpool(db.save_notification, aviso)
    await dispatch_notification(client_id, aviso)
    return {"status": "sent"}


@app.post("/api/notificacoes/verificar-agora")
@limiter.limit("5/minute")
async def run_monitor_now(request: Request, user: Usuario):
    """Confere agora os alertas desta pessoa."""
    return {"status": "ok", "dispatched": await check_all_alerts(user["client_id"])}


_DURACAO_DO_CANAL = 14 * 60  # menor que a validade do token: ao reconectar, a sessão é conferida de novo


@app.get("/api/notificacoes/stream/{client_id}")
@limiter.limit("30/minute")
async def notification_stream(client_id: str, request: Request, user: Usuario):
    """Notificações em tempo real (SSE). O token vai no cabeçalho: na URL, ele ficava gravado nos logs."""
    _so_o_dono(client_id, user)
    fila = abrir_canal(client_id)

    async def eventos():
        fim = asyncio.get_running_loop().time() + _DURACAO_DO_CANAL
        try:
            yield 'event: connected\ndata: {"status": "ok"}\n\n'
            while asyncio.get_running_loop().time() < fim:
                try:
                    aviso = await asyncio.wait_for(fila.get(), timeout=25)
                except asyncio.TimeoutError:
                    yield "event: ping\ndata: {}\n\n"  # evita que proxies fechem a conexão parada
                    continue
                if aviso is None:  # abas demais: esta cede a vez e só volta quando a pessoa olhar para ela
                    yield "event: substituido\ndata: {}\n\n"
                    return
                yield f"event: alert\ndata: {json.dumps(aviso, ensure_ascii=False, default=str)}\n\n"
        finally:
            fechar_canal(client_id, fila)

    return StreamingResponse(eventos(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ══════════════════════════════════════════════════════════════════════════════
# PERFIL
# ══════════════════════════════════════════════════════════════════════════════

_FOTO_MAX = 300 * 1024


def _foto_valida(foto: Optional[str]) -> Optional[str]:
    """Imagem enviada pela pessoa (data URL) ou foto do Google. Outro endereço serviria para rastrear quem abre."""
    if not foto:
        return None
    achado = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", foto)
    if achado:
        try:
            dados = base64.b64decode(achado.group(2), validate=True)
        except binascii.Error:
            dados = b""
        assinaturas = {"png": b"\x89PNG", "jpeg": b"\xff\xd8\xff", "webp": b"RIFF"}
        if dados.startswith(assinaturas[achado.group(1)]):
            if len(dados) <= _FOTO_MAX:
                return foto
            raise HTTPException(400, "A foto é grande demais: use uma imagem de até 300 KB.")
    endereco = urlsplit(foto)
    if endereco.scheme == "https" and (endereco.hostname or "").endswith(".googleusercontent.com"):
        return foto
    raise HTTPException(400, "Use uma foto em PNG, JPG ou WebP.")


@app.get("/api/perfil/{client_id}")
def get_perfil(client_id: str, user: Usuario):
    _so_o_dono(client_id, user)
    perfil = db.get_user_profile(client_id) or {}
    return {**{c: perfil.get(c) for c in ("client_id", "name", "email", "photo_url", "settings", "created_at")},
            "email_verificado": bool(perfil.get("email_verified")), "tem_senha": bool(perfil.get("password_hash"))}


class PerfilRequest(BaseModel):
    """Só o que a pessoa pode mudar. Plano e e-mail não estão aqui de propósito: antes, um `role` neste corpo criava um admin."""
    name: str = Field(max_length=200)
    photo_url: Optional[str] = Field(None, max_length=450_000)
    settings: Dict[str, Any] = {}


@app.post("/api/perfil/{client_id}")
@limiter.limit("20/minute")
def save_perfil(client_id: str, request: Request, req: PerfilRequest, user: Usuario, tarefas: BackgroundTasks,
                _=Depends(require_permission("settings"))):
    _so_o_dono(client_id, user)
    nome = _nome_limpo(req.name)
    if len(nome) < 2:
        raise HTTPException(400, "Informe o seu nome.")
    if len(json.dumps(req.settings)) > 5000:
        raise HTTPException(400, "Preferências grandes demais.")
    db.save_user_profile(client_id, nome, _foto_valida(req.photo_url), req.settings)
    _auditar(tarefas, request, client_id, "UPDATE_PROFILE")
    return {"status": "ok"}


# ══════════════════════════════════════════════════════════════════════════════
# ADMINISTRAÇÃO E SITE
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/status")
def root():
    return {"status": "InvestorIA API online"}


@app.get("/api/health")
async def health():
    """A hospedagem reinicia o servidor se isto não responder. É `async def` para responder mesmo com todas as vagas ocupadas."""
    return {"status": "ok"}


@app.get("/api/admin/system_dump")
def admin_honeypot(request: Request):
    """Armadilha: ninguém legítimo acessa isto. Sem limite de requisições de propósito, para registrar a varredura."""
    logger.critical("[HONEYPOT] Varredura detectada do IP %s", get_client_ip(request))
    raise HTTPException(403, "Acesso negado.")


@app.get("/api/admin/audit-logs")
@limiter.limit("30/minute")
def get_audit_logs_endpoint(
    request: Request, user: Usuario, actor_id: Optional[str] = Query(None, max_length=100), action: Optional[str] = Query(None, max_length=60),
    limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0, le=1_000_000), _=Depends(require_permission("*")),
):
    """Trilha de auditoria, só para administradores."""
    logs = db.get_audit_logs(actor_id=actor_id, action=action, limit=limit, offset=offset)
    return {"logs": logs, "total": len(logs)}


_DIST = Path(__file__).resolve().parent.parent / "dist"


class _Assets(StaticFiles):
    """O nome de cada arquivo muda quando o conteúdo muda: o navegador pode guardar para sempre."""

    def file_response(self, *args, **kwargs):
        resposta = super().file_response(*args, **kwargs)
        resposta.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resposta


app.mount("/assets", _Assets(directory=_DIST / "assets", check_dir=False), name="assets")


@app.get("/{caminho:path}")
def serve_react_app(caminho: str):
    """Arquivos do site; qualquer outro endereço devolve o index.html, e o React Router decide a página."""
    if caminho == "api" or caminho.startswith("api/"):
        raise HTTPException(404, "Rota não encontrada.")
    try:
        alvo = (_DIST / caminho).resolve()
        # Só dentro de dist/. Sem esta conferência, "/..%2f.env" baixava o arquivo com todas as chaves.
        if caminho and alvo.is_relative_to(_DIST) and alvo.is_file():
            return FileResponse(alvo)
    except (OSError, ValueError):
        pass
    if not (_DIST / "index.html").is_file():
        raise HTTPException(404, "O site ainda não foi compilado: rode `npm run build`.")
    return FileResponse(_DIST / "index.html", headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")), reload=False)
