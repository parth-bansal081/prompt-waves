FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/app ./backend/app
COPY data/companies.json ./data/companies.json
COPY data/prices ./data/prices
COPY data/news ./data/news
COPY data/financials ./data/financials
COPY data/official_docs ./data/official_docs
COPY data/redteam ./data/redteam

ENV PYTHONPATH=/app/backend
ENV DB_PATH=/app/backend/data/snapshot.db
ENV PRICE_DATA_MODE=local
ENV PORT=10000

RUN mkdir -p /app/backend/data/cache && python -m app.bootstrap --seed

EXPOSE 10000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]