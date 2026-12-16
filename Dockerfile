FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/slotbook.db

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home --uid 1000 slotbook \
    && mkdir -p /data \
    && chown -R slotbook:slotbook /app /data

USER slotbook

VOLUME ["/data"]

CMD ["python", "-m", "bot"]
