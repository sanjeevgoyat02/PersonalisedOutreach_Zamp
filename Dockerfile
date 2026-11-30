# Single container: build the SPA, serve it + the API from FastAPI on $PORT.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/pyproject.toml backend/
COPY backend/app backend/app
# editable install keeps app/ at /app/backend so config.ROOT resolves to /app
RUN pip install --no-cache-dir -e ./backend
COPY config config
COPY --from=web /web/dist frontend/dist
# data/demo_cassettes ships the recorded demo runs, so the deployed app can fall back to replay
# (CACHE_DIR=/app/data/demo_cassettes LLM_CACHE=replay AS_OF=<recording date>)
COPY data data
ENV PORT=8000 DB_PATH=/app/data/hookline.db
EXPOSE 8000
WORKDIR /app/backend
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
