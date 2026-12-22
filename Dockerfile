FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY backend/pyproject.toml backend/
COPY backend/ndr_agent backend/ndr_agent
RUN pip install --no-cache-dir -e backend && useradd --system app
COPY --from=web /web/dist frontend/dist
USER app
EXPOSE 8000
# One process on purpose: customers and polling then share one rate limit per TMS key.
CMD ["uvicorn", "ndr_agent.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
