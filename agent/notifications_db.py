"""
notifications_db.py
Camada única de banco (PostgreSQL) do InvestorIA.
Persiste:
  - users, refresh_tokens, auth_tokens, login_attempts (contas e sessões)
  - subscriptions, webhook_events (assinaturas vindas da Kiwify)
  - portfolio_positions (Minha Carteira) e ai_reports (relatórios de IA salvos)
  - alerts, alert_cooldowns, notification_history (alertas)
  - documents, document_chunks (Documentos com IA)
  - conversations, messages, ai_tasks (chat)
  - audit_logs (trilha de auditoria)

Regra de ouro: toda consulta a dado de cliente filtra por client_id. Buscar ou apagar só pelo id
do registro deixa um cliente mexer nos dados de outro.
"""
import contextlib
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

import psycopg
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL", "")

# Herança do SQLite: um lock global fazia todos os clientes esperarem na mesma fila, uma consulta por
# vez. O PostgreSQL já controla a concorrência, então ele virou um contexto vazio (mantido porque
# vários módulos ainda escrevem `with _lock:`).
_lock = contextlib.nullcontext()

_pool: Optional[ConnectionPool] = None
_pool_guard = threading.Lock()


class _Connection:
    """
    Fachada fina sobre o psycopg com a mesma superfície do sqlite3.Connection
    já usada em todo o projeto (execute/commit/close, com o retorno do execute
    expondo fetchone/fetchall). O close() devolve a conexão ao pool.
    """

    def __init__(self, raw: "psycopg.Connection", pool: ConnectionPool):
        self._raw = raw
        self._pool = pool

    def execute(self, sql: str, params=None):
        # O SQL do projeto usa placeholders '?' (herança do SQLite); psycopg usa '%s'.
        sql = sql.replace("?", "%s")
        if params:
            return self._raw.execute(sql, tuple(params))
        # Sem parâmetros o psycopg aceita vários statements num único execute
        # (é o que o init_db precisa para rodar o bloco inteiro de DDL).
        return self._raw.execute(sql)

    def commit(self) -> None:
        self._raw.commit()

    def rollback(self) -> None:
        self._raw.rollback()

    def close(self) -> None:
        raw, self._raw = self._raw, None
        if raw is None:
            return
        try:
            if not raw.closed and raw.info.transaction_status != TransactionStatus.IDLE:
                raw.rollback()  # leitura deixa a transação aberta; nada pendente volta ao pool
        finally:
            self._pool.putconn(raw)


def _preparar_conexao(conn) -> None:
    """
    As datas em texto saem de to_char(now(), ...): sem o fuso fixo, dependeriam do servidor de banco.
    As conexões são poucas: sem um limite, algumas consultas presas parariam o site inteiro.
    """
    conn.execute("SET TIME ZONE 'UTC'")
    conn.execute("SET statement_timeout = '30s'")
    conn.commit()


def _get_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        with _pool_guard:
            if _pool is None:
                _pool = ConnectionPool(
                    DATABASE_URL,
                    min_size=1,
                    max_size=int(os.getenv("DB_POOL_MAX", "10")),
                    timeout=8,
                    # O padrão (300) espaça as tentativas em 1, 2, 4... 128 s: o banco voltava e o site seguia fora.
                    reconnect_timeout=6,
                    max_idle=300,
                    # se a máquina do banco sumir da rede sem avisar, a conexão cai em segundos, e não em minutos
                    kwargs={"row_factory": dict_row, "connect_timeout": 5, "tcp_user_timeout": 15_000,
                            "keepalives_idle": 30, "keepalives_interval": 5, "keepalives_count": 3},
                    configure=_preparar_conexao,
                    check=ConnectionPool.check_connection,  # descarta conexão derrubada pelo servidor
                    open=True,
                    name="investoria",
                )
    return _pool


def fechar_pool() -> None:
    """Chamado no encerramento da API."""
    global _pool
    with _pool_guard:
        if _pool is not None:
            _pool.close()
            _pool = None


def _connect() -> _Connection:
    if not DATABASE_URL:
        raise RuntimeError(
            "DATABASE_URL não configurada. O InvestorIA usa PostgreSQL — "
            "defina a variável no .env (dev) ou no painel do Render (produção)."
        )
    pool = _get_pool()
    return _Connection(pool.getconn(), pool)


@contextlib.contextmanager
def transacao():
    """
    Conexão com commit automático no fim e rollback se algo falhar:

        with transacao() as conn:
            conn.execute(...)
    """
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def normalizar_email(email: Optional[str]) -> str:
    """Ana@Exemplo.com e ana@exemplo.com são a mesma pessoa."""
    return (email or "").strip().lower()


def _esperar_banco(tentativas: int = 4) -> None:
    """O banco pode estar subindo junto com o site. Cada tentativa espera até 8 segundos."""
    for faltam in reversed(range(tentativas)):
        try:
            _connect().close()
            return
        except psycopg.OperationalError:
            if not faltam:
                d = psycopg.conninfo.conninfo_to_dict(DATABASE_URL)
                logger.critical("[Banco] Não consegui abrir o banco %s em %s:%s. O motivo está nas linhas acima; confira o DATABASE_URL.",
                                d.get("dbname"), d.get("host"), d.get("port", 5432))
                raise
            logger.warning("[Banco] Ainda sem conexão. Tentando de novo.")


def init_db() -> None:
    """Cria as tabelas se não existirem. Chamado no startup da API."""
    _esperar_banco()
    with _lock:
        conn = _connect()
        try:
            conn.execute("SET LOCAL statement_timeout = 0")
            # No deploy sem queda, a versão nova sobe com a antiga no ar: a trava impede
            # que as duas criem as tabelas ao mesmo tempo.
            conn.execute("SELECT pg_advisory_xact_lock(72710001)")
            conn.execute("""
                -- Tabelas Legadas de Alertas
                CREATE TABLE IF NOT EXISTS alerts (
                    id          TEXT PRIMARY KEY,
                    client_id   TEXT NOT NULL,
                    ticker      TEXT NOT NULL,
                    condition   TEXT NOT NULL,
                    threshold   DOUBLE PRECISION NOT NULL,
                    active      INTEGER DEFAULT 1,
                    created_at  TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
                );

                CREATE TABLE IF NOT EXISTS notification_history (
                    id          SERIAL PRIMARY KEY,
                    client_id   TEXT NOT NULL,
                    ticker      TEXT NOT NULL,
                    title       TEXT NOT NULL,
                    body        TEXT NOT NULL,
                    severity    TEXT DEFAULT 'info',
                    condition   TEXT,
                    value       DOUBLE PRECISION,
                    price       DOUBLE PRECISION,
                    sent_at     TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS'),
                    read        INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS alert_cooldowns (
                    alert_id    TEXT PRIMARY KEY,
                    last_fired  TEXT NOT NULL
                );

                -- Novas Tabelas: Usuários / Perfil
                CREATE TABLE IF NOT EXISTS users (
                    client_id     TEXT PRIMARY KEY,
                    name          TEXT,
                    email         TEXT UNIQUE,
                    password_hash TEXT,
                    role          TEXT,
                    photo_url     TEXT,
                    settings      TEXT,
                    created_at    TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
                );

                -- Nova Tabela: Filas de IA (Task Queue)
                CREATE TABLE IF NOT EXISTS ai_tasks (
                    task_id       TEXT PRIMARY KEY,
                    client_id     TEXT NOT NULL,
                    status        TEXT DEFAULT 'processing',
                    result        TEXT,
                    error         TEXT,
                    created_at    TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS'),
                    updated_at    TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
                );

                -- Novas Tabelas: Documentos (Páginas RAG)
                CREATE TABLE IF NOT EXISTS documents (
                    session_id   TEXT PRIMARY KEY,
                    client_id    TEXT NOT NULL,
                    filename     TEXT NOT NULL,
                    info         TEXT,
                    content_text TEXT NOT NULL,
                    uploaded_at  TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
                );

                -- Chunks com embeddings para RAG
                CREATE TABLE IF NOT EXISTS document_chunks (
                    id           SERIAL PRIMARY KEY,
                    session_id   TEXT NOT NULL,
                    chunk_index  INTEGER NOT NULL,
                    chunk_text   TEXT NOT NULL,
                    embedding    TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES documents(session_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_chunks_session ON document_chunks(session_id);

                -- Novas Tabelas: Chat
                -- updated_at/timestamp guardam epoch em milissegundos (Date.now() do
                -- frontend), que estoura o INTEGER de 4 bytes do Postgres — por isso BIGINT.
                CREATE TABLE IF NOT EXISTS conversations (
                    id          TEXT PRIMARY KEY,
                    client_id   TEXT NOT NULL,
                    title       TEXT NOT NULL,
                    updated_at  BIGINT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id              TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role            TEXT NOT NULL,
                    text            TEXT NOT NULL,
                    tickers         TEXT,
                    timestamp       BIGINT NOT NULL,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                -- Tabela Ciber: Refresh Tokens (Pilar 3)
                CREATE TABLE IF NOT EXISTS refresh_tokens (
                    token_id    TEXT PRIMARY KEY,
                    client_id   TEXT NOT NULL,
                    token_hash  TEXT NOT NULL,
                    expires_at  TEXT NOT NULL,
                    revoked     INTEGER DEFAULT 0,
                    created_at  TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
                );

                -- Tabela Ciber: Audit Logs (Pilar 6)
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id          SERIAL PRIMARY KEY,
                    timestamp   TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS'),
                    actor_id    TEXT NOT NULL,
                    action      TEXT NOT NULL,
                    resource_id TEXT,
                    ip_address  TEXT,
                    status      TEXT NOT NULL,
                    old_value   TEXT,
                    new_value   TEXT
                );

                -- Assinaturas. O plano de cada usuário é calculado a partir daqui a cada
                -- requisição (billing.py), então o acesso termina sozinho em access_until.
                -- client_id vazio = pagou mas ainda não criou conta: o vínculo é pelo e-mail.
                CREATE TABLE IF NOT EXISTS subscriptions (
                    id            SERIAL PRIMARY KEY,
                    provider_ref  TEXT UNIQUE NOT NULL,
                    client_id     TEXT,
                    email         TEXT NOT NULL,
                    plan          TEXT NOT NULL,
                    status        TEXT NOT NULL,
                    origin        TEXT NOT NULL DEFAULT 'kiwify',
                    access_until  TIMESTAMPTZ,
                    last_order_id TEXT,
                    plan_name     TEXT,
                    frequency     TEXT,
                    needs_review  INTEGER DEFAULT 0,
                    created_at    TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS'),
                    updated_at    TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
                );

                -- Cada evento da Kiwify é processado uma única vez (reenvio e replay são ignorados).
                CREATE TABLE IF NOT EXISTS webhook_events (
                    event_key       TEXT PRIMARY KEY,
                    event_type      TEXT,
                    order_id        TEXT,
                    subscription_id TEXT,
                    email           TEXT,
                    outcome         TEXT,
                    received_at     TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
                );

                -- Links de uso único: confirmar e-mail e definir senha. Só o hash é salvo.
                CREATE TABLE IF NOT EXISTS auth_tokens (
                    token_hash  TEXT PRIMARY KEY,
                    email       TEXT NOT NULL,
                    purpose     TEXT NOT NULL,
                    expires_at  TIMESTAMPTZ NOT NULL,
                    used        INTEGER DEFAULT 0,
                    created_at  TIMESTAMPTZ DEFAULT now()
                );

                CREATE TABLE IF NOT EXISTS login_attempts (
                    id          SERIAL PRIMARY KEY,
                    email       TEXT NOT NULL,
                    ip          TEXT,
                    created_at  TIMESTAMPTZ DEFAULT now()
                );

                -- Minha Carteira
                CREATE TABLE IF NOT EXISTS portfolio_positions (
                    client_id   TEXT NOT NULL,
                    ticker      TEXT NOT NULL,
                    quantity    DOUBLE PRECISION NOT NULL,
                    avg_price   DOUBLE PRECISION NOT NULL,
                    target_pct  DOUBLE PRECISION,
                    updated_at  TEXT DEFAULT to_char(now(), 'YYYY-MM-DD HH24:MI:SS'),
                    PRIMARY KEY (client_id, ticker)
                );

                -- Relatórios de IA já gerados: reabrir não gasta tokens de novo.
                CREATE TABLE IF NOT EXISTS ai_reports (
                    id          TEXT PRIMARY KEY,
                    client_id   TEXT NOT NULL,
                    kind        TEXT NOT NULL,
                    ref         TEXT NOT NULL,
                    content     TEXT NOT NULL,
                    created_at  TIMESTAMPTZ DEFAULT now()
                );

                CREATE TABLE IF NOT EXISTS app_meta (
                    key   TEXT PRIMARY KEY,
                    value TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_subs_client ON subscriptions(client_id);
                CREATE INDEX IF NOT EXISTS idx_subs_email ON subscriptions(email);
                CREATE INDEX IF NOT EXISTS idx_webhook_order ON webhook_events(order_id);
                CREATE INDEX IF NOT EXISTS idx_auth_tokens_email ON auth_tokens(email);
                CREATE INDEX IF NOT EXISTS idx_login_attempts ON login_attempts(email, created_at);
                CREATE INDEX IF NOT EXISTS idx_reports_client ON ai_reports(client_id, kind, created_at);
                CREATE INDEX IF NOT EXISTS idx_users_email_lower ON users (lower(email));

                -- Índices Otimizados
                CREATE INDEX IF NOT EXISTS idx_alerts_client ON alerts(client_id);
                CREATE INDEX IF NOT EXISTS idx_history_client ON notification_history(client_id);
                CREATE INDEX IF NOT EXISTS idx_docs_client ON documents(client_id);
                CREATE INDEX IF NOT EXISTS idx_conv_client ON conversations(client_id);
                CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id);
                CREATE INDEX IF NOT EXISTS idx_refresh_client ON refresh_tokens(client_id);
                CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_logs(actor_id);
                CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action);
                CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_logs(timestamp);
            """)
            # Migrações incrementais seguras para colunas de tokens
            for col, col_type in [("token_limit", "INTEGER DEFAULT 0"),
                                  ("tokens_used", "INTEGER DEFAULT 0"),
                                  ("token_reset_date", "TEXT"),
                                  ("email_verified", "INTEGER DEFAULT 0"),
                                  ("session_version", "INTEGER DEFAULT 0"),
                                  ("terms_accepted_at", "TEXT"),
                                  ("terms_version", "TEXT")]:
                conn.execute(f"ALTER TABLE users ADD COLUMN IF NOT EXISTS {col} {col_type}")
            # Rotação do refresh token: família da sessão e momento da troca
            conn.execute("ALTER TABLE refresh_tokens ADD COLUMN IF NOT EXISTS family_id TEXT")
            conn.execute("ALTER TABLE refresh_tokens ADD COLUMN IF NOT EXISTS rotated_at TIMESTAMPTZ")
            conn.commit()
        finally:
            conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# FUNÇÕES DE ALERTAS E NOTIFICAÇÕES (LEGADO MANTIDO INTACTO)
# ══════════════════════════════════════════════════════════════════════════════

def _id_alerta(client_id: str, alert_id: Any) -> str:
    """
    O id do alerta nasce no navegador (Date.now()), então dois clientes podem ter o mesmo. O prefixo
    com o client_id impede que o alerta de um sobrescreva o do outro.
    """
    bruto = str(alert_id or "")
    prefixo = f"{client_id}:"
    return bruto if bruto.startswith(prefixo) else prefixo + bruto


def sync_alerts(client_id: str, alerts: List[Dict]) -> None:
    """Substitui todos os alertas de um client_id pelos dados do frontend."""
    with transacao() as conn:
        conn.execute("DELETE FROM alerts WHERE client_id = ?", (client_id,))
        for a in alerts:
            conn.execute(
                """INSERT INTO alerts (id, client_id, ticker, condition, threshold, active)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO NOTHING""",
                (_id_alerta(client_id, a["id"]), client_id, a["ticker"], a["condition"],
                 float(a["threshold"]), 1 if a.get("active", True) else 0),
            )


def get_alerts(client_id: str) -> List[Dict]:
    """Alertas de um cliente, para as Configurações carregarem do servidor em qualquer aparelho."""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, ticker, condition, threshold, active FROM alerts WHERE client_id = ? ORDER BY created_at, id",
            (client_id,),
        ).fetchall()
    finally:
        conn.close()
    prefixo = f"{client_id}:"
    return [{"id": r["id"].removeprefix(prefixo), "ticker": r["ticker"], "condition": r["condition"],
             "threshold": r["threshold"], "active": bool(r["active"])} for r in rows]


def get_all_active_alerts(client_id: Optional[str] = None) -> List[Dict]:
    """Alertas ativos de todos os clientes ou, com client_id, só os dele."""
    conn = _connect()
    try:
        if client_id:
            rows = conn.execute("SELECT * FROM alerts WHERE active = 1 AND client_id = ?", (client_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM alerts WHERE active = 1").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def reservar_aviso(alert_id: str, intervalo_minutos: int) -> bool:
    """
    Marca o alerta como avisado agora, a não ser que ele já tenha avisado dentro do intervalo. True: pode avisar.
    É um comando só porque, numa publicação, o servidor que sai e o que entra passam alguns segundos juntos: com a
    pergunta e a marca separadas, os dois mandariam o mesmo aviso.
    """
    agora = datetime.now(timezone.utc).replace(tzinfo=None)
    with transacao() as conn:
        return conn.execute(
            """INSERT INTO alert_cooldowns (alert_id, last_fired) VALUES (?, ?)
               ON CONFLICT (alert_id) DO UPDATE SET last_fired = EXCLUDED.last_fired
               WHERE alert_cooldowns.last_fired <= ?
               RETURNING alert_id""",
            (alert_id, agora.isoformat(), (agora - timedelta(minutes=intervalo_minutos)).isoformat()),
        ).fetchone() is not None


def save_notification(notification: dict) -> None:
    """Persiste a notificação no histórico."""
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO notification_history
                   (client_id, ticker, title, body, severity, condition, value, price)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    notification.get("client_id", ""),
                    notification.get("ticker", ""),
                    notification.get("title", ""),
                    notification.get("body", ""),
                    notification.get("severity", "info"),
                    notification.get("condition", ""),
                    notification.get("value", 0),
                    notification.get("price", 0),
                ),
            )
            conn.commit()
        finally:
            conn.close()


def get_history(client_id: str, limit: int = 30) -> List[Dict]:
    """Retorna as últimas notificações de um client."""
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute(
                """SELECT * FROM notification_history
                   WHERE client_id = ?
                   ORDER BY sent_at DESC LIMIT ?""",
                (client_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def mark_all_read(client_id: str) -> None:
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE notification_history SET read = 1 WHERE client_id = ?",
                (client_id,),
            )
            conn.commit()
        finally:
            conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# NOVAS FUNÇÕES CRUD: USUÁRIOS / PERFIL
# ══════════════════════════════════════════════════════════════════════════════

def get_user_profile(client_id: str) -> Optional[Dict]:
    with _lock:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM users WHERE client_id = ?", (client_id,)).fetchone()
            if not row:
                return None
            res = dict(row)
            # Decripta e decodifica JSON de settings se existir (Pilar 5 — AES-256)
            if res.get("settings"):
                try:
                    from encryption import decrypt_field, is_encrypted
                    raw = res["settings"]
                    if is_encrypted(raw):
                        raw = decrypt_field(raw)
                    res["settings"] = json.loads(raw)
                except Exception:
                    try:
                        res["settings"] = json.loads(res["settings"])
                    except Exception:
                        pass
            return res
        finally:
            conn.close()


def save_user_profile(client_id: str, name: str, photo_url: Optional[str], settings: dict) -> None:
    """
    Atualiza só o que o usuário pode editar. Plano (role) e e-mail ficam de fora de propósito:
    quando vinham do corpo da requisição, qualquer pessoa virava admin salvando o próprio perfil.
    """
    settings_str = json.dumps(settings or {})
    try:
        from encryption import encrypt_field
        settings_str = encrypt_field(settings_str)
    except Exception:
        pass  # sem ENCRYPTION_KEY salva em texto: são só preferências de tela
    with transacao() as conn:
        conn.execute(
            "UPDATE users SET name = ?, photo_url = ?, settings = ? WHERE client_id = ?",
            (name, photo_url, settings_str, client_id),
        )


# ══════════════════════════════════════════════════════════════════════════════
# NOVAS FUNÇÕES CRUD: DOCUMENTOS / PÁGINAS RAG
# ══════════════════════════════════════════════════════════════════════════════

def save_document_session(session_id: str, client_id: str, filename: str, info: str, content_text: str) -> None:
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO documents
                   (session_id, client_id, filename, info, content_text)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (session_id) DO UPDATE SET
                       client_id    = EXCLUDED.client_id,
                       filename     = EXCLUDED.filename,
                       info         = EXCLUDED.info,
                       content_text = EXCLUDED.content_text""",
                (session_id, client_id, filename, info, content_text),
            )
            conn.commit()
        finally:
            conn.close()


def get_document_session(session_id: str, client_id: str) -> Optional[Dict]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM documents WHERE session_id = ? AND client_id = ?", (session_id, client_id)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_documents(client_id: str) -> List[Dict]:
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT session_id, filename, info, uploaded_at FROM documents WHERE client_id = ? ORDER BY uploaded_at DESC",
                (client_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def delete_document_session(session_id: str, client_id: str) -> bool:
    """Apaga o documento se ele for do cliente (os trechos somem junto, via ON DELETE CASCADE)."""
    with transacao() as conn:
        row = conn.execute(
            "DELETE FROM documents WHERE session_id = ? AND client_id = ? RETURNING session_id",
            (session_id, client_id),
        ).fetchone()
        return row is not None


def count_documents(client_id: str) -> int:
    conn = _connect()
    try:
        return conn.execute("SELECT COUNT(*) AS n FROM documents WHERE client_id = ?", (client_id,)).fetchone()["n"]
    finally:
        conn.close()


# ── RAG: Chunks e Embeddings ──────────────────────────────────────────────────

def save_document_chunks(session_id: str, chunks: list) -> None:
    """Persiste lista de (chunk_text, embedding_list) para um documento."""
    with _lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM document_chunks WHERE session_id = ?", (session_id,))
            for i, (text, embedding) in enumerate(chunks):
                conn.execute(
                    "INSERT INTO document_chunks (session_id, chunk_index, chunk_text, embedding) VALUES (?, ?, ?, ?)",
                    (session_id, i, text, json.dumps(embedding)),
                )
            conn.commit()
        finally:
            conn.close()


def get_document_chunks(session_id: str) -> list:
    """Retorna lista de (chunk_text, embedding_list) para busca por similaridade."""
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT chunk_text, embedding FROM document_chunks WHERE session_id = ? ORDER BY chunk_index",
                (session_id,),
            ).fetchall()
            return [(r["chunk_text"], json.loads(r["embedding"])) for r in rows]
        finally:
            conn.close()


def has_chunks(session_id: str) -> bool:
    """Verifica se o documento já tem chunks indexados."""
    with _lock:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM document_chunks WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return (row["cnt"] if row else 0) > 0
        finally:
            conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# NOVAS FUNÇÕES CRUD: CONVERSAS E MENSAGENS DO CHAT
# ══════════════════════════════════════════════════════════════════════════════

def get_user_conversations(client_id: str) -> List[Dict]:
    """Conversas do usuário, da mais recente para a mais antiga. As mensagens saem em get_conversation."""
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, title, updated_at FROM conversations WHERE client_id = ? ORDER BY updated_at DESC", (client_id,)
        ).fetchall()
        return [{"id": r["id"], "title": r["title"], "updatedAt": r["updated_at"]} for r in rows]
    finally:
        conn.close()


def get_conversation(conv_id: str, client_id: str) -> Optional[Dict]:
    """Uma conversa do próprio cliente com todas as mensagens, ou None."""
    conn = _connect()
    try:
        conversa = conn.execute(
            "SELECT id, title, updated_at FROM conversations WHERE id = ? AND client_id = ?", (conv_id, client_id)
        ).fetchone()
        if not conversa:
            return None
        rows = conn.execute(
            "SELECT id, role, text, tickers, timestamp FROM messages WHERE conversation_id = ? ORDER BY timestamp, id", (conv_id,)
        ).fetchall()
        return {
            "id": conversa["id"], "title": conversa["title"], "updatedAt": conversa["updated_at"],
            "messages": [{**r, "tickers": json.loads(r["tickers"] or "[]")} for r in rows],
        }
    finally:
        conn.close()


def get_conversation_owner(conv_id: str) -> Optional[str]:
    conn = _connect()
    try:
        row = conn.execute("SELECT client_id FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        return row["client_id"] if row else None
    finally:
        conn.close()


def save_exchange(conv_id: str, client_id: str, pergunta: str, resposta: str, tickers: List[str]) -> bool:
    """
    Guarda a pergunta e a resposta da IA, criando a conversa se for a primeira. Quem grava é o servidor: a
    resposta não se perde se a pessoa fechar a página. Devolve False se a conversa for de outro cliente.
    """
    agora = int(datetime.now(timezone.utc).timestamp() * 1000)
    titulo = " ".join(pergunta.split())
    titulo = titulo if len(titulo) <= 60 else titulo[:57] + "..."
    with transacao() as conn:
        dono = conn.execute(
            """INSERT INTO conversations (id, client_id, title, updated_at) VALUES (?, ?, ?, ?)
               ON CONFLICT (id) DO UPDATE SET updated_at = EXCLUDED.updated_at
               WHERE conversations.client_id = EXCLUDED.client_id
               RETURNING id""",
            (conv_id, client_id, titulo, agora),
        ).fetchone()
        if not dono:
            return False
        for quando, papel, texto, codigos in ((agora - 1, "user", pergunta, []), (agora, "ai", resposta, tickers)):
            conn.execute(
                "INSERT INTO messages (id, conversation_id, role, text, tickers, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                (str(uuid.uuid4()), conv_id, papel, texto, json.dumps(codigos), quando),
            )
        return True


def get_recent_messages(conv_id: str, client_id: str, limit: int = 12) -> List[Dict]:
    """Últimas mensagens de uma conversa do próprio cliente, em ordem cronológica (contexto do chat)."""
    conn = _connect()
    try:
        rows = conn.execute(
            """SELECT m.role, m.text FROM messages m
               JOIN conversations c ON c.id = m.conversation_id
               WHERE c.id = ? AND c.client_id = ?
               ORDER BY m.timestamp DESC, m.id DESC LIMIT ?""",
            (conv_id, client_id, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]
    finally:
        conn.close()


def count_conversations(client_id: str) -> int:
    conn = _connect()
    try:
        return conn.execute("SELECT COUNT(*) AS n FROM conversations WHERE client_id = ?", (client_id,)).fetchone()["n"]
    finally:
        conn.close()


def delete_conversation(conv_id: str, client_id: str) -> bool:
    """Apaga a conversa se ela for do cliente (as mensagens somem junto, via ON DELETE CASCADE)."""
    with transacao() as conn:
        row = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND client_id = ? RETURNING id", (conv_id, client_id)
        ).fetchone()
        return row is not None


# ══════════════════════════════════════════════════════════════════════════════
# FUNÇÕES DE AUTENTICAÇÃO E TAREFAS DA IA
# ══════════════════════════════════════════════════════════════════════════════

def get_user_by_email(email: str) -> Optional[Dict]:
    """Busca sem diferenciar maiúsculas (contas antigas podem ter sido salvas com o e-mail misto)."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE lower(email) = ? ORDER BY created_at LIMIT 1", (normalizar_email(email),)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_id(client_id: str) -> Optional[Dict]:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM users WHERE client_id = ?", (client_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_user(client_id: str, name: str, email: str, password_hash: str, *, email_verified: bool,
                photo_url: Optional[str] = None, terms_version: Optional[str] = None) -> bool:
    """
    Cria a conta, sempre no plano gratuito (assinatura vem da tabela subscriptions).
    Retorna False se o e-mail já existir.
    """
    with transacao() as conn:
        row = conn.execute(
            """INSERT INTO users (client_id, name, email, password_hash, role, photo_url, tokens_used,
                                  email_verified, terms_version, terms_accepted_at)
               VALUES (?, ?, ?, ?, 'free', ?, 0, ?, ?,
                       CASE WHEN ?::text IS NULL THEN NULL ELSE to_char(now(), 'YYYY-MM-DD HH24:MI:SS') END)
               ON CONFLICT (email) DO NOTHING RETURNING client_id""",
            (client_id, name, normalizar_email(email), password_hash, photo_url,
             1 if email_verified else 0, terms_version, terms_version),
        ).fetchone()
        return row is not None


def set_password(client_id: str, password_hash: str, *, verify_email: bool = False) -> None:
    """Troca a senha e derruba todas as sessões abertas (inclusive as de um invasor)."""
    with transacao() as conn:
        conn.execute(
            """UPDATE users SET password_hash = ?, session_version = COALESCE(session_version, 0) + 1,
                                email_verified = CASE WHEN ? = 1 THEN 1 ELSE email_verified END
               WHERE client_id = ?""",
            (password_hash, 1 if verify_email else 0, client_id),
        )
        conn.execute("UPDATE refresh_tokens SET revoked = 1 WHERE client_id = ?", (client_id,))


def mark_email_verified(client_id: str) -> None:
    with transacao() as conn:
        conn.execute("UPDATE users SET email_verified = 1 WHERE client_id = ?", (client_id,))


def set_photo_if_empty(client_id: str, photo_url: str) -> None:
    with transacao() as conn:
        conn.execute(
            "UPDATE users SET photo_url = ? WHERE client_id = ? AND COALESCE(photo_url, '') = ''",
            (photo_url, client_id),
        )


# ── Tentativas de login (trava contra força bruta) ────────────────────────────

def register_failed_login(email: str, ip: str) -> None:
    with transacao() as conn:
        conn.execute("INSERT INTO login_attempts (email, ip) VALUES (?, ?)", (normalizar_email(email), ip))


def count_failed_logins(email: str, ip: str, minutes: int) -> tuple[int, int]:
    """(falhas deste e-mail vindas deste IP, falhas deste e-mail vindas de qualquer IP)."""
    conn = _connect()
    try:
        row = conn.execute(
            """SELECT COUNT(*) FILTER (WHERE ip = ?) AS do_ip, COUNT(*) AS total FROM login_attempts
               WHERE email = ? AND created_at > now() - make_interval(mins => ?)""",
            (ip, normalizar_email(email), minutes),
        ).fetchone()
        return row["do_ip"], row["total"]
    finally:
        conn.close()


def clear_failed_logins(email: str) -> None:
    with transacao() as conn:
        conn.execute("DELETE FROM login_attempts WHERE email = ?", (normalizar_email(email),))


# ── Links de uso único (confirmar e-mail, definir senha) ──────────────────────

def save_auth_token(token_hash: str, email: str, purpose: str, minutes: int) -> None:
    """Grava um link novo e invalida os anteriores do mesmo tipo."""
    with transacao() as conn:
        conn.execute(
            "UPDATE auth_tokens SET used = 1 WHERE email = ? AND purpose = ? AND used = 0",
            (normalizar_email(email), purpose),
        )
        conn.execute(
            """INSERT INTO auth_tokens (token_hash, email, purpose, expires_at)
               VALUES (?, ?, ?, now() + make_interval(mins => ?))""",
            (token_hash, normalizar_email(email), purpose, minutes),
        )


def read_auth_token(token_hash: str, purpose: str) -> Optional[str]:
    """E-mail do link, sem gastá-lo: a senha nova é conferida antes de o link ser usado."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT email FROM auth_tokens WHERE token_hash = ? AND purpose = ? AND used = 0 AND expires_at > now()",
            (token_hash, purpose),
        ).fetchone()
        return row["email"] if row else None
    finally:
        conn.close()


def consume_auth_token(token_hash: str, purpose: str) -> Optional[str]:
    """Usa o link e devolve o e-mail. Uma única instrução: dois cliques simultâneos não valem dois usos."""
    with transacao() as conn:
        row = conn.execute(
            """UPDATE auth_tokens SET used = 1
               WHERE token_hash = ? AND purpose = ? AND used = 0 AND expires_at > now()
               RETURNING email""",
            (token_hash, purpose),
        ).fetchone()
        return row["email"] if row else None


def count_recent_auth_tokens(email: str, purpose: str, minutes: int) -> int:
    conn = _connect()
    try:
        return conn.execute(
            """SELECT COUNT(*) AS n FROM auth_tokens
               WHERE email = ? AND purpose = ? AND created_at > now() - make_interval(mins => ?)""",
            (normalizar_email(email), purpose, minutes),
        ).fetchone()["n"]
    finally:
        conn.close()


def create_ai_task(task_id: str, client_id: str, max_running: int = 2) -> bool:
    """
    Abre uma tarefa de IA. Retorna False se o cliente já tiver `max_running` em andamento: a cota só é
    debitada no fim, então sem este limite dezenas de pedidos simultâneos passariam pela conferência.
    """
    with transacao() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (f"tarefa:{client_id}",))
        row = conn.execute(
            """INSERT INTO ai_tasks (task_id, client_id, status)
               SELECT ?, ?, 'processing' WHERE (
                   SELECT COUNT(*) FROM ai_tasks WHERE client_id = ? AND status = 'processing'
                      AND created_at >= to_char(now() - interval '5 minutes', 'YYYY-MM-DD HH24:MI:SS')) < ?
               RETURNING task_id""",
            (task_id, client_id, client_id, max_running),
        ).fetchone()
        return row is not None


def complete_ai_task(task_id: str, result: str, status: str = "completed", error: str = None) -> None:
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                """UPDATE ai_tasks
                   SET status = ?, result = ?, error = ?,
                       updated_at = to_char(now(), 'YYYY-MM-DD HH24:MI:SS')
                   WHERE task_id = ?""",
                (status, result, error, task_id)
            )
            conn.commit()
        finally:
            conn.close()


def get_ai_task(task_id: str, client_id: str) -> Optional[Dict]:
    """Tarefa do próprio cliente. Se o servidor reiniciou no meio, ela é encerrada após 5 minutos."""
    with transacao() as conn:
        conn.execute(
            """UPDATE ai_tasks SET status = 'error', error = 'A resposta demorou demais. Tente de novo.'
               WHERE task_id = ? AND client_id = ? AND status = 'processing'
                 AND created_at < to_char(now() - interval '5 minutes', 'YYYY-MM-DD HH24:MI:SS')""",
            (task_id, client_id),
        )
        row = conn.execute(
            "SELECT * FROM ai_tasks WHERE task_id = ? AND client_id = ?", (task_id, client_id)
        ).fetchone()
        return dict(row) if row else None


# ══════════════════════════════════════════════════════════════════════════════
# CIBER — REFRESH TOKENS (Pilar 3)
# ══════════════════════════════════════════════════════════════════════════════

def save_refresh_token(token_id: str, client_id: str, token_hash: str, expires_at: str, family_id: str) -> None:
    with transacao() as conn:
        conn.execute(
            """INSERT INTO refresh_tokens (token_id, client_id, token_hash, expires_at, family_id)
               VALUES (?, ?, ?, ?, ?)""",
            (token_id, client_id, token_hash, expires_at, family_id),
        )


def get_refresh_token(token_id: str) -> Optional[Dict]:
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM refresh_tokens WHERE token_id = ?", (token_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def rotate_refresh_token(token_id: str) -> bool:
    """Marca o token como trocado. False se outra aba trocou primeiro."""
    with transacao() as conn:
        row = conn.execute(
            "UPDATE refresh_tokens SET revoked = 1, rotated_at = now() WHERE token_id = ? AND revoked = 0 RETURNING token_id",
            (token_id,),
        ).fetchone()
        return row is not None


def revoke_refresh_family(token_id: str) -> Optional[str]:
    """Encerra a sessão inteira a que o token pertence. Retorna o client_id."""
    with transacao() as conn:
        row = conn.execute(
            "SELECT client_id, COALESCE(family_id, token_id) AS familia FROM refresh_tokens WHERE token_id = ?",
            (token_id,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE refresh_tokens SET revoked = 1, rotated_at = NULL WHERE family_id = ? OR token_id = ?",
            (row["familia"], token_id),
        )
        return row["client_id"]


def revoke_all_user_tokens(client_id: str) -> None:
    """Revoga todos os refresh tokens de um usuário (logout global)."""
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE refresh_tokens SET revoked = 1 WHERE client_id = ?", (client_id,)
            )
            conn.commit()
        finally:
            conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# CIBER — AUDIT LOGS (Pilar 6)
# ══════════════════════════════════════════════════════════════════════════════

def insert_audit_log(
    actor_id: str,
    action: str,
    resource_id: str = "",
    ip_address: str = "",
    status: str = "success",
    old_value: Optional[str] = None,
    new_value: Optional[str] = None,
) -> None:
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                """INSERT INTO audit_logs
                   (actor_id, action, resource_id, ip_address, status, old_value, new_value)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (actor_id, action, resource_id, ip_address, status, old_value, new_value),
            )
            conn.commit()
        finally:
            conn.close()


def get_audit_logs(
    actor_id: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> List[Dict]:
    with _lock:
        conn = _connect()
        try:
            query = "SELECT * FROM audit_logs WHERE 1=1"
            params: list = []

            if actor_id:
                query += " AND actor_id = ?"
                params.append(actor_id)
            if action:
                query += " AND action = ?"
                params.append(action)

            query += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])

            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# ══════════════════════════════════════════════════════════════════════════════
# MINHA CARTEIRA
# ══════════════════════════════════════════════════════════════════════════════

def get_positions(client_id: str) -> List[Dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT ticker, quantity, avg_price, target_pct, updated_at FROM portfolio_positions WHERE client_id = ? ORDER BY ticker",
            (client_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def replace_positions(client_id: str, positions: List[Dict], conferidas: Iterable[str] = ()) -> None:
    """
    Grava a carteira inteira de uma vez (a tela sempre envia a lista completa). Quem não mudou mantém a data
    da última edição, usada para achar desdobramentos posteriores; `conferidas` renova a data mesmo assim.
    """
    with transacao() as conn:
        antes = {r["ticker"]: r for r in conn.execute(
            "DELETE FROM portfolio_positions WHERE client_id = ? RETURNING ticker, quantity, avg_price, updated_at", (client_id,)
        ).fetchall()}
        for p in positions:
            velha = antes.get(p["ticker"])
            mesma = (velha and p["ticker"] not in conferidas and abs(velha["quantity"] - p["quantity"]) < 1e-6
                     and abs(velha["avg_price"] - p["avg_price"]) < 1e-4)
            conn.execute(
                """INSERT INTO portfolio_positions (client_id, ticker, quantity, avg_price, target_pct, updated_at)
                   VALUES (?, ?, ?, ?, ?, COALESCE(?, to_char(now(), 'YYYY-MM-DD HH24:MI:SS')))""",
                (client_id, p["ticker"], p["quantity"], p["avg_price"], p.get("target_pct"), velha["updated_at"] if mesma else None),
            )


# ══════════════════════════════════════════════════════════════════════════════
# RELATÓRIOS DE IA
# ══════════════════════════════════════════════════════════════════════════════

_MAX_RELATORIOS = 30  # por cliente e tipo; os mais antigos são descartados


def save_report(report_id: str, client_id: str, kind: str, ref: str, content: dict) -> None:
    with transacao() as conn:
        conn.execute(
            "INSERT INTO ai_reports (id, client_id, kind, ref, content) VALUES (?, ?, ?, ?, ?)",
            (report_id, client_id, kind, ref, json.dumps(content, ensure_ascii=False)),
        )
        conn.execute(
            """DELETE FROM ai_reports WHERE client_id = ? AND kind = ? AND id NOT IN (
                   SELECT id FROM ai_reports WHERE client_id = ? AND kind = ? ORDER BY created_at DESC LIMIT ?)""",
            (client_id, kind, client_id, kind, _MAX_RELATORIOS),
        )


def list_reports(client_id: str, kind: str) -> List[Dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT id, ref, created_at FROM ai_reports WHERE client_id = ? AND kind = ? ORDER BY created_at DESC",
            (client_id, kind),
        ).fetchall()
        return [{"id": r["id"], "ref": r["ref"], "criado_em": r["created_at"].isoformat()} for r in rows]
    finally:
        conn.close()


def get_report(report_id: str, client_id: str) -> Optional[Dict]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM ai_reports WHERE id = ? AND client_id = ?", (report_id, client_id)
        ).fetchone()
        if not row:
            return None
        return {"id": row["id"], "tipo": row["kind"], "ref": row["ref"],
                "criado_em": row["created_at"].isoformat(), "conteudo": json.loads(row["content"])}
    finally:
        conn.close()


def get_recent_report(client_id: str, kind: str, ref: str, hours: int) -> Optional[Dict]:
    """Relatório igual gerado há pouco: evita cobrar tokens do usuário duas vezes pela mesma análise."""
    conn = _connect()
    try:
        row = conn.execute(
            """SELECT id FROM ai_reports WHERE client_id = ? AND kind = ? AND ref = ?
               AND created_at > now() - make_interval(hours => ?) ORDER BY created_at DESC LIMIT 1""",
            (client_id, kind, ref, hours),
        ).fetchone()
    finally:
        conn.close()
    return get_report(row["id"], client_id) if row else None


# ══════════════════════════════════════════════════════════════════════════════
# LGPD — EXPORTAR E EXCLUIR A CONTA
# ══════════════════════════════════════════════════════════════════════════════

def export_user_data(client_id: str) -> Dict:
    """Tudo o que o sistema guarda sobre a pessoa, exceto segredos (hash de senha e tokens de sessão)."""
    perfil = get_user_profile(client_id) or {}
    for campo in ("password_hash", "session_version"):
        perfil.pop(campo, None)
    conn = _connect()
    try:
        def lista(sql, *params):
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

        email = normalizar_email(perfil.get("email"))
        return {
            "perfil": perfil,
            "assinaturas": lista(
                """SELECT plan, status, origin, access_until, plan_name, frequency, created_at FROM subscriptions
                   WHERE client_id = ? OR (client_id IS NULL AND email = ?)""", client_id, email),
            "carteira": lista("SELECT ticker, quantity, avg_price, target_pct, updated_at FROM portfolio_positions WHERE client_id = ?", client_id),
            "alertas": lista("SELECT ticker, condition, threshold, active, created_at FROM alerts WHERE client_id = ?", client_id),
            "notificacoes": lista("SELECT ticker, title, body, sent_at FROM notification_history WHERE client_id = ?", client_id),
            "conversas": lista(
                """SELECT c.title, m.role, m.text, m.timestamp FROM conversations c
                   JOIN messages m ON m.conversation_id = c.id WHERE c.client_id = ? ORDER BY c.id, m.timestamp""", client_id),
            "documentos": lista("SELECT filename, info, content_text, uploaded_at FROM documents WHERE client_id = ?", client_id),
            "relatorios_ia": lista("SELECT kind, ref, content, created_at FROM ai_reports WHERE client_id = ?", client_id),
            "registro_de_acessos": lista("SELECT action, ip_address, status, timestamp FROM audit_logs WHERE actor_id = ? ORDER BY id DESC LIMIT 500", client_id),
        }
    finally:
        conn.close()


def delete_user_account(client_id: str) -> None:
    """
    Apaga a conta e todo o conteúdo dela. Ficam só o registro de pagamento (sem vínculo com a conta) e
    os registros de acesso, que a lei obriga a guardar por um período.
    """
    with transacao() as conn:
        conn.execute("DELETE FROM alert_cooldowns WHERE alert_id IN (SELECT id FROM alerts WHERE client_id = ?)", (client_id,))
        # conversations e documents levam mensagens e trechos junto (ON DELETE CASCADE)
        for tabela in ("alerts", "notification_history", "portfolio_positions", "ai_reports", "ai_tasks",
                       "conversations", "documents", "refresh_tokens"):
            conn.execute(f"DELETE FROM {tabela} WHERE client_id = ?", (client_id,))
        conn.execute("DELETE FROM auth_tokens WHERE email = (SELECT lower(email) FROM users WHERE client_id = ?)", (client_id,))
        # Se a pessoa voltar a criar conta com o mesmo e-mail, a assinatura paga continua valendo.
        conn.execute("UPDATE subscriptions SET client_id = NULL WHERE client_id = ?", (client_id,))
        conn.execute("DELETE FROM users WHERE client_id = ?", (client_id,))


def limpar_dados_vencidos() -> Dict[str, int]:
    """Faxina diária (scheduler.py). Registros de acesso ficam 12 meses."""
    limpezas = {
        "login_attempts": "DELETE FROM login_attempts WHERE created_at < now() - interval '1 day' RETURNING 1",
        "auth_tokens": "DELETE FROM auth_tokens WHERE expires_at < now() - interval '1 day' RETURNING 1",
        "refresh_tokens": """DELETE FROM refresh_tokens
                             WHERE expires_at < to_char(now() - interval '1 day', 'YYYY-MM-DD"T"HH24:MI:SS') RETURNING 1""",
        "ai_tasks": """DELETE FROM ai_tasks
                       WHERE created_at < to_char(now() - interval '7 days', 'YYYY-MM-DD HH24:MI:SS') RETURNING 1""",
        "notification_history": """DELETE FROM notification_history
                                   WHERE sent_at < to_char(now() - interval '180 days', 'YYYY-MM-DD HH24:MI:SS') RETURNING 1""",
        "alert_cooldowns": "DELETE FROM alert_cooldowns WHERE alert_id NOT IN (SELECT id FROM alerts) RETURNING 1",
        "audit_logs": """DELETE FROM audit_logs
                         WHERE timestamp < to_char(now() - interval '12 months', 'YYYY-MM-DD HH24:MI:SS') RETURNING 1""",
    }
    resultado = {}
    for nome, sql in limpezas.items():
        with transacao() as conn:
            conn.execute("SET LOCAL statement_timeout = 0")
            resultado[nome] = len(conn.execute(sql).fetchall())
    return resultado
