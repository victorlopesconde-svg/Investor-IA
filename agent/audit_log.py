"""
audit_log.py
Módulo de Trilha de Auditoria (Pilar 6 — Ciber).
Registra ações do sistema com estrutura obrigatória:
timestamp, actor_id, action, resource_id, ip_address, status, old_value, new_value.
Gravação assíncrona via BackgroundTasks do FastAPI.
"""
import logging
import os
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


def log_action(
    actor_id: str,
    action: str,
    resource_id: str = "",
    ip_address: str = "",
    status: str = "success",
    old_value: Optional[str] = None,
    new_value: Optional[str] = None,
) -> None:
    """
    Registra uma ação no audit log.
    Projetado para ser chamado via BackgroundTasks (assíncrono).

    Parâmetros:
        actor_id:    Quem executou a ação (client_id do JWT)
        action:      O que foi feito (ex: LOGIN, UPDATE_PROFILE, DELETE_DOCUMENT)
        resource_id: Em qual recurso (ex: user_123, document_abc)
        ip_address:  IP de origem
        status:      "success" ou "failure"
        old_value:   Valor anterior (para reversões)
        new_value:   Valor novo
    """
    try:
        import notifications_db
        notifications_db.insert_audit_log(
            actor_id=actor_id,
            action=action,
            resource_id=resource_id,
            ip_address=ip_address,
            status=status,
            old_value=old_value,
            new_value=new_value,
        )
        logger.info(
            "[AuditLog] %s | actor=%s | action=%s | resource=%s | status=%s",
            datetime.now(timezone.utc).isoformat(),
            actor_id, action, resource_id, status,
        )
    except Exception as exc:
        # Audit log NUNCA deve derrubar a requisição principal
        logger.error("[AuditLog] Falha ao gravar audit log: %s", exc)


def _ip_valido(valor: str) -> str:
    import ipaddress
    try:
        return str(ipaddress.ip_address((valor or "").strip()))
    except ValueError:
        return ""


def get_client_ip(request) -> str:
    """
    IP real do cliente.

    O X-Forwarded-For NÃO é usado direto: os proxies só acrescentam valores a ele, então o
    primeiro item é o que o próprio cliente mandou. Quem confia nele deixa um atacante trocar
    de "IP" a cada tentativa e furar o limite de login.

    - No Render (atrás da Cloudflare) usa CF-Connecting-IP, que a Cloudflare sobrescreve.
    - CLIENT_IP_HEADER troca o cabeçalho para outra hospedagem.
    - TRUSTED_PROXY_HOPS=N usa o N-ésimo item do X-Forwarded-For contado do fim.
    - Sem nada disso, usa o IP da conexão.
    """
    cabecalho = os.getenv("CLIENT_IP_HEADER") or ("cf-connecting-ip" if os.getenv("RENDER") else "")
    if cabecalho:
        ip = _ip_valido(request.headers.get(cabecalho, ""))
        if ip:
            return ip
    try:
        saltos = int(os.getenv("TRUSTED_PROXY_HOPS", "0") or 0)
    except ValueError:
        saltos = 0
    if saltos > 0:
        partes = [p for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(partes) >= saltos:
            ip = _ip_valido(partes[-saltos])
            if ip:
                return ip
    if getattr(request, "client", None):
        return request.client.host
    return "desconhecido"
