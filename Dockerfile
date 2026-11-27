# YurtDesk — tek kapsayıcı. Ayarlar ortam değişkeniyle verilir (bkz. .env.example).
#   docker build -t yurtdesk .
#   docker run -p 8501:8501 --env-file .env -v yurtdesk-veri:/app/veri yurtdesk
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

# Bağımlılıklar ayrı katmanda: kod değişince yeniden kurulmaz.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN useradd --create-home app && mkdir -p veri && chown -R app:app veri
USER app

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["uv", "run", "--no-sync", "streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
