"""Cadastro, entrada, sessão, senha e exclusão da conta."""
import uuid
from datetime import timedelta

import pytest

import api
import auth
import billing
import notifications_db as db
import oauth
from conftest import SENHA


def _email():
    return f"novo-{uuid.uuid4().hex[:10]}@exemplo.com"


def _cadastro(cliente, **k):
    return cliente.post("/api/auth/register", json={"name": "Ana Souza", "email": _email(), "password": SENHA, "accept_terms": True, **k})


def test_cadastro_entrada_e_plano_gratuito(cliente):
    email = _email()
    assert _cadastro(cliente, email=email.upper(), role="admin", plan="elite").status_code == 200
    assert "já tem conta" in _cadastro(cliente, email=email).json()["detail"]
    r = cliente.post("/api/auth/login", json={"email": f" {email} ", "password": SENHA})
    assert r.status_code == 200 and set(r.json()) == {"access_token", "token_type", "client_id", "name"}
    biscoito = r.headers["set-cookie"].lower()
    assert "httponly" in biscoito and "samesite=lax" in biscoito and "path=/api/auth" in biscoito
    v = cliente.get("/api/assinatura", headers={"Authorization": "Bearer " + r.json()["access_token"]}).json()
    assert (v["plano"], v["assinante"]) == ("free", False)


@pytest.mark.parametrize("campos, trecho", [
    ({"password": "curta1"}, "8 caracteres"), ({"password": "semnumeros"}, "número"), ({"password": "senha123"}, "comum"),
    ({"email": "sem-arroba"}, "e-mail"), ({"name": " "}, "nome"), ({"accept_terms": False}, "Termos"), ({"hp": "sou um robô"}, "Não foi possível"),
    ({"email": "fulano-silva@exemplo.com", "password": "fulano-silva9"}, "e-mail"),
])
def test_cadastro_recusa_dados_ruins(cliente, campos, trecho):
    r = _cadastro(cliente, **campos)
    assert r.status_code == 400 and trecho in r.json()["detail"]


def test_erro_de_validacao_nao_devolve_a_senha(cliente):
    r = cliente.post("/api/auth/register", json={"name": "Ana", "email": _email(), "password": "minha-senha-secreta" * 20})
    assert r.status_code == 422 and "secreta" not in r.text and "senha" in r.json()["detail"]


def test_login_trava_depois_de_muitas_senhas_erradas(cliente, conta):
    c = conta()
    erradas = [cliente.post("/api/auth/login", json={"email": c.email, "password": f"errada{i}"}).status_code for i in range(9)]
    assert erradas == [401] * 8 + [429]
    assert cliente.post("/api/auth/login", json={"email": c.email, "password": SENHA}).status_code == 429
    a, b = (cliente.post("/api/auth/login", json={"email": e, "password": "x"}).json() for e in (conta().email, "nao-existe@exemplo.com"))
    assert a == b  # não revela quem tem conta


def test_sessao_troca_o_cookie_e_detecta_copia_roubada(cliente, conta, monkeypatch):
    c = conta()
    cliente.post("/api/auth/login", json={"email": c.email, "password": SENHA})
    roubado = {k: cliente.cookies.get(k) for k in (api.REFRESH_COOKIE_NAME, api.REFRESH_COOKIE_ID_NAME)}
    r = cliente.post("/api/auth/refresh")
    assert r.status_code == 200 and cliente.cookies.get(api.REFRESH_COOKIE_NAME) != roubado[api.REFRESH_COOKIE_NAME]
    legitimo = dict(cliente.cookies)

    def renovar(cookies):
        cliente.cookies.clear()
        return cliente.post("/api/auth/refresh", json={"refresh_token": cookies[api.REFRESH_COOKIE_NAME], "refresh_token_id": cookies[api.REFRESH_COOKIE_ID_NAME]}).status_code

    assert renovar(roubado) == 200  # duas abas ao mesmo tempo: dentro da tolerância
    monkeypatch.setattr(auth, "_TOLERANCIA_ROTACAO", timedelta(seconds=-1))
    assert renovar(roubado) == 401  # cópia usada depois: a sessão inteira cai
    assert renovar(legitimo) == 401


def test_sair_encerra_a_sessao_no_servidor(cliente, conta):
    c = conta()
    cliente.post("/api/auth/login", json={"email": c.email, "password": SENHA})
    copia = {"refresh_token": cliente.cookies.get(api.REFRESH_COOKIE_NAME), "refresh_token_id": cliente.cookies.get(api.REFRESH_COOKIE_ID_NAME)}
    assert cliente.post("/api/auth/logout").status_code == 200
    assert not cliente.cookies.get(api.REFRESH_COOKIE_NAME)
    assert cliente.post("/api/auth/refresh", json=copia).status_code == 401


def test_trocar_a_senha_derruba_as_outras_sessoes(cliente, conta):
    c = conta()
    antiga = c.h
    assert c.post("/api/auth/alterar-senha", {"senha_atual": "errada", "senha_nova": "Outra-senha-77"}).status_code == 400
    r = c.post("/api/auth/alterar-senha", {"senha_atual": SENHA, "senha_nova": "Outra-senha-77"})
    assert r.status_code == 200
    assert cliente.get("/api/assinatura", headers=antiga).status_code == 401
    assert cliente.get("/api/assinatura", headers={"Authorization": "Bearer " + r.json()["access_token"]}).status_code == 200
    assert cliente.post("/api/auth/login", json={"email": c.email, "password": SENHA}).status_code == 401


def test_esqueci_a_senha(cliente, conta, caixa):
    c = conta(verificado=False)
    r = [cliente.post("/api/auth/esqueci-senha", json={"email": e}) for e in (c.email, "ninguem@exemplo.com")]
    assert r[0].json() == r[1].json() and [m.para for m in caixa] == [c.email]
    link = caixa[0].token
    assert "8 caracteres" in cliente.post("/api/auth/definir-senha", json={"token": link, "senha": "x"}).json()["detail"]  # não gasta o link
    assert cliente.post("/api/auth/definir-senha", json={"token": link, "senha": "Nova-senha-55"}).status_code == 200
    assert cliente.post("/api/auth/definir-senha", json={"token": link, "senha": "Nova-senha-66"}).status_code == 400
    assert cliente.post("/api/auth/login", json={"email": c.email, "password": "Nova-senha-55"}).status_code == 200
    assert db.get_user_by_id(c.id)["email_verified"] == 1  # quem abriu o link provou ser dono do e-mail
    assert "alterada" in caixa[1].assunto


def test_link_novo_invalida_o_anterior_e_ha_limite_de_envios(cliente, conta, caixa):
    c = conta()
    for _ in range(5):
        cliente.post("/api/auth/esqueci-senha", json={"email": c.email})
    assert len(caixa) == 3
    assert cliente.post("/api/auth/definir-senha", json={"token": caixa[0].token, "senha": "Nova-senha-55"}).status_code == 400
    assert cliente.post("/api/auth/confirmar-email", json={"token": caixa[2].token}).status_code == 400  # link de outra finalidade
    assert cliente.post("/api/auth/definir-senha", json={"token": caixa[2].token, "senha": "Nova-senha-55"}).status_code == 200


def test_sem_servico_de_email_a_tela_avisa(cliente):
    assert cliente.post("/api/auth/esqueci-senha", json={"email": "a@exemplo.com"}).status_code == 503


def test_salvar_o_perfil_nao_muda_plano_nem_email(conta):
    c = conta()
    r = c.post(f"/api/perfil/{c.id}", {"name": "Ana", "email": "outro@exemplo.com", "role": "admin", "plan": "elite", "token_limit": 9, "settings": {"theme": "light"}})
    assert r.status_code == 200
    p = c.get(f"/api/perfil/{c.id}").json()
    assert (p["name"], p["email"], p["settings"], c.plano) == ("Ana", c.email, {"theme": "light"}, "free")
    assert not {"password_hash", "session_version", "role"} & set(p)


@pytest.mark.parametrize("foto, ok", [
    ("data:image/png;base64,iVBORw0KGgo=", True), ("https://lh3.googleusercontent.com/a/x", True), (None, True),
    ("https://rastreador.exemplo.com/x.png", False), ("javascript:alert(1)", False), ("data:image/svg+xml;base64,PHN2Zz4=", False),
    ("data:image/png;base64,PHN2Zz4=", False), ("https://googleusercontent.com.exemplo.com/x", False),
])
def test_foto_do_perfil(conta, foto, ok):
    c = conta()
    assert (c.post(f"/api/perfil/{c.id}", {"name": "Ana", "photo_url": foto}).status_code == 200) == ok


def _google(monkeypatch, email):
    monkeypatch.setattr(oauth, "verify_google_token", lambda t: {"email": email, "name": "Ana Google", "picture": "https://lh3.googleusercontent.com/a/x"} if t == "ok" else None)


def test_entrada_com_google_cria_conta_gratuita(cliente, monkeypatch):
    _google(monkeypatch, _email())
    assert cliente.post("/api/auth/google", json={"id_token": "falso"}).status_code == 401
    r = cliente.post("/api/auth/google", json={"id_token": "ok"}).json()
    a = cliente.get("/api/assinatura", headers={"Authorization": "Bearer " + r["access_token"]}).json()
    assert (a["plano"], a["email_verificado"]) == ("free", True)


def test_google_toma_a_conta_que_outro_criou_com_o_meu_email(cliente, conta, monkeypatch):
    invasor = conta(verificado=False)  # cadastrou com o e-mail da vítima e ficou esperando
    sessao = invasor.h
    _google(monkeypatch, invasor.email)
    assert cliente.post("/api/auth/google", json={"id_token": "ok"}).status_code == 200
    assert cliente.get("/api/assinatura", headers=sessao).status_code == 401
    assert cliente.post("/api/auth/login", json={"email": invasor.email, "password": SENHA}).status_code == 401


def test_exportar_e_excluir_a_conta(cliente, conta, monkeypatch):
    c = conta()
    c.pedir("PUT", "/api/carteira", json={"posicoes": [{"ticker": "PETR4", "quantidade": 10, "preco_medio": 30}]})
    dados = c.get("/api/conta/exportar")
    assert dados.json()["carteira"][0]["ticker"] == "PETR4" and "password_hash" not in dados.text
    assert c.post("/api/conta/excluir", {"senha": "errada"}).status_code == 400
    sessao = c.h
    monkeypatch.setitem(billing.NOMES_DOS_PLANOS, "x", "x")
    assert c.post("/api/conta/excluir", {"senha": SENHA}).status_code == 200
    assert cliente.get("/api/assinatura", headers=sessao).status_code == 401
    assert db.get_positions(c.id) == [] and db.get_user_by_email(c.email) is None


def test_excluir_com_assinatura_ativa_pede_confirmacao_e_a_compra_continua_valendo(cliente, conta, kiwify):
    from conftest import evento
    c = conta()
    kiwify(evento(email=c.email))
    r = c.post("/api/conta/excluir", {"senha": SENHA})
    assert (r.status_code, r.json()["code"]) == (409, "assinatura_ativa")
    assert c.post("/api/conta/excluir", {"senha": SENHA, "ciente_da_assinatura": True}).status_code == 200
    assert conta(email=c.email).plano == "pro"  # voltou com o mesmo e-mail


def test_sem_token_ou_com_token_forjado(cliente):
    import jwt
    forjado = jwt.encode({"client_id": "x", "type": "access", "versao": 0}, "segredo-qualquer-com-mais-de-32-letras", algorithm="HS256")
    for cabecalho in ({}, {"Authorization": "Bearer lixo"}, {"Authorization": f"Bearer {forjado}"}):
        assert cliente.get("/api/assinatura", headers=cabecalho).status_code == 401


def test_abas_demais_cedem_a_vez_sem_afetar_as_outras():
    import asyncio
    import notification_state as canais

    async def cenario():
        filas = [canais.abrir_canal("cliente-das-abas") for _ in range(canais.MAX_ABAS + 1)]
        assert filas[0].get_nowait() is None  # a mais antiga recebe o pedido de encerrar
        assert all(f.empty() for f in filas[1:])
        await canais.dispatch_notification("cliente-das-abas", {"title": "PETR4"})
        assert filas[0].empty() and all(f.get_nowait()["title"] == "PETR4" for f in filas[1:])
        for f in filas:
            canais.fechar_canal("cliente-das-abas", f)
        assert "cliente-das-abas" not in canais._filas

    asyncio.run(cenario())
