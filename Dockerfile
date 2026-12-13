# API del SGA con las librerías del sistema de WeasyPrint (docs/ARCHITECTURE.md §7).
FROM ghcr.io/astral-sh/uv:python3.13-trixie-slim

# Pango y HarfBuzz para WeasyPrint; la imagen slim no trae fuentes: DejaVu.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=0 PYTHONUNBUFFERED=1
WORKDIR /app

# Primero las dependencias: esa capa se reutiliza mientras no cambie uv.lock.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev
COPY . .

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# Migra antes de servir (una sola instancia). `fastapi run` lee PORT; sin la variable, 8000.
CMD ["sh", "-c", "alembic upgrade head && exec fastapi run"]
