FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY . /app

# Create data dir for SQLite and admins.json
RUN mkdir -p /data
VOLUME ["/data"]

ENV DB_PATH=/data/ideahub.db \
    ADMINS_FILE=/data/admins.json

CMD ["python", "-m", "main"]

