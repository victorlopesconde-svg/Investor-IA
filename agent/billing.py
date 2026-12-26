"""
billing.py
Assinaturas. Este módulo faz duas coisas:

1. Recebe os eventos da Kiwify e mantém a tabela `subscriptions` atualizada (processar_evento).
2. Responde "qual é o plano desta pessoa agora?" (assinatura_atual).

O plano é CALCULADO a cada requisição a partir da data de término do acesso. Ele nunca fica gravado no
usuário: assim, se um aviso de cancelamento se perder, o acesso acaba sozinho na data certa.

Contrato dos eventos: https://docs.kiwify.com.br/api-reference/webhooks/receiving
"""
import hashlib
import hmac
import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import notifications_db as db

logger = logging.getLogger(__name__)

NOMES_DOS_PLANOS = {"free": "Gratuito", "pro": "Pro", "elite": "Elite", "admin": "Administrador"}
_PESO = {"pro": 1, "elite": 2}

# A Kiwify não oferece cancelamento por API: quem cancela é o comprador, pelo e-mail da compra.
LINK_CANCELAR = "https://ajuda.kiwify.com.br/pt-br/article/como-cancelar-a-assinatura-do-produto-que-comprei-19d0my1/"
LINK_REEMBOLSO = "https://ajuda.kiwify.com.br/pt-br/article/como-faco-para-pedir-o-reembolso-de-um-produto-que-comprei-1kfom3h/"

_DIAS_POR_FREQUENCIA = {
    "weekly": 7, "monthly": 31, "bimonthly": 62, "quarterly": 93, "semi-annually": 186, "annually": 366,
}

# Códigos dos links de pagamento (os mesmos de src/config/planos.js).
_PLANO_POR_CHECKOUT = {"ItjexKi": "pro", "RfgfSyr": "pro", "krX1FV3": "elite", "vkimdyz": "elite"}

# Último recurso: valores já praticados, em centavos (mensais, anuais e promocionais).
_PLANO_POR_VALOR = {
    **dict.fromkeys([4990, 990, 6990, 41990, 41919, 47904, 67104], "pro"),
    **dict.fromkeys([5990, 1990, 9790, 9890, 49990, 57504, 93984], "elite"),
}


# ══════════════════════════════════════════════════════════════════════════════
# QUAL É O PLANO AGORA?
# ══════════════════════════════════════════════════════════════════════════════

def _dias_de_tolerancia() -> int:
    """A cobrança da renovação sai no dia do vencimento e pode demorar: não cortar na virada."""
    try:
        return max(0, int(os.getenv("BILLING_GRACE_DAYS", "3")))
    except ValueError:
        return 3


def _fim_do_acesso(sub: Dict) -> Optional[datetime]:
    """Momento em que o acesso acaba. None = sem término (plano de cortesia)."""
    ate = sub["access_until"]
    if ate is None:
        return None
    # Quem cancelou tem direito até o fim do período pago, sem dias extras.
    return ate + timedelta(days=_dias_de_tolerancia()) if sub["status"] in ("ativa", "atrasada", "teste") else ate


def _da_acesso(sub: Dict, agora: datetime) -> bool:
    if sub["status"] in ("reembolsada", "contestada") or sub["plan"] not in _PESO:
        return False
    fim = _fim_do_acesso(sub)
    return fim is None or fim > agora


def _cobra_de_novo(sub: Dict) -> bool:
    """Assinatura da Kiwify que ainda vai gerar cobranças. Compra avulsa não renova."""
    return (sub["status"] in ("ativa", "atrasada") and sub["origin"] == "kiwify"
            and not sub["provider_ref"].startswith("pedido:"))


def assinatura_atual(user: Dict) -> Dict[str, Any]:
    """
    Situação da assinatura de um usuário (registro da tabela users).

    Uma compra pode estar ligada à conta (client_id) ou só ao e-mail de quem pagou. No segundo caso,
    se o envio de e-mails estiver configurado, a pessoa precisa ter confirmado o e-mail: do contrário,
    qualquer um criaria uma conta com o e-mail de um comprador e ficaria com o plano dele.
    """
    if user.get("role") == "admin":
        return _resposta("admin")

    from email_service import email_configurado
    email_confiavel = bool(user.get("email_verified")) or not email_configurado()

    conn = db._connect()
    try:
        linhas = conn.execute(
            "SELECT * FROM subscriptions WHERE client_id = ? OR (client_id IS NULL AND email = ?)",
            (user["client_id"], db.normalizar_email(user.get("email"))),
        ).fetchall()
    finally:
        conn.close()

    agora = datetime.now(timezone.utc)
    sem_fim = datetime.max.replace(tzinfo=timezone.utc)
    ativas = sorted(
        (s for s in linhas if _da_acesso(s, agora)),
        key=lambda s: (_PESO[s["plan"]], _fim_do_acesso(s) or sem_fim),
        reverse=True,
    )
    liberadas = [s for s in ativas if s["client_id"] or email_confiavel]
    if liberadas:
        resposta = _resposta(liberadas[0]["plan"], liberadas[0])
        # Quem muda de plano assinando outro continua pagando o antigo até cancelar: a tela avisa.
        resposta["outras_cobrancas"] = [
            {"nome_plano": NOMES_DOS_PLANOS[s["plan"]], "frequencia": s["frequency"], "renova_em": s["access_until"].isoformat()}
            for s in liberadas[1:] if _cobra_de_novo(s)
        ]
        return resposta

    # Sem acesso: a última assinatura ainda serve para a tela explicar o motivo.
    ultima = max(linhas, key=lambda s: s["access_until"] or sem_fim, default=None)
    resposta = _resposta("free", ultima)
    resposta["confirmar_email"] = bool(ativas)
    return resposta


def _resposta(plano: str, sub: Optional[Dict] = None) -> Dict[str, Any]:
    ate = sub["access_until"] if sub else None
    return {
        "plano": plano,
        "nome_plano": NOMES_DOS_PLANOS[plano],
        "assinante": plano != "free",
        "status": sub["status"] if sub else None,
        "acesso_ate": ate.isoformat() if ate else None,
        "renova": plano != "free" and bool(sub) and sub["status"] == "ativa" and _cobra_de_novo(sub),
        "origem": sub["origin"] if sub else None,
        "frequencia": sub["frequency"] if sub else None,
        "confirmar_email": False,
        "outras_cobrancas": [],
    }


# ══════════════════════════════════════════════════════════════════════════════
# EVENTOS DA KIWIFY
# ══════════════════════════════════════════════════════════════════════════════

def tokens_do_webhook() -> List[str]:
    """
    Token atual e, durante uma troca, o anterior (KIWIFY_WEBHOOK_TOKEN_ANTERIOR): reenvios antigos
    ainda chegam assinados com ele por cerca de um dia.
    """
    nomes = ("KIWIFY_WEBHOOK_TOKEN", "KIWIFY_WEBHOOK_TOKEN_ANTERIOR")
    return [t for t in (os.getenv(n, "").strip() for n in nomes) if t]


def assinatura_valida(corpo: bytes, recebida: str) -> bool:
    """
    Confere o HMAC-SHA1 que a Kiwify manda em ?signature=, calculado sobre o corpo exatamente como
    chegou. O token em si nunca é enviado: ele é a chave.
    """
    recebida = (recebida or "").strip().lower().encode("utf-8")
    confere = False
    for token in tokens_do_webhook():
        esperada = hmac.new(token.encode("utf-8"), corpo, hashlib.sha1).hexdigest().encode("utf-8")
        confere |= hmac.compare_digest(esperada, recebida)
    return confere


def _obj(valor: Any) -> Dict:
    return valor if isinstance(valor, dict) else {}


def _txt(valor: Any) -> str:
    return str(valor).strip()[:300] if isinstance(valor, (str, int)) else ""


def _data(valor: Any) -> Optional[datetime]:
    """Datas dentro de Subscription vêm em UTC (2027-10-20T03:00:00.000Z)."""
    try:
        data = datetime.fromisoformat(_txt(valor).replace("Z", "+00:00"))
    except ValueError:
        return None
    return data if data.tzinfo else data.replace(tzinfo=timezone.utc)


@dataclass
class Evento:
    """Só o que interessa do payload, já com tipos confiáveis."""
    tipo: str
    pedido: str
    status_pedido: str
    assinatura_id: str
    email: str
    cliente: str
    nomes: List[str] = field(default_factory=list)
    codigos: List[str] = field(default_factory=list)
    valor: int = 0
    frequencia: str = ""
    acesso_ate: Optional[datetime] = None
    tem_acesso: Optional[bool] = None
    troca: Dict = field(default_factory=dict)

    @classmethod
    def do_payload(cls, p: Dict) -> "Evento":
        sub, produto, cliente = _obj(p.get("Subscription")), _obj(p.get("Product")), _obj(p.get("Customer"))
        plano, acesso, troca = _obj(sub.get("plan")), _obj(sub.get("customer_access")), _obj(p.get("plan_change"))
        if troca.get("status") == "applied":
            plano = {**plano, **{k: v for k, v in _obj(troca.get("new_plan")).items() if v}}
        valor = _obj(p.get("Commissions")).get("charge_amount")
        checkout = _txt(p.get("checkout_link")).rstrip("/").split("/")[-1].split("?")[0]
        return cls(
            tipo=_txt(p.get("webhook_event_type")),
            pedido=_txt(p.get("order_id")),
            status_pedido=_txt(p.get("order_status")).lower(),
            assinatura_id=_txt(p.get("subscription_id")) or _txt(sub.get("id")),
            email=db.normalizar_email(_txt(cliente.get("email"))),
            cliente=_txt(_obj(p.get("TrackingParameters")).get("s1")),
            nomes=[n for n in (_txt(plano.get("name")), _txt(produto.get("product_name"))) if n],
            codigos=[c for c in (_txt(plano.get("id")), checkout, _txt(produto.get("product_id"))) if c],
            valor=int(plano.get("price") or 0) if troca else (int(valor) if str(valor or "").isdigit() else 0),
            frequencia=_txt(plano.get("frequency")),
            acesso_ate=_data(acesso.get("access_until")) or _data(sub.get("next_payment")) or _data(sub.get("trial_end")),
            tem_acesso=acesso.get("has_access") if isinstance(acesso.get("has_access"), bool) else None,
            troca=troca,
        )

    @property
    def chave(self) -> str:
        """Identifica o evento para processá-lo uma única vez (a Kiwify reenvia, e um replay também chega aqui)."""
        if self.troca:
            return f"troca:{_txt(self.troca.get('id'))}:{_txt(self.troca.get('status'))}"
        return f"{self.pedido or self.assinatura_id}:{self.tipo}"

    @property
    def referencia(self) -> str:
        """Identifica a assinatura; compra avulsa (sem assinatura) é identificada pelo pedido."""
        return self.assinatura_id or f"pedido:{self.pedido}"

    @property
    def descricao_plano(self) -> str:
        return " / ".join(self.nomes)[:200]

    def periodo(self) -> str:
        if self.frequencia in _DIAS_POR_FREQUENCIA:
            return self.frequencia
        anual = re.search(r"\b(anual|annual|12 meses)\b", " ".join(self.nomes).lower()) or self.valor >= 30000
        return "annually" if anual else "monthly"


def _mapa_de_produtos() -> Dict[str, str]:
    """KIWIFY_PRODUCT_MAP='{"id-do-produto-ou-plano": "elite"}': decide o plano sem depender de nomes."""
    bruto = os.getenv("KIWIFY_PRODUCT_MAP", "").strip()
    if not bruto:
        return {}
    try:
        return {str(k): str(v).lower() for k, v in json.loads(bruto).items() if str(v).lower() in _PESO}
    except (ValueError, AttributeError):
        logger.error("[Pagamentos] KIWIFY_PRODUCT_MAP não é um JSON válido e foi ignorado.")
        return {}


def _plano_declarado(ev: Evento) -> Optional[str]:
    """Plano dito pelo próprio evento: mapa configurado, link de pagamento ou nome."""
    mapa = _mapa_de_produtos()
    for codigo in ev.codigos:
        if codigo in mapa:
            return mapa[codigo]
    for codigo in ev.codigos:
        if codigo in _PLANO_POR_CHECKOUT:
            return _PLANO_POR_CHECKOUT[codigo]
    for nome in ev.nomes:
        achados = {p for p in _PESO if re.search(rf"\b{p}\b", nome.lower())}
        if len(achados) == 1:  # "InvestorIA Pro e Elite" não decide nada
            return achados.pop()
    return None


def processar_evento(payload: Dict) -> Dict[str, Any]:
    """
    Aplica um evento já autenticado, numa única transação: se algo falhar no meio, nada fica gravado
    e o reenvio da Kiwify tenta de novo.

    Retorna {"resultado", "plano", "client_id", "avisar"}; `avisar` diz qual e-mail mandar.
    """
    ev = Evento.do_payload(payload)
    if not ev.tipo or not (ev.pedido or ev.assinatura_id or ev.troca):
        return {"resultado": "ignorado"}  # carrinho abandonado, por exemplo

    with db.transacao() as conn:
        # Compra aprovada e renovação do mesmo pedido chegam juntas: uma espera a outra.
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (ev.referencia,))
        inedito = conn.execute(
            """INSERT INTO webhook_events (event_key, event_type, order_id, subscription_id, email)
               VALUES (?, ?, ?, ?, ?) ON CONFLICT (event_key) DO NOTHING RETURNING event_key""",
            (ev.chave, ev.tipo, ev.pedido or None, ev.assinatura_id or None, ev.email or None),
        ).fetchone()
        if not inedito:
            return {"resultado": "duplicado"}

        retorno = _aplicar(conn, ev)
        if retorno["resultado"] == "plano_nao_identificado":
            # Não marca como processado: depois de ajustar KIWIFY_PRODUCT_MAP, basta reenviar na Kiwify.
            conn.execute("DELETE FROM webhook_events WHERE event_key = ?", (ev.chave,))
        else:
            conn.execute("UPDATE webhook_events SET outcome = ? WHERE event_key = ?", (retorno["resultado"], ev.chave))
        return retorno


def _aplicar(conn, ev: Evento) -> Dict[str, Any]:
    atual = conn.execute("SELECT * FROM subscriptions WHERE provider_ref = ? FOR UPDATE", (ev.referencia,)).fetchone()

    if ev.tipo in ("order_approved", "subscription_renewed"):
        return _pagamento(conn, ev, atual) if ev.status_pedido == "paid" else {"resultado": "ignorado"}
    if ev.tipo == "subscription_trial_started":
        return _gravar(conn, ev, atual, "teste", ev.acesso_ate)
    if ev.tipo in ("order_refunded", "chargeback"):
        return _estorno(conn, ev, atual)
    if ev.tipo == "subscription_plan_changed":
        return _troca_de_plano(conn, ev, atual)
    if ev.tipo == "subscription_late":
        if atual and ev.acesso_ate and atual["access_until"] and ev.acesso_ate < atual["access_until"]:
            return {"resultado": "atrasado_antigo"}  # reenvio que chegou depois de a renovação ser paga
        if atual and atual["status"] not in ("ativa", "teste", "atrasada"):
            return {"resultado": "ignorado"}
        return _gravar(conn, ev, atual, "atrasada", ev.acesso_ate or datetime.now(timezone.utc))
    if ev.tipo in ("subscription_canceled", "subscription_trial_canceled"):
        return _cancelamento(conn, ev, atual)
    return {"resultado": "ignorado"}  # boleto ou Pix gerado, compra recusada


def _pagamento(conn, ev: Evento, atual: Optional[Dict]) -> Dict[str, Any]:
    estornado = conn.execute(
        "SELECT 1 FROM webhook_events WHERE order_id = ? AND event_type IN ('order_refunded', 'chargeback')",
        (ev.pedido,),
    ).fetchone()
    if estornado:
        return {"resultado": "pedido_ja_estornado"}

    if not ev.assinatura_id and not atual:
        # Pedido sem assinatura de quem já assina = cobrança de uma troca de plano. O plano novo chega no
        # evento subscription_plan_changed; aplicar aqui também contaria a troca duas vezes.
        if _tem_assinatura_recorrente(conn, ev):
            logger.warning("[Pagamentos] Pedido %s parece ser uma troca de plano; aguardando o evento da troca.", ev.pedido)
            return {"resultado": "aguardando_troca_de_plano"}

    ate = ev.acesso_ate or datetime.now(timezone.utc) + timedelta(days=_DIAS_POR_FREQUENCIA[ev.periodo()])
    status = "ativa"
    if atual:
        if atual["access_until"]:
            ate = max(ate, atual["access_until"])  # reenvio antigo nunca encurta o acesso
        if atual["status"] == "cancelada" and atual["last_order_id"] == ev.pedido:
            status = "cancelada"  # aprovação que chegou depois do cancelamento do mesmo período
    return _gravar(conn, ev, atual, status, ate, pago=True)


def _estorno(conn, ev: Evento, atual: Optional[Dict]) -> Dict[str, Any]:
    if not atual:
        atual = conn.execute("SELECT * FROM subscriptions WHERE last_order_id = ? FOR UPDATE", (ev.pedido,)).fetchone()
    if not atual:
        # Fica registrado em webhook_events: se a aprovação deste pedido chegar depois, será ignorada.
        logger.warning("[Pagamentos] Estorno do pedido %s sem assinatura correspondente. Confira na Kiwify.", ev.pedido)
        return {"resultado": "estorno_sem_assinatura"}
    status = "contestada" if ev.tipo == "chargeback" else "reembolsada"
    conn.execute(
        """UPDATE subscriptions SET status = ?, access_until = now(),
                  updated_at = to_char(now(), 'YYYY-MM-DD HH24:MI:SS') WHERE id = ?""",
        (status, atual["id"]),
    )
    return {"resultado": status, "plano": "free", "client_id": atual["client_id"], "email": atual["email"]}


def _cancelamento(conn, ev: Evento, atual: Optional[Dict]) -> Dict[str, Any]:
    if atual and atual["status"] in ("reembolsada", "contestada"):
        return {"resultado": "ignorado"}
    if ev.status_pedido in ("refunded", "chargedback"):
        return _gravar(conn, ev, atual, "contestada" if ev.status_pedido == "chargedback" else "reembolsada",
                       datetime.now(timezone.utc))
    ate = ev.acesso_ate or (atual["access_until"] if atual else None) or datetime.now(timezone.utc)
    if ev.tem_acesso is False:
        ate = min(ate, datetime.now(timezone.utc))
    return _gravar(conn, ev, atual, "cancelada", ate)


def _troca_de_plano(conn, ev: Evento, atual: Optional[Dict]) -> Dict[str, Any]:
    if ev.troca.get("status") != "applied":
        return {"resultado": "troca_agendada"}
    if atual and atual["status"] in ("reembolsada", "contestada"):
        return {"resultado": "ignorado"}
    return _gravar(conn, ev, atual, "ativa", ev.acesso_ate or (atual["access_until"] if atual else None), pago=True)


def _tem_assinatura_recorrente(conn, ev: Evento) -> bool:
    """Assinatura em curso. Os 45 dias cobrem quem está em atraso e quitou a dívida trocando de plano."""
    return conn.execute(
        """SELECT 1 FROM subscriptions
           WHERE origin = 'kiwify' AND provider_ref NOT LIKE 'pedido:%%' AND (email = ? OR client_id = ?)
             AND status IN ('ativa', 'atrasada', 'teste') AND access_until > now() - interval '45 days'""",
        (ev.email, ev.cliente),
    ).fetchone() is not None


def _gravar(conn, ev: Evento, atual: Optional[Dict], status: str, ate: Optional[datetime], pago: bool = False) -> Dict[str, Any]:
    """Cria ou atualiza a assinatura do evento."""
    # Sem data, o acesso ficaria aberto para sempre: vale um período a partir de agora.
    ate = ate or datetime.now(timezone.utc) + timedelta(days=_DIAS_POR_FREQUENCIA[ev.periodo()])
    # Quem já tem plano só muda por uma informação explícita: um valor promocional não rebaixa ninguém.
    plano = _plano_declarado(ev) or (atual["plan"] if atual else None) or _PLANO_POR_VALOR.get(ev.valor)
    revisar = 0
    if not plano:
        if not ev.assinatura_id:
            logger.critical("[Pagamentos] Pedido %s pago, mas o plano não foi identificado (%s). Configure "
                            "KIWIFY_PRODUCT_MAP e reenvie o evento em Ver logs, na Kiwify.", ev.pedido, ev.descricao_plano)
            return {"resultado": "plano_nao_identificado"}
        # É uma assinatura paga: libera o plano de entrada em vez de deixar quem pagou sem nada.
        logger.critical("[Pagamentos] Assinatura %s com plano não identificado (%s): liberada como Pro. Confira e "
                        "configure KIWIFY_PRODUCT_MAP.", ev.assinatura_id, ev.descricao_plano)
        plano, revisar = "pro", 1

    # s1 é o client_id que o site coloca no link de pagamento: liga a compra à conta mesmo que a pessoa
    # pague com outro e-mail.
    client_id = atual["client_id"] if atual else None
    if not client_id and ev.cliente:
        dono = conn.execute("SELECT client_id FROM users WHERE client_id = ?", (ev.cliente,)).fetchone()
        client_id = dono["client_id"] if dono else None
    email = (atual["email"] if atual else None) or ev.email
    if not email and not client_id:
        logger.error("[Pagamentos] Evento %s sem e-mail e sem conta: não há a quem liberar.", ev.chave)
        return {"resultado": "sem_cliente"}

    conn.execute(
        """INSERT INTO subscriptions (provider_ref, client_id, email, plan, status, access_until,
                                      last_order_id, plan_name, frequency, needs_review)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT (provider_ref) DO UPDATE SET
               client_id     = EXCLUDED.client_id,
               plan          = EXCLUDED.plan,
               status        = EXCLUDED.status,
               access_until  = EXCLUDED.access_until,
               last_order_id = COALESCE(EXCLUDED.last_order_id, subscriptions.last_order_id),
               plan_name     = COALESCE(EXCLUDED.plan_name, subscriptions.plan_name),
               frequency     = COALESCE(EXCLUDED.frequency, subscriptions.frequency),
               needs_review  = EXCLUDED.needs_review,
               updated_at    = to_char(now(), 'YYYY-MM-DD HH24:MI:SS')""",
        # Numa troca, o pedido é o da troca: manter o da assinatura para um estorno futuro encontrá-la.
        (ev.referencia, client_id, email, plano, status, ate, None if ev.troca else (ev.pedido or None),
         ev.descricao_plano or None, ev.periodo() if pago or ev.frequencia else None, revisar),
    )
    # Um evento de verdade substitui a estimativa criada para clientes antigos (ver migrar_planos_antigos).
    conn.execute(
        "DELETE FROM subscriptions WHERE origin = 'legado' AND (email = ? OR client_id = ?)", (email, client_id)
    )

    conta = conn.execute(
        "SELECT client_id FROM users WHERE client_id = ? OR lower(email) = ? ORDER BY (client_id = ?) DESC LIMIT 1",
        (client_id, email, client_id),
    ).fetchone()
    retorno = {"resultado": status, "plano": plano, "client_id": conta["client_id"] if conta else None, "email": email}
    if (pago or status == "teste") and not atual:
        retorno["avisar"] = "assinatura_ativa" if conta else "ativar_conta"
        if conta:
            _zerar_cota(conn, conta["client_id"])
    return retorno


def _zerar_cota(conn, client_id: str) -> None:
    """
    Assinatura nova começa com a cota cheia. Exceção: quem pediu reembolso há menos de 30 dias, para o
    ciclo "assina, gasta a IA toda, pede reembolso e assina de novo" não sair de graça.
    """
    conn.execute(
        """UPDATE users SET tokens_used = 0, token_reset_date = NULL
           WHERE client_id = ? AND NOT EXISTS (
               SELECT 1 FROM subscriptions s
               WHERE (s.client_id = users.client_id OR s.email = lower(users.email))
                 AND s.status IN ('reembolsada', 'contestada')
                 AND s.updated_at > to_char(now() - interval '30 days', 'YYYY-MM-DD HH24:MI:SS'))""",
        (client_id,),
    )


def plano_sem_conta(email: str) -> Optional[str]:
    """Plano de quem pagou e ainda não criou a conta: 'esqueci minha senha' manda o link de ativação."""
    conn = db._connect()
    try:
        linhas = conn.execute(
            "SELECT * FROM subscriptions WHERE client_id IS NULL AND email = ?", (db.normalizar_email(email),)
        ).fetchall()
    finally:
        conn.close()
    agora = datetime.now(timezone.utc)
    return max((s["plan"] for s in linhas if _da_acesso(s, agora)), key=_PESO.get, default=None)


# ══════════════════════════════════════════════════════════════════════════════
# CORTESIAS E MIGRAÇÃO DOS PLANOS ANTIGOS
# ══════════════════════════════════════════════════════════════════════════════

def conceder_cortesia(user: Dict, plano: str, dias: Optional[int]) -> None:
    """Libera um plano sem pagamento (parceiros, testes). dias=None não expira."""
    if plano not in _PESO:
        raise ValueError("Plano inválido: use pro ou elite.")
    ate = datetime.now(timezone.utc) + timedelta(days=dias) if dias else None
    with db.transacao() as conn:
        conn.execute(
            """INSERT INTO subscriptions (provider_ref, client_id, email, plan, status, origin, access_until)
               VALUES (?, ?, ?, ?, 'ativa', 'cortesia', ?)
               ON CONFLICT (provider_ref) DO UPDATE SET plan = EXCLUDED.plan, status = 'ativa',
                   access_until = EXCLUDED.access_until, updated_at = to_char(now(), 'YYYY-MM-DD HH24:MI:SS')""",
            (f"cortesia:{user['client_id']}", user["client_id"], db.normalizar_email(user["email"]), plano, ate),
        )


def remover_cortesia(user: Dict) -> bool:
    with db.transacao() as conn:
        return conn.execute(
            "DELETE FROM subscriptions WHERE provider_ref = ? RETURNING id", (f"cortesia:{user['client_id']}",)
        ).fetchone() is not None


_PROVAS_DE_PAGAMENTO = ("WEBHOOK_REGISTER", "WEBHOOK_SUBSCRIPTION_UPDATED", "WEBHOOK_SUBSCRIPTION_RENEWED")


def migrar_planos_antigos() -> None:
    """
    Roda uma única vez, na primeira subida desta versão.

    Antes, o plano ficava gravado no usuário e podia ser obtido sem pagar (salvando o perfil, entrando
    com o Google ou chamando /api/user/change-plan). Agora:
      - quem tem registro de pagamento na auditoria mantém o plano, por até 12 meses depois do último
        pagamento, até chegar o próximo evento da Kiwify com a data exata;
      - quem não tem registro volta ao gratuito;
      - administradores são mantidos.
    Tudo fica na auditoria (PLAN_MIGRATION), então dá para conferir e corrigir com admin_cli.py.
    """
    with db.transacao() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(72710002)")
        if conn.execute("SELECT 1 FROM app_meta WHERE key = 'planos_migrados'").fetchone():
            return
        usuarios = conn.execute(
            "SELECT client_id, email, role FROM users WHERE COALESCE(role, 'free') NOT IN ('free', 'admin')"
        ).fetchall()
        mantidos = 0
        for u in usuarios:
            plano = (u["role"] or "").lower().removeprefix("plano ").strip()
            prova = conn.execute(
                "SELECT MAX(timestamp) AS quando FROM audit_logs WHERE actor_id = ? AND action = ANY(?)",
                (u["client_id"], list(_PROVAS_DE_PAGAMENTO)),
            ).fetchone()["quando"]
            manteve = bool(prova) and plano in _PESO
            if manteve:
                mantidos += 1
                ate = datetime.fromisoformat(prova).replace(tzinfo=timezone.utc) + timedelta(days=370)
                conn.execute(
                    """INSERT INTO subscriptions (provider_ref, client_id, email, plan, status, origin, access_until)
                       VALUES (?, ?, ?, ?, 'ativa', 'legado', ?) ON CONFLICT (provider_ref) DO NOTHING""",
                    (f"legado:{u['client_id']}", u["client_id"], db.normalizar_email(u["email"]), plano, ate),
                )
            conn.execute("UPDATE users SET role = 'free', tokens_used = 0, token_reset_date = NULL WHERE client_id = ?", (u["client_id"],))
            conn.execute(
                """INSERT INTO audit_logs (actor_id, action, resource_id, status, old_value, new_value)
                   VALUES ('sistema', 'PLAN_MIGRATION', ?, 'success', ?, ?)""",
                (u["client_id"], u["role"], plano if manteve else "free"),
            )
        conn.execute(
            "INSERT INTO app_meta (key, value) VALUES ('planos_migrados', to_char(now(), 'YYYY-MM-DD HH24:MI:SS'))"
        )
    if usuarios:
        logger.warning("[Pagamentos] Planos antigos migrados: %d com pagamento registrado mantidos, %d sem registro "
                       "voltaram ao gratuito. Detalhes na auditoria (PLAN_MIGRATION).", mantidos, len(usuarios) - mantidos)
