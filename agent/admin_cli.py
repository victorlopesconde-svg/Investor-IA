"""
admin_cli.py
Tarefas de administração que não têm tela. Usa o DATABASE_URL do .env (confira o banco na primeira linha).

    python agent/admin_cli.py usuarios                       lista contas e planos
    python agent/admin_cli.py cortesia fulano@x.com pro --dias 30
    python agent/admin_cli.py cortesia fulano@x.com elite    sem data para acabar
    python agent/admin_cli.py tirar-cortesia fulano@x.com
    python agent/admin_cli.py admin fulano@x.com             vira administrador
    python agent/admin_cli.py tirar-admin fulano@x.com
    python agent/admin_cli.py revisar                        compras com plano não identificado e estornos soltos
    python agent/admin_cli.py testar-ia                      as chaves da OpenAI e da Groq estão valendo?
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv

load_dotenv()

import psycopg

import billing
import notifications_db as db
from audit_log import log_action


def _conta(email: str) -> dict:
    user = db.get_user_by_email(email)
    if not user:
        sys.exit(f"Não existe conta com o e-mail {email}.")
    return user


def _mostrar(linhas: list, colunas: list) -> None:
    if not linhas:
        print("Nada encontrado.")
        return
    larguras = [max(len(c), *(len(str(l[c] if l[c] is not None else "-")) for l in linhas)) for c in colunas]
    print("  ".join(c.ljust(w) for c, w in zip(colunas, larguras)))
    for l in linhas:
        print("  ".join(str(l[c] if l[c] is not None else "-").ljust(w) for c, w in zip(colunas, larguras)))


def usuarios(_) -> None:
    with db.transacao() as conn:
        contas = [dict(u) for u in conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()]
    linhas = []
    for u in contas:
        a = billing.assinatura_atual(u)
        linhas.append({"email": u["email"], "plano": a["plano"], "situacao": a["status"], "origem": a["origem"],
                       "ate": (a["acesso_ate"] or "")[:10] or None, "confirmado": "sim" if u["email_verified"] else "não", "criada": u["created_at"]})
    _mostrar(linhas, ["email", "plano", "situacao", "origem", "ate", "confirmado", "criada"])


def cortesia(args) -> None:
    user = _conta(args.email)
    billing.conceder_cortesia(user, args.plano, args.dias)
    log_action("admin_cli", "GRANT_COURTESY", user["client_id"], new_value=f"{args.plano}:{args.dias or 'sem data'}")
    print(f"{args.email} agora tem o plano {args.plano}" + (f" por {args.dias} dias." if args.dias else ", sem data para acabar."))


def tirar_cortesia(args) -> None:
    user = _conta(args.email)
    achou = billing.remover_cortesia(user)
    log_action("admin_cli", "REVOKE_COURTESY", user["client_id"])
    print("Cortesia removida." if achou else "Esta conta não tinha cortesia.")


def _definir_role(args, role: str) -> None:
    user = _conta(args.email)
    with db.transacao() as conn:
        conn.execute("UPDATE users SET role = ? WHERE client_id = ?", (role, user["client_id"]))
    log_action("admin_cli", "SET_ROLE", user["client_id"], old_value=user["role"], new_value=role)
    print(f"{args.email}: {'administrador' if role == 'admin' else 'deixou de ser administrador'}.")


def revisar(_) -> None:
    with db.transacao() as conn:
        subs = conn.execute("SELECT email, plan, status, plan_name, last_order_id FROM subscriptions WHERE needs_review = 1").fetchall()
        soltos = conn.execute("SELECT order_id, event_type, email, received_at FROM webhook_events WHERE outcome = 'estorno_sem_assinatura'").fetchall()
    print("Liberadas como Pro porque o plano não foi reconhecido (configure KIWIFY_PRODUCT_MAP):")
    _mostrar([dict(s) for s in subs], ["email", "plan", "status", "plan_name", "last_order_id"])
    print("\nEstornos sem assinatura correspondente:")
    _mostrar([dict(s) for s in soltos], ["order_id", "event_type", "email", "received_at"])


def main() -> None:
    p = argparse.ArgumentParser(description="Administração do InvestorIA")
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("usuarios").set_defaults(f=usuarios)
    c = sub.add_parser("cortesia")
    c.add_argument("email"), c.add_argument("plano", choices=["pro", "elite"]), c.add_argument("--dias", type=int)
    c.set_defaults(f=cortesia)
    for nome, funcao in (("tirar-cortesia", tirar_cortesia), ("admin", lambda a: _definir_role(a, "admin")), ("tirar-admin", lambda a: _definir_role(a, "free"))):
        c = sub.add_parser(nome)
        c.add_argument("email")
        c.set_defaults(f=funcao)
    sub.add_parser("revisar").set_defaults(f=revisar)
    sub.add_parser("testar-ia")
    args = p.parse_args()

    if args.comando == "testar-ia":  # não precisa do banco
        import ai_client
        print(*ai_client.testar(), sep="\n")
        return

    if not os.getenv("DATABASE_URL"):
        sys.exit("DATABASE_URL não está configurada no .env.")
    destino = psycopg.conninfo.conninfo_to_dict(os.environ["DATABASE_URL"])
    print(f"Banco: {destino.get('dbname')} em {destino.get('host')}\n")
    db.init_db()
    billing.migrar_planos_antigos()
    args.f(args)
    db.fechar_pool()


if __name__ == "__main__":
    main()
