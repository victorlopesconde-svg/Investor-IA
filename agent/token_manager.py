"""
token_manager.py
Cota mensal de tokens de IA de cada plano.

O limite vem do plano ATUAL (billing.py), não de um valor gravado no usuário: quando a assinatura
termina, a cota vira zero no mesmo instante.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

import notifications_db
from erros import CotaEsgotada

logger = logging.getLogger(__name__)

CICLO_DIAS = 30

# Tokens de IA por ciclo de 30 dias. O plano gratuito não tem IA.
ROLE_LIMITS = {
    "admin": 999_999_999,
    "elite": 15_000_000,
    "pro": 5_000_000,
    "free": 0,
}


def situacao_cota(user: Dict, plano: str) -> Dict[str, Any]:
    """Limite, consumo e data de renovação da cota, para a tela de assinatura."""
    limite = ROLE_LIMITS.get(plano, 0)
    renova_em = user.get("token_reset_date")
    usados = user.get("tokens_used") or 0
    if not renova_em or renova_em <= datetime.now(timezone.utc).isoformat():
        usados, renova_em = 0, None  # ciclo vencido: recomeça no próximo uso
    return {
        "limite": limite,
        "usados": min(usados, limite),
        "percentual": round(min(100.0, usados / limite * 100), 1) if limite else 0,
        "renova_em": renova_em,
    }


def verificar_cota(client_id: str, plano: str) -> None:
    """Abre um ciclo novo se o anterior venceu e lança CotaEsgotada se não houver saldo."""
    limite = ROLE_LIMITS.get(plano, 0)
    agora = datetime.now(timezone.utc)
    with notifications_db.transacao() as conn:
        # Datas em ISO/UTC no mesmo formato: a comparação de texto respeita a ordem do tempo.
        conn.execute(
            """UPDATE users SET tokens_used = 0, token_reset_date = ?
               WHERE client_id = ? AND (token_reset_date IS NULL OR token_reset_date <= ?)""",
            ((agora + timedelta(days=CICLO_DIAS)).isoformat(), client_id, agora.isoformat()),
        )
        linha = conn.execute(
            "SELECT COALESCE(tokens_used, 0) AS usados, token_reset_date FROM users WHERE client_id = ?", (client_id,)
        ).fetchone()
    if not linha or linha["usados"] >= limite:
        quando = datetime.fromisoformat(linha["token_reset_date"]).strftime("%d/%m/%Y") if linha else ""
        dica = " Se precisar de mais, o plano Elite tem o triplo da cota." if plano == "pro" else ""
        raise CotaEsgotada(f"Você usou toda a sua cota de IA deste ciclo. Ela renova em {quando}.{dica}")


def consume_tokens(client_id: str, tokens: int) -> None:
    """Debita os tokens usados. Uma falha aqui não pode derrubar a resposta que o usuário já recebeu."""
    if tokens <= 0:
        return
    try:
        with notifications_db.transacao() as conn:
            conn.execute(
                "UPDATE users SET tokens_used = COALESCE(tokens_used, 0) + ? WHERE client_id = ?", (tokens, client_id)
            )
    except Exception as e:
        logger.error("[TokenManager] Falha ao registrar consumo de tokens: %s", type(e).__name__)
