"""
rbac.py
Quem pode usar o quê (Pilar 4 — Ciber).

Regra do produto: tudo que usa IA é exclusivo de assinantes (Pro e Elite); o resto é gratuito para
quem tem conta. A permissão "ia" é a única que separa os planos; Pro e Elite diferem na cota.
"""
import logging
from typing import Callable

from fastapi import HTTPException, Request

from erros import AssinaturaNecessaria

logger = logging.getLogger(__name__)

DEFAULT_ROLE = "free"

_GRATUITAS = {
    "analysis", "backtesting", "magic_formula", "compare", "insights", "market",
    "alerts", "portfolio", "settings", "conversations",
}

ROLES: dict[str, set[str]] = {
    "admin": {"*"},
    "elite": _GRATUITAS | {"ia"},
    "pro": _GRATUITAS | {"ia"},
    "free": _GRATUITAS,
}


def check_permission(plano: str, permission: str) -> bool:
    permissoes = ROLES.get(plano, set())
    return "*" in permissoes or permission in permissoes


def _usuario(request: Request) -> dict:
    # Preenchido por get_current_user (api.py), que deve vir ANTES na assinatura da rota.
    user = getattr(request.state, "current_user", None)
    if not user:
        raise HTTPException(status_code=401, detail="Faça login para continuar.")
    return user


def require_permission(permission: str) -> Callable:
    """Uso: Depends(require_permission("alerts")). Vale para recursos gratuitos e de administração."""
    if permission == "ia":
        raise ValueError("Para rotas com IA use Depends(exigir_ia), que também confere a cota.")

    def _check(request: Request) -> dict:
        user = _usuario(request)
        if not check_permission(user["plano"], permission):
            logger.warning("[RBAC] Acesso negado: user=%s plano=%s permissao=%s", user.get("client_id"), user["plano"], permission)
            raise HTTPException(status_code=403, detail="Você não tem permissão para acessar este recurso.")
        return user

    return _check


def exigir_assinatura(request: Request) -> dict:
    """Só para assinantes, sem gastar cota: reabrir um relatório já feito, por exemplo."""
    user = _usuario(request)
    if not check_permission(user["plano"], "ia"):
        raise AssinaturaNecessaria()
    return user


def exigir_ia(request: Request) -> dict:
    """
    Trava de TODA rota que usa IA: exige assinatura ativa (402) e saldo de cota (429).
    Ela roda antes do corpo da rota, então quem não assina não gera custo nenhum.
    """
    user = exigir_assinatura(request)
    from token_manager import verificar_cota
    verificar_cota(user["client_id"], user["plano"])
    return user
