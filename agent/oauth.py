"""
oauth.py
Módulo SSO — Google OAuth (Pilar 2 — Ciber).
Valida tokens do Google Identity Services e cria/vincula usuários.
"""
import os
import logging
from typing import Optional, Dict

import httpx

logger = logging.getLogger(__name__)

GOOGLE_TOKEN_INFO_URL = "https://oauth2.googleapis.com/tokeninfo"


def google_client_id() -> str:
    """ID do OAuth do Google, ou vazio se o login com Google estiver desligado."""
    valor = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    return valor if valor.endswith(".apps.googleusercontent.com") else ""


def verify_google_token(id_token: str) -> Optional[Dict]:
    """
    Valida um id_token do Google usando a API tokeninfo.
    Retorna o payload do token (email, name, picture, etc.) ou None se inválido.
    """
    client_id = google_client_id()
    if not client_id:
        logger.error("[OAuth] GOOGLE_CLIENT_ID não configurado ou inválido.")
        return None

    try:
        response = httpx.get(GOOGLE_TOKEN_INFO_URL, params={"id_token": id_token}, timeout=10.0)

        if response.status_code != 200:
            logger.warning("[OAuth] Google tokeninfo retornou %d", response.status_code)
            return None

        payload = response.json()

        # Verifica se o token foi emitido para o nosso client_id
        if payload.get("aud") != client_id:
            logger.warning("[OAuth] Token não corresponde ao GOOGLE_CLIENT_ID esperado.")
            return None
        if payload.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
            logger.warning("[OAuth] Emissor inesperado no token do Google.")
            return None

        # Verifica se o email foi verificado
        if str(payload.get("email_verified")).lower() != "true":
            logger.warning("[OAuth] Email não verificado pelo Google.")
            return None

        return {
            "email": payload.get("email"),
            "name": payload.get("name", payload.get("email", "").split("@")[0]),
            "picture": payload.get("picture"),
            "google_sub": payload.get("sub"),
        }

    except Exception as exc:
        logger.error("[OAuth] Erro ao validar token do Google: %s", exc)
        return None


def get_or_create_user_from_google(google_payload: Dict, terms_version: str = "") -> Dict:
    """
    Busca ou cria um usuário com base no payload do Google (que já confirmou o e-mail).

    Conta nova nasce no plano gratuito: o plano pago vem só da assinatura (billing.py).

    Conta existente com e-mail NÃO confirmado: alguém pode ter criado a conta antes com o e-mail da
    vítima, esperando ela entrar com o Google para dividir o acesso. A senha antiga é apagada e as
    sessões abertas caem; quem provou ser dono do e-mail fica com a conta.
    """
    import uuid
    import notifications_db

    email = notifications_db.normalizar_email(google_payload["email"])
    existente = notifications_db.get_user_by_email(email)

    if existente is None:
        notifications_db.create_user(
            str(uuid.uuid4()), google_payload["name"][:80], email, "",  # sem senha: entra pelo Google
            email_verified=True, photo_url=google_payload.get("picture") or None, terms_version=terms_version or None,
        )
        return notifications_db.get_user_by_email(email)

    if not existente.get("email_verified"):
        if existente.get("password_hash"):
            logger.warning("[OAuth] Conta com e-mail não confirmado vinculada ao Google: senha anterior removida.")
            notifications_db.set_password(existente["client_id"], "", verify_email=True)
        else:
            notifications_db.mark_email_verified(existente["client_id"])
    if google_payload.get("picture"):
        notifications_db.set_photo_if_empty(existente["client_id"], google_payload["picture"])
    return notifications_db.get_user_by_email(email)
