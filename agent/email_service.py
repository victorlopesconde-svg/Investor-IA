"""
email_service.py
Envio de e-mails (confirmação de conta, senha e assinatura).

Configure UM dos dois:
  - RESEND_API_KEY (https://resend.com), ou
  - SMTP_HOST, SMTP_PORT, SMTP_USER e SMTP_PASSWORD (Gmail, Brevo, Amazon SES...).
Nos dois casos, EMAIL_FROM é o remetente: "InvestorIA <nao-responda@seudominio.com.br>".

Sem configuração o sistema continua funcionando, só não envia nada (o aviso sai no log).
"""
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from html import escape

import httpx

from config import url_do_app

logger = logging.getLogger(__name__)


def email_configurado() -> bool:
    return bool(os.getenv("EMAIL_FROM") and (os.getenv("RESEND_API_KEY") or os.getenv("SMTP_HOST")))


def _enviar(para: str, assunto: str, texto: str, html: str) -> bool:
    if not email_configurado():
        logger.warning("[E-mail] '%s' não enviado: configure EMAIL_FROM e RESEND_API_KEY ou SMTP_HOST.", assunto)
        return False
    try:
        if os.getenv("RESEND_API_KEY"):
            resposta = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {os.environ['RESEND_API_KEY']}"},
                json={"from": os.environ["EMAIL_FROM"], "to": [para], "subject": assunto, "text": texto, "html": html},
                timeout=15,
            )
            resposta.raise_for_status()
        else:
            _enviar_smtp(para, assunto, texto, html)
        return True
    except Exception as e:
        logger.error("[E-mail] Falha ao enviar '%s': %s", assunto, e)
        return False


def _enviar_smtp(para: str, assunto: str, texto: str, html: str) -> None:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = assunto, os.environ["EMAIL_FROM"], para
    msg.set_content(texto)
    msg.add_alternative(html, subtype="html")
    host, porta = os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587"))
    contexto = ssl.create_default_context()
    if porta == 465:
        servidor = smtplib.SMTP_SSL(host, porta, timeout=15, context=contexto)
    else:
        servidor = smtplib.SMTP(host, porta, timeout=15)
    with servidor:
        if porta != 465:
            servidor.starttls(context=contexto)  # sem TLS a senha do SMTP viajaria aberta
        if os.getenv("SMTP_USER"):
            servidor.login(os.environ["SMTP_USER"], os.getenv("SMTP_PASSWORD", ""))
        servidor.send_message(msg)


def _montar(para: str, assunto: str, paragrafos: list[str], botao: str = "", link: str = "", rodape: str = "") -> bool:
    """
    Os parágrafos nunca incluem o nome digitado no cadastro: ele é livre, e alguém poderia usar o nosso
    domínio para mandar propaganda ou golpe ao e-mail de outra pessoa.
    """
    texto = "\n\n".join(paragrafos + ([f"{botao}: {link}"] if link else []) + ([rodape] if rodape else []))
    corpo = "".join(f'<p style="margin:0 0 16px">{escape(p)}</p>' for p in paragrafos)
    if link:
        corpo += (f'<p style="margin:24px 0"><a href="{escape(link)}" style="background:#FBBF24;color:#0A0F1C;padding:12px 24px;'
                  f'border-radius:8px;text-decoration:none;font-weight:700;display:inline-block">{escape(botao)}</a></p>'
                  f'<p style="margin:0 0 16px;font-size:13px;color:#64748B">Se o botão não abrir, copie este endereço no navegador:<br>'
                  f'<span style="word-break:break-all">{escape(link)}</span></p>')
    if rodape:
        corpo += f'<p style="margin:0;font-size:13px;color:#64748B">{escape(rodape)}</p>'
    html = (f'<div style="font-family:Arial,Helvetica,sans-serif;font-size:16px;line-height:1.5;color:#0F172A;max-width:520px;margin:0 auto;padding:24px">'
            f'<h1 style="font-size:20px;margin:0 0 20px">InvestorIA</h1>{corpo}</div>')
    return _enviar(para, assunto, texto, html)


def _link(caminho: str, token: str) -> str:
    # O token vai depois do "#": essa parte não chega a servidores nem a logs de acesso.
    return f"{url_do_app()}{caminho}#t={token}"


def enviar_confirmacao(para: str, token: str) -> bool:
    return _montar(
        para, "Confirme seu e-mail no InvestorIA",
        ["Falta só um passo: confirme que este e-mail é seu."],
        "Confirmar e-mail", _link("/confirmar-email", token),
        "O link vale por 24 horas. Se não foi você que criou a conta, ignore esta mensagem.",
    )


def enviar_redefinicao(para: str, token: str) -> bool:
    return _montar(
        para, "Redefina sua senha do InvestorIA",
        ["Recebemos um pedido para criar uma nova senha para a sua conta."],
        "Criar nova senha", _link("/definir-senha", token),
        "O link vale por 1 hora e só funciona uma vez. Se não foi você, ignore: sua senha continua a mesma.",
    )


def enviar_ativacao(para: str, plano: str, token: str) -> bool:
    return _montar(
        para, f"Seu acesso ao InvestorIA {plano} está liberado",
        [f"Pagamento confirmado: seu plano {plano} já está ativo.", "Agora crie sua senha para entrar."],
        "Criar minha senha", _link("/definir-senha", token) + "&novo=1",
        "O link vale por 7 dias. Se ele vencer, use 'Esqueci minha senha' na tela de entrada com este mesmo e-mail.",
    )


def enviar_assinatura_ativa(para: str, plano: str, token_confirmacao: str = "", antigo: str = "") -> bool:
    if token_confirmacao:
        return _montar(
            para, f"Confirme seu e-mail para usar o plano {plano}",
            [f"Pagamento confirmado: seu plano {plano} está pronto.",
             "Confirme que este e-mail é seu para liberar o acesso na sua conta."],
            "Confirmar e liberar", _link("/confirmar-email", token_confirmacao), "O link vale por 24 horas.",
        )
    return _montar(
        para, f"Seu plano {plano} está ativo",
        [f"Pagamento confirmado: seu plano {plano} já está liberado na sua conta."]
        + ([f"Você também tem uma assinatura do plano {antigo}, que continua sendo cobrada. Se não vai mais usá-la, "
            "cancele pelo botão que vem no e-mail 'Pagamento de assinatura aprovado', da Kiwify."] if antigo else []),
        "Abrir o InvestorIA", url_do_app(),
    )


def enviar_senha_alterada(para: str) -> bool:
    return _montar(
        para, "Sua senha do InvestorIA foi alterada",
        ["A senha da sua conta acabou de ser alterada e as outras sessões foram encerradas."],
        rodape="Se não foi você, use 'Esqueci minha senha' na tela de entrada agora mesmo.",
    )
