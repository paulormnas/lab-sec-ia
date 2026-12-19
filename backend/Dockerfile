FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY notes ./notes
RUN useradd --system --uid 10001 app && mkdir -p /app/storage && chown app /app/storage

FROM base AS testes
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests ./tests
COPY --from=db . ./db
USER app

# estágio padrão (api, worker, migrate): sem dependências de teste
FROM base AS producao
COPY --from=db . ./db
USER app
CMD ["uvicorn", "notes.app:app_do_ambiente", "--factory", "--host", "0.0.0.0", "--port", "8000"]
