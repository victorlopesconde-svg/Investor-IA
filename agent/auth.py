"""
auth.py
Módulo de Autenticação (Pilar 3 — Ciber).
JWT com RS256 (assinatura assimétrica), Access Token curto (15 min),
Refresh Token longo (7 dias) e hashing seguro de senhas com bcrypt.
"""
import hashlib
import hmac
import jwt
import bcrypt
import os
import re
import secrets
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.backends import default_backend

logger = logging.getLogger(__name__)

# ── Configuração ──────────────────────────────────────────────────────────────
ALGORITHM = "RS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15        # 15 minutos (Ciber recomenda curto)
REFRESH_TOKEN_EXPIRE_DAYS = 7           # 7 dias

_private_key = None
_public_key = None


def _load_keys():
    """Carrega ou gera par de chaves RSA para RS256."""
    global _private_key, _public_key

    if _private_key is not None:
        return

    # Painéis de hospedagem costumam guardar a quebra de linha do PEM como "\\n" literal.
    private_pem = os.getenv("RSA_PRIVATE_KEY", "").replace("\\n", "\n").strip()
    public_pem = os.getenv("RSA_PUBLIC_KEY", "").replace("\\n", "\n").strip()

    if private_pem and public_pem:
        # Carrega das variáveis de ambiente
        _private_key = serialization.load_pem_private_key(
            private_pem.encode("utf-8"),
            password=None,
            backend=default_backend(),
        )
        _public_key = serialization.load_pem_public_key(
            public_pem.encode("utf-8"),
            backend=default_backend(),
        )
        logger.info("[Auth] Chaves RSA carregadas das variáveis de ambiente.")
    else:
        # Tenta carregar de arquivos
        keys_dir = os.path.join(os.path.dirname(__file__), "keys")
        priv_path = os.path.join(keys_dir, "private.pem")
        pub_path = os.path.join(keys_dir, "public.pem")

        if os.path.exists(priv_path) and os.path.exists(pub_path):
            with open(priv_path, "rb") as f:
                _private_key = serialization.load_pem_private_key(
                    f.read(), password=None, backend=default_backend(),
                )
            with open(pub_path, "rb") as f:
                _public_key = serialization.load_pem_public_key(
                    f.read(), backend=default_backend(),
                )
            logger.info("[Auth] Chaves RSA carregadas de %s", keys_dir)
        else:
            # Gera um novo par de chaves automaticamente
            logger.warning("[Auth] Nenhuma chave RSA encontrada. Gerando par de chaves...")
            generate_rsa_keys()
            logger.info("[Auth] Par de chaves RSA gerado em %s", keys_dir)


def generate_rsa_keys():
    """Gera par de chaves RSA-2048 e salva em agent/keys/."""
    global _private_key, _public_key

    key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
        backend=default_backend(),
    )

    _private_key = key
    _public_key = key.public_key()

    keys_dir = os.path.join(os.path.dirname(__file__), "keys")

    priv_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    pub_pem = _public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    try:
        os.makedirs(keys_dir, exist_ok=True)
        with open(os.path.join(keys_dir, "private.pem"), "wb") as f:
            f.write(priv_pem)
        with open(os.path.join(keys_dir, "public.pem"), "wb") as f:
            f.write(pub_pem)
    except OSError as e:
        # No contêiner o disco é só de leitura para o app: a chave vale até o próximo reinício.
        logger.critical("[Auth] Não foi possível salvar as chaves RSA (%s). Configure RSA_PRIVATE_KEY e RSA_PUBLIC_KEY.", e)


# ── Senhas ────────────────────────────────────────────────────────────────────

SENHA_MIN = 8
SENHA_MAX_BYTES = 72  # limite do bcrypt: o que passa disso seria ignorado (ou daria erro)

# As senhas que aparecem primeiro em qualquer ataque de dicionário.
_SENHAS_COMUNS = {
    "12345678", "123456789", "1234567890", "password1", "password123", "senha123", "senha1234",
    "qwerty123", "abc12345", "abcd1234", "1q2w3e4r", "11111111", "00000000", "admin123", "mudar123",
    "brasil123", "investidor1", "investoria1", "investoria123", "102030405", "87654321", "a1b2c3d4",
}


def erro_de_senha(senha: str, email: str = "") -> Optional[str]:
    """Retorna a mensagem do problema, ou None se a senha for aceitável."""
    if len(senha) < SENHA_MIN:
        return f"A senha deve ter no mínimo {SENHA_MIN} caracteres."
    if len(senha.encode("utf-8")) > SENHA_MAX_BYTES:
        return f"A senha deve ter no máximo {SENHA_MAX_BYTES} caracteres."
    if not any(c.isdigit() for c in senha) or not any(c.isalpha() for c in senha):
        return "A senha deve ter pelo menos 1 letra e 1 número."
    if senha.lower() in _SENHAS_COMUNS:
        return "Essa senha é muito comum e fácil de adivinhar. Escolha outra."
    usuario = email.split("@")[0].lower()
    if len(usuario) >= 4 and usuario in senha.lower():
        return "A senha não pode conter o seu e-mail."
    return None


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica uma senha contra o hash bcrypt."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8")[:SENHA_MAX_BYTES], hashed_password.encode("utf-8"))
    except Exception:
        return False


def get_password_hash(password: str) -> str:
    """Gera hash bcrypt de uma senha."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


# Comparado quando a conta não existe: sem isso, a resposta mais rápida revelaria quais e-mails têm conta.
_HASH_FALSO = bcrypt.hashpw(secrets.token_bytes(16), bcrypt.gensalt()).decode("utf-8")


def conferir_login(senha: str, hash_salvo: Optional[str]) -> bool:
    """Gasta o mesmo tempo exista ou não a conta (ou a senha, no caso de conta só Google)."""
    if not hash_salvo:
        verify_password(senha, _HASH_FALSO)
        return False
    return verify_password(senha, hash_salvo)


# ── E-mail ────────────────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]{1,64}@(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")


def email_valido(email: str) -> bool:
    return len(email) <= 254 and ".." not in email and bool(_EMAIL_RE.match(email))


# ── Links de uso único ────────────────────────────────────────────────────────

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def criar_link_token(email: str, finalidade: str, minutos: int) -> str:
    """Cria o token de um link de e-mail ('confirmar' ou 'senha'). O banco guarda só o hash."""
    import notifications_db
    token = secrets.token_urlsafe(32)
    notifications_db.save_auth_token(_hash_token(token), email, finalidade, minutos)
    return token


def email_do_link(token: str, finalidade: str) -> Optional[str]:
    """E-mail a que o token pertence, sem consumi-lo. None se ele for inválido, vencido ou já usado."""
    import notifications_db
    if not token or len(token) > 200:
        return None
    return notifications_db.read_auth_token(_hash_token(token), finalidade)


def usar_link_token(token: str, finalidade: str) -> Optional[str]:
    """Consome o token (vale uma vez) e devolve o e-mail a que ele pertence."""
    import notifications_db
    if not token or len(token) > 200:
        return None
    return notifications_db.consume_auth_token(_hash_token(token), finalidade)


# ── Access Token (RS256, 15 min) ──────────────────────────────────────────────

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Cria um JWT Access Token assinado com RS256.
    Payload contém: sub (email), client_id, role, exp, iat, jti.
    """
    _load_keys()

    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))

    to_encode.update({
        "exp": expire,
        "iat": now,
        "jti": secrets.token_hex(16),
        "type": "access",
    })

    encoded_jwt = jwt.encode(to_encode, _private_key, algorithm=ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> Optional[Dict]:
    """Decodifica e valida um Access Token RS256."""
    _load_keys()
    try:
        payload = jwt.decode(token, _public_key, algorithms=[ALGORITHM])
        if payload.get("type") != "access":
            return None
        return payload
    except jwt.ExpiredSignatureError:
        logger.debug("[Auth] Access token expirado.")
        return None
    except jwt.PyJWTError as e:
        logger.debug("[Auth] Erro ao decodificar access token: %s", e)
        return None


# ── Refresh Token (opaco + hash no banco, 7 dias, trocado a cada uso) ─────────

# Duas abas renovando ao mesmo tempo usam o mesmo cookie: a segunda chega logo depois da troca.
_TOLERANCIA_ROTACAO = timedelta(seconds=60)


def create_refresh_token(client_id: str, family_id: Optional[str] = None) -> tuple[str, str]:
    """
    Cria um Refresh Token opaco (random hex de 64 chars).
    Retorna (token_raw, token_id) para enviar ao client e persistir no banco.
    O hash do token é salvo no banco, não o token raw.
    """
    import notifications_db

    token_raw = secrets.token_hex(32)
    token_id = secrets.token_hex(16)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)).isoformat()
    notifications_db.save_refresh_token(token_id, client_id, _hash_token(token_raw), expires_at, family_id or token_id)
    return token_raw, token_id


def renovar_sessao(token_raw: str, token_id: str) -> tuple[Optional[str], Optional[tuple[str, str]]]:
    """
    Valida o refresh token e o troca por outro.
    Retorna (client_id, (novo_raw, novo_id)); o par é None quando outra aba acabou de trocar.
    Retorna (None, None) se a sessão não vale mais.

    Um token já trocado que reaparece depois da tolerância é sinal de cookie roubado: a sessão
    inteira é encerrada, para o ladrão e para o dono.
    """
    import notifications_db

    salvo = notifications_db.get_refresh_token(token_id)
    if not salvo or not hmac.compare_digest(_hash_token(token_raw), salvo["token_hash"]):
        return None, None

    agora = datetime.now(timezone.utc)
    expira = datetime.fromisoformat(salvo["expires_at"])
    if expira.tzinfo is None:
        expira = expira.replace(tzinfo=timezone.utc)
    if agora > expira:
        return None, None

    if not salvo["revoked"] and notifications_db.rotate_refresh_token(token_id):
        novo = create_refresh_token(salvo["client_id"], salvo.get("family_id") or token_id)
        return salvo["client_id"], novo

    trocado_em = (notifications_db.get_refresh_token(token_id) or {}).get("rotated_at")
    if trocado_em and agora - trocado_em <= _TOLERANCIA_ROTACAO:
        return salvo["client_id"], None
    if trocado_em:
        logger.warning("[Auth] Refresh token reutilizado: sessão encerrada por segurança (%s).", token_id[:6])
        notifications_db.revoke_refresh_family(token_id)
    return None, None


def encerrar_sessao(token_raw: str, token_id: str) -> Optional[str]:
    """Logout: revoga a sessão no banco. Exige o token inteiro, não só o id."""
    import notifications_db
    salvo = notifications_db.get_refresh_token(token_id)
    if not salvo or not hmac.compare_digest(_hash_token(token_raw or ""), salvo["token_hash"]):
        return None
    return notifications_db.revoke_refresh_family(token_id)
