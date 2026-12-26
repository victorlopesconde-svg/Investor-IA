# InvestorIA

Site de análise e educação para quem investe na B3. As ferramentas sem IA são gratuitas; as que usam IA são
exclusivas de assinantes (planos Pro e Elite, vendidos pela Kiwify).

- **Site:** React 19 + Vite, CSS puro.
- **Servidor:** FastAPI (Python 3.12), PostgreSQL, assistente feito com o Agno.
- **Dados:** Yahoo Finance e Banco Central. **IA:** Groq e OpenAI, uma cobre a falha da outra.

A arquitetura e as regras do código estão em [CLAUDE.md](CLAUDE.md).

## Rodar no computador

Você precisa de Node 24 (ou 22.12 em diante), Python 3.12 e Docker (ou um PostgreSQL já instalado).

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }    # não apaga um .env que já existe
docker compose up -d                                      # banco de desenvolvimento
py -3.12 -m venv --clear .venv                            # --clear descarta um ambiente antigo ou de outro computador
.venv\Scripts\python -m pip install -r agent/requirements.txt
.venv\Scripts\python start_api.py                         # servidor em http://localhost:8000
```

No `.env`, preencha pelo menos uma chave de IA. Se ele veio de uma versão antiga, acrescente o `DATABASE_URL` que está em
`.env.example`.

**A porta 5432 já está em uso?** Então há um PostgreSQL instalado no computador. Dispense o Docker e crie nele o mesmo banco
(o comando pede a senha escolhida na instalação):

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE ROLE investoria LOGIN CREATEDB PASSWORD 'investoria_dev'" -c "CREATE DATABASE investoria_dev OWNER investoria"
```

Em outro terminal:

```powershell
npm install
npm run dev                          # site em http://localhost:5173
```

No Mac e no Linux, use `cp -n .env.example .env`, `python3.12` no lugar de `py -3.12` e `.venv/bin/python` no de
`.venv\Scripts\python`. As tabelas são criadas sozinhas na primeira vez. O plano pago pode ser testado sem pagar:

```powershell
.venv\Scripts\python agent/admin_cli.py cortesia voce@exemplo.com pro --dias 30
```

## Testes

```powershell
npm run lint
npm test
.venv\Scripts\python -m pip install -r agent/requirements-dev.txt
$env:TEST_DATABASE_URL = "postgresql://investoria:investoria_dev@localhost:5432/investoria_dev"
.venv\Scripts\python -m pytest tests
```

Os testes do servidor criam um banco próprio e o apagam no fim. Não usam internet, IA de verdade nem o seu `.env`.

## Colocar no ar (Render)

1. **Banco:** crie um PostgreSQL **pago** e copie o endereço interno para `DATABASE_URL`. O gratuito expira em 30 dias e
   depois é apagado, com as contas e as assinaturas dentro.
2. **Serviço:** crie um Web Service com **Docker**, apontando para este repositório. Caminho de verificação: `/api/health`.
   - Plano **Starter** (512 MB) ou maior. Nos testes, um servidor com esses limites atendeu 120 pessoas ao mesmo tempo.
     O gratuito dorme depois de 15 minutos sem visitas, e os alertas param.
   - **Uma instância só**: os avisos em tempo real, os alertas e os limites de uso ficam na memória do processo.
3. **Variáveis:** cadastre as de [.env.example](.env.example). Sem estas, algo importante não funciona:

   | Variável | Sem ela |
   |---|---|
   | `DATABASE_URL` | nada funciona |
   | `APP_URL` | os links dos e-mails apontam para o endereço errado |
   | `KIWIFY_WEBHOOK_TOKEN` | nenhum pagamento é liberado |
   | `EMAIL_FROM` e `RESEND_API_KEY` (ou `SMTP_*`) | quem compra sem ter conta não recebe o link de acesso |
   | `RSA_PRIVATE_KEY` e `RSA_PUBLIC_KEY` | todos são deslogados a cada publicação |
   | `ENCRYPTION_KEY` | as preferências são salvas sem criptografia |
   | `GROQ_API_KEY` ou `OPENAI_API_KEY` | não há IA. Documentos com IA busca melhor com a da OpenAI |

4. **Seus dados:** preencha `EMPRESA` em [src/config/site.js](src/config/site.js). Aparecem no rodapé, nos Termos e na
   Política de Privacidade.

### Kiwify

1. Em **Apps > Webhooks**, crie um webhook para `https://SEU-DOMINIO/api/webhooks/create-user`, com o mesmo token de
   `KIWIFY_WEBHOOK_TOKEN`.
2. Marque os eventos: compra aprovada, compra reembolsada, chargeback, assinatura renovada, atrasada e cancelada, e
   troca de plano.
3. Em cada produto, use `https://SEU-DOMINIO/obrigado` como página de obrigado.
4. Clique em **Testar Webhook** e confira em **Ver logs** se a resposta foi 200.
5. Faça uma compra de verdade do plano mais barato, veja o acesso ser liberado e peça o reembolso.

Se criar outros links de pagamento, atualize [src/config/planos.js](src/config/planos.js) e `_PLANO_POR_CHECKOUT` em
[agent/billing.py](agent/billing.py).

### Depois de publicar

- Crie sua conta pelo site e vire administrador: `python agent/admin_cli.py admin voce@exemplo.com`.
- Confira na auditoria se o IP registrado é o seu, e não o do Render. Se não for, ajuste `CLIENT_IP_HEADER`.
- Rode `python agent/admin_cli.py testar-ia` com as mesmas chaves do servidor. Com duas chaves, uma cobre a outra, e uma chave
  recusada passaria despercebida.
- Defina um teto de gasto nos painéis da OpenAI e da Groq.

## Administração

O `admin_cli.py` usa o `DATABASE_URL` do `.env`: confira na primeira linha da resposta em qual banco você está.

| Comando | O que faz |
|---|---|
| `usuarios` | lista contas e planos |
| `cortesia EMAIL pro\|elite [--dias N]` | libera um plano sem cobrança |
| `tirar-cortesia EMAIL` | retira a cortesia |
| `testar-ia` | confere se as chaves da OpenAI e da Groq estão valendo |
| `admin EMAIL` / `tirar-admin EMAIL` | dá ou tira o acesso de administrador |
| `revisar` | mostra pagamentos que precisam de conferência |
