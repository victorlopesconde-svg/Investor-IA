- Use separate vanilla `.css` files for styling, never TailwindCSS or CSS-in-JS.
- Use `var(--signal-profit)` for positive values and `var(--signal-loss)` for negative values.
- Use the `lucide-react` library for icons.

# InvestorIA

SaaS de análise e educação para investidores da B3: site em React/Vite e servidor em FastAPI, com um assistente
de IA feito no **Agno**. Todo o produto e o código são em **português do Brasil**: textos, prompts, comentários e
mensagens de erro. Como instalar, testar e publicar está no [README.md](README.md).

## A regra do produto

**Tudo que usa IA é exclusivo de assinantes (Pro e Elite). O que não usa IA é gratuito.** Quem decide é o servidor:

- Rota com IA: `user: ComIA` (confere assinatura e cota) e execução por `_iniciar_tarefa_ia`.
- `ai_client._autorizar()` confere tudo de novo antes de cada chamada: uma rota que esqueça a trava não vira IA de graça.
- No site, `ia: true` em `src/config/recursos.js` e `<SoAssinante>` só escolhem o que mostrar. Não protegem nada.
- `tests/test_acesso.py` percorre todas as rotas com uma conta gratuita. Rota nova entra lá.

## Mapa

```
src/config/        recursos.js (lista única das ferramentas), planos.js (preços e links), site.js (dados da empresa)
src/lib/           funções puras: api.js, formato.js, calculos.js, ativo.js, importar.js, sse.js
src/components/    ui.jsx tem as peças básicas (Pagina, Cartao, Botao, Campo, Aviso, Falha...). Use-as antes de criar outra
src/pages/         uma tela por arquivo, com o .css de mesmo nome e um prefixo próprio nas classes (cart-, chat-, sim-...)
agent/api.py       TODAS as rotas. As regras para criar uma estão no topo do arquivo
agent/notifications_db.py   todo o SQL e o esquema do banco (init_db)
agent/billing.py   eventos da Kiwify e "qual é o plano desta pessoa agora?"
agent/market_data.py        Yahoo Finance e Banco Central, com cache
agent/analises.py, carteira.py      cálculos das ferramentas gratuitas
agent/agent.py     chat (Agno) e suas ferramentas. relatorios_ia.py: Raio-X, Dois Lados e comparação. documentos.py: Documentos com IA
```

Siga o padrão existente em vez de criar módulos ou routers novos.

## Servidor

- Os módulos se importam **sem pacote** (`from auth import ...`): `start_api.py` entra em `agent/` antes de subir.
- **Um processo e uma instância.** Avisos em tempo real, alertas agendados e limites de uso ficam na memória. Mesmo assim,
  a cada publicação o servidor antigo e o novo rodam juntos por um minuto: o que não pode acontecer duas vezes é
  decidido no banco, num comando só (como em `reservar_aviso`).
- Rotas são `def`, não `async def`: o FastAPI as executa fora do event loop, e banco ou cotações não travam os outros.
  A exceção é `/api/health`, que precisa responder mesmo com todas as vagas ocupadas.
- **Nada espera sem limite.** Uma fonte externa travada já parou o site inteiro. Toda chamada para fora tem prazo curto, e
  o Yahoo passa sempre por `_yahoo()` ou `session=_SESSAO`: depois de 3 falhas seguidas ninguém tenta por 30 segundos, e
  o `cache` entrega o último valor que tiver.
- Toda rota que chama IA, Yahoo ou grava no banco leva `@limiter.limit(...)` e o parâmetro `request: Request`.
- `require_permission(...)` vem **depois** de `user: Usuario` na assinatura da rota.
- Texto livre que vai para a IA passa por `protect_ai_route(texto)`.
- Erro que a pessoa deve ler: `ErroUsuario` ou `HTTPException` com `detail` em português. O resto vira mensagem genérica.
- Auditoria: `_auditar(tarefas, ...)`, que grava depois da resposta.
- `/api/admin/system_dump` é uma armadilha para varreduras, sem limite de propósito. `docs_url` fica desligado.

### Banco

PostgreSQL puro, sem ORM. O SQL usa `?` (traduzido para `%s`), então um `%` literal vira `%%`. Use `transacao()` quando
houver mais de um comando. Nada de dialeto do SQLite: `ON CONFLICT ... DO UPDATE`, `SERIAL` e
`to_char(now(), 'YYYY-MM-DD HH24:MI:SS')`. Milissegundos precisam de `BIGINT`. Coluna nova entra na lista de migração do
`init_db()`, que roda em toda subida. São poucas conexões, e os limites delas estão em `_get_pool()`: 8 segundos na fila, 30
por comando e nova tentativa em poucos segundos. Banco fora do ar vira erro 503, nunca 401 (que deslogaria a pessoa).

### Pagamentos

- `POST /api/webhooks/create-user` só aceita corpo assinado pela Kiwify (HMAC-SHA1 em `?signature=`). Não mude o endereço.
- O plano é **calculado** a cada requisição a partir de `subscriptions`. Nunca grave plano no usuário.
- Cada evento é processado uma vez (`webhook_events`). Reembolso e contestação cortam na hora; cancelamento mantém o
  acesso até o fim do período pago; atraso tem 3 dias de tolerância.
- `?s1=` no link de pagamento leva o código da conta. Compra feita só pelo e-mail exige e-mail confirmado.
- Quem sobe de plano fica com duas assinaturas na Kiwify: vale a maior, e o site avisa para cancelar a outra.

### IA

- Chat: Groq (`openai/gpt-oss-120b`), com a OpenAI de reserva. Relatórios e documentos: o contrário. Os modelos estão em
  `agent.py` e `ai_client.py`.
- O agente é criado a cada pergunta, **sem memória do Agno**: ela era compartilhada entre os clientes.
- Relatórios e alertas: o código calcula os fatos, a IA só explica, e o servidor descarta frases com número que não está nos fatos.
- Chat: as contas também são do código (`calcular`, `simular_renda_fixa`, `dividir_aporte`). O que muda com o tempo, como o
  imposto, vai no dado da ferramenta: de memória, o modelo erra.
- O produto é educativo. Nenhum texto, da IA ou do site, pode recomendar compra ou venda (regras da CVM). Pergunta que pede
  indicação passa por uma segunda leitura (`ai_client.sem_indicacao`), porque as instruções sozinhas não bastaram.
- Mudou uma instrução da IA? Os testes usam uma IA falsa: faça também algumas perguntas a uma de verdade.
- `analises.renda_fixa` repete a conta de `compararRendaFixa` (`src/lib/calculos.js`): mudou uma, mude a outra.
- Cotas em `token_manager.py`: Pro 5 milhões e Elite 15 milhões de tokens a cada 30 dias.

### Segurança

- Sessão: token de 15 minutos no `localStorage` (`investoria_token`) e renovação em cookie httpOnly restrito a `/api/auth`.
- Recurso externo novo no site exige atualizar a CSP em `http_security.py`.
- Arquivos enviados são lidos em outro processo, com tempo e memória limitados (`doc_extract.py`).
- `url_do_app()` vem da configuração, nunca do cabeçalho `Host`.
- O repositório no GitHub é público: não envie `.env`, `agent/keys/*.pem` nem dados de clientes.

## Site

- Toda busca tem carregamento, erro com "Tentar de novo" e estado vazio (`useBusca`, `Falha`, `Carregando`, `Vazio`).
- Dois temas (`data-theme`), só com variáveis de `src/index.css`. Gráficos usam `--chart-*` e nunca dois eixos.
- Confira em 390 px de largura e nos dois temas. Gráfico que mistura área, barra e linha usa `ComposedChart`.
- Dinheiro, porcentagem e data passam por `src/lib/formato.js`.

## Armadilhas

- **Agno fica na série 2.x**: a 3 muda a API do `Agent`.
- Depois de mudar `agent/requirements.in`, gere o `requirements.txt` com o comando escrito nele.
- Dados do Yahoo chegam com defeito: indicador de unit calculado por ação, dividend yield em unidade errada, abertura
  zerada. As correções estão em `market_data.py`; não leia o `yfinance` direto em outro lugar.
- Mudou os Termos ou a Privacidade? Atualize `VERSAO_DOS_TERMOS` (`config.py`) e `TERMOS_ATUALIZADOS_EM` (`site.js`).
- `site_inpirations/`, `video/`, `tmp/` e `Skills/` não fazem parte do site.
- O `.env` aponta para o banco de desenvolvimento. O de produção só entra para uma tarefa pontual, e sai em seguida.
