import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr, ValidationError
import logging


# Mude ao alterar os Termos de Uso ou a Política de Privacidade: fica gravado qual versão cada pessoa aceitou.
VERSAO_DOS_TERMOS = "2026-12"


def em_producao() -> bool:
    """True no Render (que define RENDER sozinho) ou com APP_ENV=producao."""
    return bool(os.getenv("RENDER")) or os.getenv("APP_ENV", "").strip().lower() in ("producao", "production", "prod")


def url_do_app() -> str:
    """
    URL pública do site, usada nos links enviados por e-mail.
    Vem sempre de configuração, nunca do cabeçalho Host da requisição: do contrário,
    um atacante faria o sistema enviar links de redefinição de senha para o site dele.
    """
    for nome in ("APP_URL", "RENDER_EXTERNAL_URL"):
        valor = os.getenv(nome, "").strip().rstrip("/")
        if valor:
            return valor
    return "http://localhost:5173"


def origens_permitidas() -> list[str]:
    """Origens do CORS. Em produção não libera localhost por padrão."""
    configuradas = [o.strip().rstrip("/") for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if configuradas:
        return configuradas
    if em_producao():
        return [url_do_app()]
    return [f"http://{host}:{porta}" for host in ("localhost", "127.0.0.1") for porta in (5173, 5174)]


class Settings(BaseSettings):
    """
    Validador de Variáveis de Ambiente (Cloud Security).
    Garante que a aplicação não inicie se estiver faltando configurações críticas,
    falhando de forma segura (Fail-Safe) em vez de expor erros em tempo de execução.
    """
    openai_api_key: SecretStr | None = None
    chatgpt_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    
    # Podemos adicionar outras variáveis, como chaves de banco de dados, URIs, etc.
    
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')

def validate_environment():
    """Valida o ambiente e sincroniza chaves legadas se necessário."""
    try:
        settings = Settings()
        
        # Mapeamento de CHATGPT_API_KEY → OPENAI_API_KEY
        if not os.getenv("OPENAI_API_KEY") and os.getenv("CHATGPT_API_KEY"):
            os.environ["OPENAI_API_KEY"] = os.getenv("CHATGPT_API_KEY")
            logging.info("[Security] Chave CHATGPT_API_KEY mapeada com sucesso para o ambiente.")
            
        if not os.getenv("OPENAI_API_KEY"):
            logging.warning("[Security] Nenhuma chave da OpenAI detectada. O chat com documentos ficará indisponível; as demais funções de IA usam a Groq se GROQ_API_KEY existir.")

        if not os.getenv("DATABASE_URL"):
            logging.critical("[DB] DATABASE_URL não configurada. O banco (PostgreSQL) está inacessível — login, cadastro e alertas vão falhar.")

        # ── Ciber: Validação de variáveis de segurança ────────────────────
        if not os.getenv("ENCRYPTION_KEY"):
            logging.warning("[Ciber] ENCRYPTION_KEY não configurada. Criptografia AES-256 desabilitada (graceful degradation).")
        
        if not os.getenv("GOOGLE_CLIENT_ID"):
            logging.info("[Ciber] GOOGLE_CLIENT_ID não configurado. Login via Google SSO desabilitado.")
        
        # ── Itens que travam o faturamento ou a segurança em produção ─────
        if not os.getenv("KIWIFY_WEBHOOK_TOKEN"):
            logging.critical("[Pagamentos] KIWIFY_WEBHOOK_TOKEN não configurado: nenhum pagamento será liberado.")
        from email_service import email_configurado
        if not email_configurado():
            logging.warning("[E-mail] Envio não configurado (RESEND_API_KEY ou SMTP_HOST): 'esqueci minha senha', confirmação de e-mail e aviso de compra não serão enviados.")
        if bool(os.getenv("TURNSTILE_SECRET_KEY")) != bool(os.getenv("TURNSTILE_SITE_KEY") or os.getenv("VITE_TURNSTILE_SITE_KEY")):
            logging.error("[BotProtection] Defina TURNSTILE_SECRET_KEY e TURNSTILE_SITE_KEY juntas. Com só uma delas o CAPTCHA fica desligado.")
        if em_producao():
            if not (os.getenv("RSA_PRIVATE_KEY") and os.getenv("RSA_PUBLIC_KEY")):
                logging.critical("[Ciber] RSA_PRIVATE_KEY/RSA_PUBLIC_KEY ausentes: as chaves serão regeradas a cada deploy e todos os usuários serão deslogados.")
            if "localhost" in url_do_app():
                logging.critical("[Config] APP_URL não configurada: os links dos e-mails apontarão para localhost.")
            if os.getenv("COOKIE_SECURE", "true").lower() == "false":
                logging.critical("[Ciber] COOKIE_SECURE=false em produção: o cookie de sessão pode trafegar sem HTTPS.")
        else:
            logging.info("[Ciber] Chaves RSA serão auto-geradas em agent/keys/ se não encontradas.")

        return settings
    except ValidationError as e:
        logging.critical(f"[Security] Erro crítico na validação do ambiente (Segredos Vazados/Faltantes): {e}")
        raise RuntimeError("Falha de Validação de Nuvem: O arquivo .env está corrompido ou incompleto.")
