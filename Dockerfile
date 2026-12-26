# ── InvestorIA — imagem única para o Render (ou qualquer host Docker) ──────────
# Duas etapas: 1) compila o site com Node, 2) roda o servidor Python, que entrega o dist/ da etapa 1.

# ── Etapa 1: site (React + Vite) ───────────────────────────────────────────────
FROM node:24-slim AS frontend-build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html vite.config.js ./
COPY src ./src
COPY public ./public
RUN npm run build

# ── Etapa 2: servidor (FastAPI + Agno) ─────────────────────────────────────────
# 3.12: a versão em que as dependências de agent/requirements.txt foram testadas.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY agent/requirements.txt ./agent/requirements.txt
RUN pip install --no-cache-dir -r agent/requirements.txt

COPY agent ./agent
COPY --from=frontend-build /app/dist ./dist

# O servidor não roda como root: uma falha nele não dá controle do contêiner.
RUN useradd --create-home --uid 10001 investoria
USER investoria

EXPOSE 8000

# O Render informa a porta em $PORT. Um processo só: os avisos em tempo real e o limite de requisições ficam
# na memória dele. O prazo de 10 s encerra as conexões de aviso abertas na hora de um novo deploy.
CMD ["sh", "-c", "cd agent && exec uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000} --timeout-graceful-shutdown 10 --no-server-header"]
