"""Do pagamento na Kiwify ao plano liberado (e ao plano retirado)."""
import json
import uuid

import pytest

import billing
import notifications_db as db
from conftest import assinar, dias, evento


def _vencer(email, quantos_dias):
    """Finge que o acesso acabou há `quantos_dias`. O segundo a mais cobre a diferença entre os relógios do banco e do Python."""
    with db.transacao() as c:
        c.execute("UPDATE subscriptions SET access_until = now() - make_interval(days => ?, secs => 1) WHERE email = ?", (quantos_dias, email))


def test_assinatura_confere_com_o_exemplo_calculado_a_parte():
    corpo = b'{"order_id":"9b1c2d3e-0000-4000-8000-000000000001","order_status":"paid","webhook_event_type":"order_approved"}'
    assert billing.assinatura_valida(corpo, "bf18f352a4f981b91dfa3f6d8742a81080ab8c86")
    assert not billing.assinatura_valida(corpo + b" ", "bf18f352a4f981b91dfa3f6d8742a81080ab8c86")


def test_pagamento_libera_o_plano_e_a_cota(conta, kiwify):
    c = conta()
    assert c.plano == "free"
    assert kiwify(evento(email=c.email.upper())) == "ativa"
    a = c.assinatura
    assert (a["plano"], a["renova"], a["cota"]["limite"], a["cota"]["usados"]) == ("pro", True, 5_000_000, 0)


@pytest.mark.parametrize("consulta", ["", "?signature=", "?signature=" + "0" * 40, "?token=kiwify-token-de-teste"])
def test_sem_assinatura_valida_nada_e_liberado(cliente, conta, consulta):
    c = conta()
    assert cliente.post("/api/webhooks/create-user" + consulta, json=evento(email=c.email)).status_code == 401
    assert c.plano == "free"


def test_corpo_alterado_depois_de_assinado_e_recusado(cliente, conta):
    c = conta()
    original = json.dumps(evento(email="outra@exemplo.com")).encode()
    trocado = original.replace(b"outra@exemplo.com", c.email.encode())
    assert cliente.post(f"/api/webhooks/create-user?signature={assinar(original)}", content=trocado).status_code == 401
    assert c.plano == "free"


def test_sem_token_configurado_o_webhook_fica_fechado(cliente, conta, monkeypatch):
    monkeypatch.delenv("KIWIFY_WEBHOOK_TOKEN")
    corpo = json.dumps(evento(email=conta().email)).encode()
    assert cliente.post(f"/api/webhooks/create-user?signature={assinar(corpo, '')}", content=corpo).status_code == 503


def test_troca_do_token_aceita_o_anterior(conta, kiwify, monkeypatch):
    c = conta()
    monkeypatch.setenv("KIWIFY_WEBHOOK_TOKEN", "token-novo")
    kiwify(evento(email=c.email), status=401)
    monkeypatch.setenv("KIWIFY_WEBHOOK_TOKEN_ANTERIOR", "kiwify-token-de-teste")
    assert kiwify(evento(email=c.email)) == "ativa"


@pytest.mark.parametrize("plano, valor, esperado", [
    ("Pro Mensal", 4990, "pro"), ("Pro Mensal", 990, "pro"), ("Pro Mensal", 3990, "pro"), ("Elite Anual", 49990, "elite"), ("Elite Mensal", 1, "elite"),
])
def test_cupom_e_promocao_nao_mudam_o_plano(conta, kiwify, plano, valor, esperado):
    c = conta()
    kiwify(evento(email=c.email, plano=plano, valor=valor))
    assert c.plano == esperado


def test_reenvio_do_mesmo_evento_conta_uma_vez(conta, kiwify, caixa):
    c, e = conta(), None
    e = evento(email=c.email)
    assert [kiwify(e), kiwify(e), kiwify(e)] == ["ativa", "duplicado", "duplicado"]
    assert len(caixa) == 1


def test_renovacao_chega_em_dois_eventos_e_estende_o_acesso(conta, kiwify):
    c, sid = conta(), str(uuid.uuid4())
    kiwify(evento(email=c.email, assinatura=sid, ate=dias(30)))
    pedido = str(uuid.uuid4())
    kiwify(evento("order_approved", c.email, assinatura=sid, pedido=pedido, ate=dias(60)))
    kiwify(evento("subscription_renewed", c.email, assinatura=sid, pedido=pedido, ate=dias(60)))
    assert c.assinatura["acesso_ate"][:10] == dias(60)[:10]


def test_reenvio_antigo_nao_encurta_o_acesso(conta, kiwify):
    c, sid = conta(), str(uuid.uuid4())
    kiwify(evento("subscription_renewed", c.email, assinatura=sid, ate=dias(60)))
    kiwify(evento("order_approved", c.email, assinatura=sid, ate=dias(30)))
    assert c.assinatura["acesso_ate"][:10] == dias(60)[:10]


@pytest.mark.parametrize("tipo, status", [("order_refunded", "refunded"), ("chargeback", "chargedback")])
def test_reembolso_e_contestacao_cortam_na_hora(conta, kiwify, tipo, status):
    c, sid, pedido = conta(), str(uuid.uuid4()), str(uuid.uuid4())
    kiwify(evento(email=c.email, assinatura=sid, pedido=pedido))
    kiwify(evento(tipo, c.email, assinatura=sid, pedido=pedido, status=status))
    kiwify(evento("subscription_canceled", c.email, assinatura=sid, pedido=pedido, status=status, acesso=False))
    assert c.plano == "free"
    # Um reenvio atrasado da aprovação não devolve o acesso.
    assert kiwify(evento("subscription_renewed", c.email, assinatura=sid, pedido=pedido)) == "pedido_ja_estornado"
    assert c.plano == "free"


def test_estorno_que_chega_antes_da_aprovacao(conta, kiwify):
    c, sid, pedido = conta(), str(uuid.uuid4()), str(uuid.uuid4())
    kiwify(evento("order_refunded", c.email, assinatura=sid, pedido=pedido, status="refunded"))
    kiwify(evento("order_approved", c.email, assinatura=sid, pedido=pedido))
    assert c.plano == "free"


def test_cancelamento_mantem_ate_o_fim_do_periodo_pago(conta, kiwify):
    c, sid = conta(), str(uuid.uuid4())
    kiwify(evento(email=c.email, assinatura=sid, ate=dias(20)))
    kiwify(evento("subscription_canceled", c.email, assinatura=sid, ate=dias(20)))
    a = c.assinatura
    assert (a["plano"], a["status"], a["renova"]) == ("pro", "cancelada", False)
    _vencer(c.email, 0)
    assert c.plano == "free"  # sem dias extras para quem cancelou


def test_atraso_tem_tolerancia_curta(conta, kiwify):
    c, sid = conta(), str(uuid.uuid4())
    kiwify(evento(email=c.email, assinatura=sid, ate=dias(1)))
    kiwify(evento("subscription_late", c.email, assinatura=sid, ate=dias(1), status="refused"))
    assert c.assinatura["status"] == "atrasada"
    _vencer(c.email, 2)
    assert c.plano == "pro"
    _vencer(c.email, 4)
    assert c.plano == "free"


def test_acesso_acaba_sozinho_se_a_kiwify_nao_avisar(conta, kiwify):
    c = conta()
    kiwify(evento(email=c.email))
    _vencer(c.email, 4)
    assert c.plano == "free"
    assert c.post("/api/chat", {"message": "oi", "session_id": c.id}).status_code == 402


def test_troca_de_plano(conta, kiwify):
    c, sid = conta(), str(uuid.uuid4())
    kiwify(evento(email=c.email, assinatura=sid))
    troca = {"id": "t1", "status": "scheduled", "new_plan": {"id": "y", "name": "Elite Mensal", "frequency": "monthly", "price": 5990}}
    assert kiwify(evento("subscription_plan_changed", c.email, assinatura=sid, plan_change=troca)) == "troca_agendada"
    assert c.plano == "pro"
    # A diferença cobrada chega como um pedido sem assinatura: não pode virar um segundo plano.
    avulso = evento(email=c.email, plano="Elite Mensal", valor=1000)
    avulso["subscription_id"] = None
    avulso["Subscription"] = None
    assert kiwify(avulso) == "aguardando_troca_de_plano"
    kiwify(evento("subscription_plan_changed", c.email, assinatura=sid, plan_change={**troca, "status": "applied"}))
    assert c.plano == "elite"
    with db.transacao() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM subscriptions WHERE email = ?", (c.email,)).fetchone()["n"] == 1


def test_pro_que_assina_o_elite_sobe_na_hora_e_e_avisado_da_cobranca_antiga(conta, kiwify, caixa):
    c, pro, elite = conta(), str(uuid.uuid4()), str(uuid.uuid4())
    kiwify(evento(email=c.email, assinatura=pro))
    with db.transacao() as conn:
        conn.execute("UPDATE users SET tokens_used = 5000000 WHERE client_id = ?", (c.id,))
    assert "cobrada" not in caixa[-1].texto and c.assinatura["outras_cobrancas"] == []
    kiwify(evento(email="outro-cartao@exemplo.com", s1=c.id, assinatura=elite, plano="Elite Mensal", valor=1990))
    a = c.assinatura
    assert (a["plano"], a["renova"], a["cota"]["usados"], a["cota"]["limite"]) == ("elite", True, 0, 15_000_000)
    assert [(o["nome_plano"], o["frequencia"]) for o in a["outras_cobrancas"]] == [("Pro", "monthly")]
    assert "plano Pro, que continua sendo cobrada" in caixa[-1].texto and caixa[-1].para == c.email
    # Cancelou o Pro: o aviso some e o Elite segue. Cancelou o Elite também: fica até o fim do período pago.
    kiwify(evento("subscription_canceled", c.email, assinatura=pro))
    assert (c.plano, c.assinatura["outras_cobrancas"]) == ("elite", [])


def test_troca_de_plano_sem_data_nao_vira_acesso_eterno(conta, kiwify):
    c = conta()
    e = evento("subscription_plan_changed", c.email, plan_change={
        "id": "t2", "status": "applied", "new_plan": {"id": "y", "name": "Elite Mensal", "frequency": "monthly", "price": 5990}})
    for campo in ("customer_access", "next_payment", "trial_end"):
        e["Subscription"].pop(campo, None)
    kiwify(e)
    assert c.plano == "elite" and c.assinatura["acesso_ate"]


def test_compra_com_outro_email_vai_para_a_conta_que_clicou(conta, kiwify):
    dono, curioso = conta(), conta(email=f"cartao-{uuid.uuid4().hex[:6]}@exemplo.com")
    kiwify(evento(email=curioso.email, s1=dono.id))
    assert (dono.plano, curioso.plano) == ("pro", "free")


def test_s1_invalido_volta_para_o_email(conta, kiwify):
    c = conta()
    kiwify(evento(email=c.email, s1="' OR 1=1 --"))
    assert c.plano == "pro"


def test_email_nao_confirmado_nao_herda_a_compra_de_outra_pessoa(cliente, conta, kiwify, caixa):
    c = conta(verificado=False)
    kiwify(evento(email=c.email))
    a = c.assinatura
    assert (a["plano"], a["confirmar_email"]) == ("free", True)
    assert "Confirme" in caixa[0].assunto and caixa[0].para == c.email
    assert cliente.post("/api/auth/confirmar-email", json={"token": caixa[0].token}).status_code == 200
    assert c.plano == "pro"


def test_quem_compra_sem_conta_recebe_o_link_e_entra_assinante(cliente, kiwify, caixa):
    email = f"novo-{uuid.uuid4().hex[:8]}@exemplo.com"
    kiwify(evento(email=email, plano="Elite Anual", frequencia="annually", valor=49990))
    assert "Elite" in caixa[0].assunto and "/definir-senha" in caixa[0].texto and "novo=1" in caixa[0].texto
    corpo = {"token": caixa[0].token, "senha": "Minha-senha-9", "name": "Comprador"}
    assert "Termos" in cliente.post("/api/auth/definir-senha", json=corpo).json()["detail"]
    r = cliente.post("/api/auth/definir-senha", json={**corpo, "accept_terms": True})
    assert r.status_code == 200, r.text
    j = cliente.get("/api/assinatura", headers={"Authorization": "Bearer " + r.json()["access_token"]}).json()
    assert (j["plano"], j["email_verificado"], j["frequencia"]) == ("elite", True, "annually")
    assert cliente.post("/api/auth/definir-senha", json={**corpo, "accept_terms": True}).status_code == 400  # uso único


def test_plano_desconhecido_em_compra_avulsa_pede_configuracao_e_aceita_reenvio(conta, kiwify, monkeypatch):
    c = conta()
    e = evento(email=c.email, plano="Curso", valor=12345)
    e.update(subscription_id=None, Subscription=None)
    kiwify(e, status=422)
    monkeypatch.setenv("KIWIFY_PRODUCT_MAP", '{"p1": "elite"}')
    assert kiwify(e) == "ativa"
    assert c.plano == "elite"


def test_eventos_sem_pagamento_nao_liberam(conta, kiwify):
    c = conta()
    for tipo, status in [("billet_created", "waiting_payment"), ("pix_created", "waiting_payment"), ("order_rejected", "refused"), ("order_approved", "refused")]:
        kiwify(evento(tipo, c.email, status=status))
    kiwify({"webhook_event_type": "abandoned_cart", "email": c.email})
    assert c.plano == "free"


def test_reembolso_recente_nao_zera_a_cota_ao_assinar_de_novo(conta, kiwify):
    c, sid, pedido = conta(), str(uuid.uuid4()), str(uuid.uuid4())
    kiwify(evento(email=c.email, assinatura=sid, pedido=pedido))
    from token_manager import consume_tokens, verificar_cota
    verificar_cota(c.id, "pro")
    consume_tokens(c.id, 4_000_000)
    kiwify(evento("order_refunded", c.email, assinatura=sid, pedido=pedido, status="refunded"))
    kiwify(evento(email=c.email))
    assert c.assinatura["cota"]["usados"] == 4_000_000


def test_migracao_dos_planos_antigos(conta):
    """Quem tem pagamento registrado mantém o plano; quem ganhou sem pagar volta ao gratuito."""
    pagou, nao_pagou, admin = conta(), conta(), conta()
    with db.transacao() as c:
        c.execute("DELETE FROM app_meta WHERE key = 'planos_migrados'")
        c.execute("UPDATE users SET role = 'elite' WHERE client_id = ?", (pagou.id,))
        c.execute("UPDATE users SET role = 'pro' WHERE client_id = ?", (nao_pagou.id,))
        c.execute("UPDATE users SET role = 'admin' WHERE client_id = ?", (admin.id,))
    db.insert_audit_log("" + pagou.id, "WEBHOOK_SUBSCRIPTION_UPDATED")
    billing.migrar_planos_antigos()
    billing.migrar_planos_antigos()  # a segunda não faz nada
    assert (pagou.plano, nao_pagou.plano, admin.plano) == ("elite", "free", "admin")
    # O primeiro evento de verdade substitui a estimativa.
    assert pagou.assinatura["origem"] == "legado"
