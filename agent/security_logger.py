"""
security_logger.py
Máscara de dados sensíveis nos logs (Pilar 5 — Ciber).

A máscara é aplicada no texto FINAL do log, já com os argumentos e o traceback. A versão anterior
filtrava só `record.msg`, então `logging.info("login %s", email)` e qualquer exceção vazavam o dado.
"""
import logging
import re

_REGRAS = [
    # Tokens e assinaturas em URLs (?token=..., ?signature=...)
    (re.compile(r"(?i)\b(token|signature|id_token|access_token|refresh_token|key)=([^&\s\"']+)"), r"\1=[OCULTO]"),
    # JWT
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*"), "[JWT OCULTO]"),
    # Chaves de API: OpenAI (sk-, sk-proj-), Groq, Google, Resend
    (re.compile(r"\b(?:sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9]{8,}|AIza[A-Za-z0-9_-]{20,}|re_[A-Za-z0-9_]{16,})"), "[CHAVE OCULTA]"),
    # Senha embutida em URL de banco
    (re.compile(r"(postgres(?:ql)?://[^:/\s]+:)[^@\s]+@"), r"\1[OCULTO]@"),
    # CPF e CNPJ com pontuação
    (re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"), "[CPF OCULTO]"),
    (re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"), "[CNPJ OCULTO]"),
    # E-mail
    (re.compile(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+"), "[E-MAIL OCULTO]"),
]


def mascarar(texto: str) -> str:
    for padrao, troca in _REGRAS:
        texto = padrao.sub(troca, texto)
    return texto


class MaskingFormatter(logging.Formatter):
    """Envolve o formatador original e mascara o resultado."""

    def __init__(self, original: logging.Formatter | None):
        super().__init__()
        self._original = original or logging.Formatter("%(levelname)s:%(name)s:%(message)s")

    def format(self, record):
        return mascarar(self._original.format(record))


def _redirecionar_agno() -> None:
    """
    O Agno escreve num canal próprio, colorido, que não passa pela máscara e já imprimiu o erro cru do
    provedor, com parte da chave de API. Aqui ele passa a usar o log comum.
    """
    for nome in ("agno", "agno-team", "agno-workflow"):
        log = logging.getLogger(nome)
        log.handlers.clear()
        log.propagate = True
        log.setLevel(logging.WARNING)


def setup_security_logger():
    """Aplica a máscara ao log raiz e aos logs do Uvicorn (que registram a URL de cada acesso)."""
    _redirecionar_agno()
    for nome in ("", "uvicorn", "uvicorn.error", "uvicorn.access"):
        for handler in logging.getLogger(nome).handlers:
            if not isinstance(handler.formatter, MaskingFormatter):
                handler.setFormatter(MaskingFormatter(handler.formatter))
    logging.info("[Security] Máscara de dados sensíveis ativa nos logs.")
