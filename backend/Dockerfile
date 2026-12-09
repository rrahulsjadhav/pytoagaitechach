FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

RUN pip install --no-cache-dir uv

WORKDIR /app

COPY backend/pyproject.toml backend/uv.lock /app/backend/
COPY backend/README.md /app/backend/README.md
COPY backend/src /app/backend/src
COPY backend/playground /app/backend/playground
COPY data /app/data

WORKDIR /app/backend

RUN uv sync --frozen --no-dev

EXPOSE 8000 8001

CMD ["uv", "run", "--no-sync", "uvicorn", "--app-dir", "playground", "documents_api:app", "--host", "0.0.0.0", "--port", "8000"]
