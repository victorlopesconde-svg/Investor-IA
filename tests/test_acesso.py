"""Quem pode usar o quê: IA só para assinantes, e cada pessoa só vê o que é dela."""
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

import ai_client
import api
import documentos
import monitor_agent
import notifications_db as db
from conftest import PRECOS
from erros import AssinaturaNecessaria

PUBLICAS = {
    "/api/auth/register", "/api/auth/login", "/api/auth/google", "/api/auth/refresh", "/api/auth/logout", "/api/auth/esqueci-senha",
    "/api/auth/definir-senha", "/api/auth/confirmar-email", "/api/config/publica", "/api/webhooks/create-user", "/api/mercado/taxas",
    "/api/mercado/altas-e-quedas", "/api/status", "/api/health", "/api/admin/system_dump",
}
# Um pedido válido para cada rota que usa IA.
IA = {
    "/api/chat": {"json": {"message": "O que é P/L?", "session_id": "conv_1"}},
    "/api/ia/dois-lados": {"json": {"ticker": "PETR4"}},
    "/api/ia/raio-x": {"json": {}},
    "/api/ia/comparacao": {"json": {"tickers": "PETR4,VALE3"}},
    "/api/paginas/upload": {"files": {"file": ("nota.txt", b"Receita de 10 milhoes no trimestre.")}},
    "/api/paginas/chat": {"json": {"session_id": "x", "message": "Qual foi a receita?"}},
}


def _dependencias(dep):
    yield dep.call
    for d in dep.dependencies:
        yield from _dependencias(d)


def _rotas():
    return [r for r in api.app.routes if getattr(r, "dependant", None) and r.path.startswith("/api")]


def test_toda_rota_exige_login_a_nao_ser_as_publicas():
    abertas = {r.path for r in _rotas() if api.get_current_user not in _dependencias(r.dependant)}
    assert abertas == PUBLICAS


def test_a_lista_de_rotas_com_ia_deste_teste_esta_completa():
    """Se alguém criar uma rota com IA, este teste falha até ela entrar na lista e ser testada abaixo."""
    assert {r.path for r in _rotas() if api._com_ia in _dependencias(r.dependant)} == set(IA)


@pytest.mark.parametrize("rota", sorted(IA))
def test_gratuito_nao_usa_ia_e_nao_gera_custo(conta, ia, rota):
    r = conta().pedir("POST", rota, **IA[rota])
    assert (r.status_code, r.json()["code"]) == (402, "assinatura_necessaria")
    assert ia.chamadas == []


def test_gratuito_passa_por_todas_as_rotas_sem_acionar_a_ia(conta, ia):
    """Percorre o site inteiro com uma conta gratuita, inclusive alertas e carteira."""
    c = conta()
    trocas = {"ticker": "PETR4", "client_id": c.id, "task_id": "x", "report_id": "x", "session_id": "x", "conv_id": "x"}
    posicoes = [{"ticker": t, "quantidade": 10, "preco_medio": 30, "meta": 50} for t in ("PETR4", "VALE3")]
    alertas = [{"id": 1, "ticker": "PETR4", "condition": "price_drop", "threshold": 5}]
    corpos = {"/api/carteira": {"posicoes": posicoes}, "/api/alertas/sync": {"client_id": c.id, "alerts": alertas}, "/api/carteira/aporte": {"aporte": 1000}, "/api/perfil/{client_id}": {"name": "Ana"}}
    respostas = {}
    for r in _rotas():
        for metodo in r.methods - {"HEAD"}:
            if r.path in PUBLICAS | {"/api/conta/excluir", "/api/notificacoes/stream/{client_id}"}:
                continue
            url = re.sub(r"\{(\w+)\}", lambda m: trocas[m.group(1)], r.path)
            params = {"tickers": "PETR4,VALE3" if "comparar" in url else "PETR4,VALE3,ITUB4,BBAS3,WEGE3", "tipo": "raio_x"}
            respostas[f"{metodo} {r.path}"] = c.pedir(metodo, url, params=params, json=corpos.get(r.path, {})).status_code
    assert ia.chamadas == []
    assert not [k for k, s in respostas.items() if s >= 500], respostas
    gratuitas = ("acao", "analise-tecnica", "insights", "backtesting", "formula-magica", "comparar", "carteira", "preco-justo", "alertas", "historico", "verificar")
    assert {k: s for k, s in respostas.items() if any(f"/{g}" in k for g in gratuitas) and "/api/ia/" not in k and s != 200} == {}


def test_assinante_usa_todos_os_recursos_de_ia(assinante, ia):
    c = assinante()
    c.pedir("PUT", "/api/carteira", json={"posicoes": [{"ticker": t, "quantidade": 10, "preco_medio": 30} for t in ("PETR4", "VALE3", "ITUB4")]})
    item = lambda t, f: {"titulo": t, "argumento": "Este ponto ajuda a entender a empresa com calma.", "fatos": [f]}
    ia.resposta = {
        "resumo": "Empresa de energia do Brasil.", "visao_geral": "Carteira com poucos ativos.",
        "a_favor": [item("Lucro", "F1"), item("Margem", "F2")], "contra": [item("Dívida", "F3"), item("Oscila", "F4")],
        "pontos_fortes": [item("Renda", "F1")], "pontos_de_atencao": [item("Peso", "F2"), item("Setor", "F3")],
        "diferencas": [item("Preço", "F1"), item("Lucro", "F2")], "perguntas": ["Qual é o seu prazo?"], "acompanhar": [], "noticias": [],
    }
    for rota, chave in (("/api/ia/dois-lados", "a_favor"), ("/api/ia/raio-x", "pontos_de_atencao"), ("/api/ia/comparacao", "diferencas")):
        t = c.esperar(c.pedir("POST", rota, **IA[rota]))
        assert t["status"] == "completed", (rota, t)
        assert len(t["resultado"]["conteudo"][chave]) == 2

    ia.resposta = "PETR4 é da Petrobras."
    r = c.pedir("POST", "/api/chat", **IA["/api/chat"])
    assert c.esperar(r)["status"] == "completed"
    s = c.get(f"/api/chat/status/{r.json()['task_id']}").json()
    assert (s["status"], s["response"], s["tickers"]) == ("completed", "PETR4 é da Petrobras.", ["PETR4"])

    doc = c.pedir("POST", "/api/paginas/upload", **IA["/api/paginas/upload"])
    assert doc.status_code == 200, doc.text
    t = c.esperar(c.post("/api/paginas/chat", {"session_id": doc.json()["session_id"], "message": "Qual foi a receita?"}))
    assert (t["status"], t["resultado"]) == ("completed", "PETR4 é da Petrobras.")
    assert c.assinatura["cota"]["usados"] >= 5000


def test_fim_da_assinatura_bloqueia_na_hora_com_o_mesmo_login(assinante, ia):
    c = assinante()
    token = c.h
    assert c.cliente.post("/api/chat", json={"message": "oi", "session_id": c.id}, headers=token).status_code == 200
    with db.transacao() as conn:
        conn.execute("UPDATE subscriptions SET status = 'reembolsada' WHERE client_id = ?", (c.id,))
    assert c.cliente.post("/api/chat", json={"message": "oi", "session_id": c.id}, headers=token).status_code == 402
    assert c.get("/api/ia/relatorios?tipo=raio_x").status_code == 402


def test_cota_esgotada_bloqueia_a_ia_mas_nao_o_resto(assinante, ia):
    c = assinante()
    assert c.post("/api/chat", {"message": "oi", "session_id": c.id}).status_code == 200
    with db.transacao() as conn:
        conn.execute("UPDATE users SET tokens_used = 5000000 WHERE client_id = ?", (c.id,))
    antes = len(ia.chamadas)
    r = c.post("/api/ia/dois-lados", {"ticker": "PETR4"})
    assert (r.status_code, r.json()["code"]) == (429, "cota_esgotada")
    assert c.get("/api/ia/relatorios?tipo=dois_lados").status_code == 200
    assert c.get("/api/acao/PETR4").status_code == 200
    assert len(ia.chamadas) - antes <= 1  # só a pergunta anterior, que ainda podia estar rodando


def test_segunda_trava_dentro_do_modulo_de_ia(conta, ia):
    """Mesmo que uma rota nova esqueça a permissão, ai_client recusa."""
    with pytest.raises(AssinaturaNecessaria):
        ai_client.gerar(conta().id, "sistema", "pergunta")
    with pytest.raises(AssinaturaNecessaria):
        ai_client.embeddings("id-que-nao-existe", ["texto"])
    assert ia.chamadas == []


def test_alerta_de_gratuito_usa_texto_pronto_e_o_de_assinante_usa_ia(conta, assinante, ia):
    ia.resposta = {"title": "Texto da IA", "body": "PETR4 caiu 10,0% hoje.", "severity": "warning"}
    for c, titulo in ((conta(), "PETR4 caiu 10,0% hoje"), (assinante(), "Texto da IA")):
        antes = len(ia.chamadas)
        c.post("/api/alertas/sync", {"client_id": c.id, "alerts": [{"id": 1, "ticker": "PETR4", "condition": "price_drop", "threshold": 5}]})
        assert c.post("/api/notificacoes/verificar-agora").json()["dispatched"] == 1
        assert c.post("/api/notificacoes/verificar-agora").json()["dispatched"] == 0  # um aviso por pregão
        assert c.get(f"/api/notificacoes/historico/{c.id}").json()["notifications"][0]["title"] == titulo
        assert (len(ia.chamadas) > antes) == (titulo == "Texto da IA")


def test_no_maximo_dois_pedidos_de_ia_ao_mesmo_tempo(assinante):
    c = assinante()
    assert db.create_ai_task(str(uuid.uuid4()), c.id) and db.create_ai_task(str(uuid.uuid4()), c.id)
    r = c.post("/api/chat", {"message": "oi", "session_id": c.id})
    assert (r.status_code, r.json()["code"]) == (429, "ia_ocupada")


def test_erro_do_provedor_nao_vaza_detalhes(assinante, ia):
    ia.falhar = True
    c = assinante()
    t = c.esperar(c.post("/api/ia/dois-lados", {"ticker": "PETR4"}))
    assert t["status"] == "error" and "sk-" not in t["error"] and "indisponível" in t["error"]


# ── Cada um só vê o que é seu ─────────────────────────────────────────────────────────────────────────────────

def test_uma_pessoa_nao_alcanca_os_dados_de_outra(assinante, ia):
    dono, outro = assinante(), assinante()
    conversa = "conv_" + dono.id[:8]
    tarefa = dono.post("/api/chat", {"message": "segredo", "session_id": conversa})
    dono.esperar(tarefa)
    tarefa = tarefa.json()["task_id"]
    sid = dono.pedir("POST", "/api/paginas/upload", **IA["/api/paginas/upload"]).json()["session_id"]
    db.save_report("rel-" + dono.id, dono.id, "raio_x", "carteira", {"segredo": 1})

    for metodo, rota, corpo in [
        ("GET", f"/api/perfil/{dono.id}", None), ("POST", f"/api/perfil/{dono.id}", {"name": "Invasor"}),
        ("GET", f"/api/chat/conversas/{dono.id}", None),
        ("GET", f"/api/paginas/cliente/{dono.id}", None), ("GET", f"/api/notificacoes/historico/{dono.id}", None),
        ("POST", f"/api/notificacoes/testar/{dono.id}", None), ("GET", f"/api/notificacoes/stream/{dono.id}", None),
        ("POST", "/api/alertas/sync", {"client_id": dono.id, "alerts": []}),
    ]:
        assert outro.pedir(metodo, rota, json=corpo).status_code == 403, rota
    for metodo, rota in [("GET", f"/api/chat/conversa/{conversa}"), ("DELETE", f"/api/chat/conversa/{conversa}"), ("DELETE", f"/api/paginas/sessao/{sid}"),
                         ("GET", f"/api/ia/tarefa/{tarefa}"), ("GET", f"/api/chat/status/{tarefa}"), ("GET", f"/api/ia/relatorios/rel-{dono.id}")]:
        assert outro.pedir(metodo, rota).status_code == 404, rota
    t = outro.esperar(outro.post("/api/paginas/chat", {"session_id": sid, "message": "Qual foi a receita?"}))
    assert t == {"status": "error", "error": "Documento não encontrado. Envie o arquivo de novo."}

    assert dono.get(f"/api/chat/conversa/{conversa}").json()["messages"][0]["text"] == "segredo"
    assert [d["session_id"] for d in dono.get(f"/api/paginas/cliente/{dono.id}").json()["documents"]] == [sid]


def test_chat_guarda_a_conversa_e_nao_a_mostra_a_outra_pessoa(assinante, ia):
    dono, outro = assinante(), assinante()
    conv = "conv_" + dono.id[:8]
    pergunta = {"message": "O que eu disse antes?", "session_id": conv}
    dono.esperar(dono.post("/api/chat", {"message": "Tenho 7 milhões investidos", "session_id": conv}))
    antes = len(ia.chamadas)
    assert outro.post("/api/chat", pergunta).status_code == 404  # o mesmo id de conversa, em outra conta
    assert len(ia.chamadas) == antes

    dono.esperar(dono.post("/api/chat", pergunta))
    assert "7 milhões" in str([m.content for m in ia.chamadas[-1]["mensagens"]])
    assert [c["title"] for c in dono.get(f"/api/chat/conversas/{dono.id}").json()["conversations"]] == ["Tenho 7 milhões investidos"]
    assert [m["role"] for m in dono.get(f"/api/chat/conversa/{conv}").json()["messages"]] == ["user", "ai", "user", "ai"]


def test_auditoria_so_para_admin(conta, assinante):
    assert conta().get("/api/admin/audit-logs").status_code == 403
    assert assinante("elite").get("/api/admin/audit-logs").status_code == 403
    chefe = conta()
    with db.transacao() as c:
        c.execute("UPDATE users SET role = 'admin' WHERE client_id = ?", (chefe.id,))
    assert chefe.get("/api/admin/audit-logs").status_code == 200


# ── Site e entradas estranhas ─────────────────────────────────────────────────────────────────────────────────

def test_o_site_nao_entrega_arquivos_de_fora_da_pasta(cliente, tmp_path, monkeypatch):
    site = tmp_path / "dist"
    site.mkdir()
    (site / "index.html").write_text("SITE")
    (site / "robots.txt").write_text("ROBOTS")
    (tmp_path / ".env").write_text("SEGREDO")
    monkeypatch.setattr(api, "_DIST", site.resolve())
    for caminho in ("/..%2f.env", "/%2e%2e/.env", "/..%5c.env", "/%2e%2e%2f%2e%2e%2f.env", "/" + str(tmp_path / ".env").replace("\\", "/").replace(":", "%3A"), "/a%00b"):
        assert "SEGREDO" not in cliente.get(caminho).text, caminho
    assert cliente.get("/robots.txt").text == "ROBOTS"
    assert cliente.get("/carteira").text == "SITE"
    assert cliente.get("/api/nao-existe").status_code == 404
    assert cliente.get("/openapi.json").text == "SITE"


def test_limite_de_requisicoes_nao_e_furado_trocando_a_acao(conta):
    c = conta()
    api.limiter.enabled = True
    codigos = list(PRECOS)
    respostas = [c.get(f"/api/acao/{codigos[i % len(codigos)]}") for i in range(32)]
    assert [r.status_code for r in respostas].count(200) == 30
    assert respostas[-1].json()["code"] == "limite_de_requisicoes"


@pytest.mark.parametrize("rota", ["/api/acao/..%2f..%2fetc", "/api/acao/PETR4;DROP", "/api/analise-tecnica/PETR4?period=100y", "/api/backtesting/PETR4?bb_std=nan",
                                  "/api/backtesting/PETR4?slow_ma=99999999", "/api/backtesting/PETR4?fast_ma=50&slow_ma=20", "/api/comparar?tickers=PETR4",
                                  "/api/formula-magica?tickers=" + "A" * 300, "/api/notificacoes/historico/x?limit=-1"])
def test_parametros_absurdos_recebem_erro_claro(conta, rota):
    r = conta().get(rota)
    assert r.status_code in (400, 404, 422) and isinstance(r.json()["detail"], str), r.text


def test_corpo_gigante_e_recusado(conta):
    c = conta()
    assert c.post(f"/api/perfil/{c.id}", {"name": "x" * 2_000_000}).status_code == 413


def test_documento_grande_ou_de_tipo_estranho(assinante, monkeypatch):
    c = assinante()
    enviar = lambda nome, dados: c.pedir("POST", "/api/paginas/upload", files={"file": (nome, dados)})
    assert enviar("virus.exe", b"MZ").status_code == 415
    assert enviar("vazio.txt", b"").status_code == 422
    assert enviar("falso.pdf", b"nao sou pdf").status_code == 422
    assert enviar("../../../etc/passwd.txt", b"conteudo").json()["filename"] == "passwd.txt"
    monkeypatch.setattr(documentos, "MAX_DOCUMENTOS", 1)
    assert enviar("b.txt", b"mais um").json()["code"] == "limite_de_documentos"


def test_um_arquivo_por_vez_por_pessoa(assinante):
    c = assinante()
    enviar = lambda: c.pedir("POST", "/api/paginas/upload", files={"file": ("a.txt", b"conteudo")})
    api._enviando.add(c.id)
    assert (enviar().status_code, enviar().json()["code"]) == (409, "envio_em_andamento")
    api._enviando.discard(c.id)
    assert enviar().status_code == 200 and c.id not in api._enviando


def test_publicacao_no_meio_das_respostas(assinante, monkeypatch):
    """O servidor que está saindo entrega o que já está a caminho e avisa na hora quem ficou sem resposta."""
    monkeypatch.setattr(api, "_executor_ia", ThreadPoolExecutor(2))
    solta = threading.Event()
    pessoas = [assinante() for _ in range(3)]
    funcoes = [lambda: solta.wait(5), lambda: time.sleep(0.2) or {"texto": "pronta"}, lambda: {"texto": "nem começou"}]
    ids = [api._iniciar_tarefa_ia(p.id, f)["task_id"] for p, f in zip(pessoas, funcoes)]
    api._encerrar_tarefas_ia(espera=0.6)
    travada, quase, na_fila = (p.get(f"/api/ia/tarefa/{i}").json() for p, i in zip(pessoas, ids))
    solta.set()
    assert quase == {"status": "completed", "resultado": {"texto": "pronta"}}
    assert travada["status"] == na_fila["status"] == "error" and "Envie de novo" in travada["error"]


def test_dois_servidores_juntos_mandam_um_aviso_so(conta):
    c = conta()
    c.post("/api/alertas/sync", {"client_id": c.id, "alerts": [{"id": 1, "ticker": "PETR4", "condition": "price_drop", "threshold": 5}]})
    with ThreadPoolExecutor(6) as servidores:
        avisos = list(servidores.map(lambda _: monitor_agent._preparar(c.id), range(6)))
    assert sum(map(len, avisos)) == 1 and monitor_agent._preparar(c.id) == []
    with db.transacao() as conn:  # no pregão seguinte, avisa de novo
        conn.execute("UPDATE alert_cooldowns SET last_fired = ? WHERE alert_id = ?",
                     ((datetime.now(timezone.utc) - timedelta(hours=13)).replace(tzinfo=None).isoformat(), f"{c.id}:1"))
    assert len(monitor_agent._preparar(c.id)) == 1
