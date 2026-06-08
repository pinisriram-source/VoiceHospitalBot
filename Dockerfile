FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8000

COPY pyproject.toml .
RUN pip install --no-cache-dir \
    "fastapi>=0.136.3" \
    "psycopg2-binary>=2.9.10" \
    "sqlalchemy>=2.0.50" \
    "uvicorn>=0.49.0"

COPY backend.py database.py ./

EXPOSE 8000

CMD uvicorn backend:app --host 0.0.0.0 --port ${PORT}
