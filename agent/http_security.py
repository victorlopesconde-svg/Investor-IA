"""
http_security.py
Proteções HTTP aplicadas a toda requisição (Pilar 1 — Ciber):
cabeçalhos de segurança e limite de tamanho do corpo.

São middlewares ASGI puros, e não `@app.middleware("http")`, porque este último embrulha a resposta
e atrapalha o canal de notificações em tempo real (SSE).
"""
import json

from starlette.datastructures import MutableHeaders

CSP = "; ".join([
    "default-src 'self'",
    # Sem 'unsafe-inline': um script injetado na página não executa.
    "script-src 'self' https://accounts.google.com https://apis.google.com https://challenges.cloudflare.com",
    # O React e os gráficos usam atributos style="..."; por isso só o CSS mantém 'unsafe-inline'.
    "style-src 'self' 'unsafe-inline' https://accounts.google.com https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data: blob: https://*.googleusercontent.com",
    "connect-src 'self' https://accounts.google.com https://oauth2.googleapis.com",
    "frame-src https://accounts.google.com https://challenges.cloudflare.com",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])

CABECALHOS = {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "Content-Security-Policy": CSP,
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "X-Permitted-Cross-Domain-Policies": "none",
    # allow-popups: o login do Google abre uma janela.
    "Cross-Origin-Opener-Policy": "same-origin-allow-popups",
}


class CabecalhosSeguranca:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def enviar(mensagem):
            if mensagem["type"] == "http.response.start":
                headers = MutableHeaders(scope=mensagem)
                for nome, valor in CABECALHOS.items():
                    headers[nome] = valor
                # Respostas da API carregam dados pessoais: navegador e proxies não guardam.
                if scope["path"].startswith("/api/") and "cache-control" not in headers:
                    headers["Cache-Control"] = "no-store"
            await send(mensagem)

        await self.app(scope, receive, enviar)


class LimiteDeCorpo:
    """
    Recusa corpos grandes demais antes de carregá-los na memória.
    Sem isso, uma única requisição de 1 GB derruba uma instância pequena.
    """

    def __init__(self, app, padrao: int = 1024 * 1024, por_rota: dict[str, int] | None = None):
        self.app = app
        self.padrao = padrao
        self.por_rota = por_rota or {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        limite = self.por_rota.get(scope["path"], self.padrao)
        for nome, valor in scope.get("headers", []):
            if nome == b"content-length":
                if not valor.isdigit() or int(valor) > limite:
                    return await self._recusar(send)
                break

        recebido = 0
        estourou = False
        iniciou = False

        async def receber():
            nonlocal recebido, estourou
            mensagem = await receive()
            if mensagem["type"] == "http.request":
                recebido += len(mensagem.get("body", b""))
                if recebido > limite:  # corpo em pedaços, sem Content-Length
                    estourou = True
                    return {"type": "http.disconnect"}
            return mensagem

        async def enviar(mensagem):
            nonlocal iniciou
            if estourou and not iniciou:
                return  # a resposta certa (413) sai abaixo
            iniciou = True
            await send(mensagem)

        try:
            await self.app(scope, receber, enviar)
        except Exception:
            if not estourou:
                raise
        if estourou and not iniciou:
            await self._recusar(send)

    async def _recusar(self, send):
        corpo = json.dumps({"detail": "O conteúdo enviado é grande demais."}, ensure_ascii=False).encode("utf-8")
        await send({"type": "http.response.start", "status": 413, "headers": [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(corpo)).encode()),
            (b"connection", b"close"),
        ]})
        await send({"type": "http.response.body", "body": corpo})
