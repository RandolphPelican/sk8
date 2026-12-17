FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# lets `python -m app.admin` work from any directory, including `fly ssh console`
ENV PYTHONPATH=/app

RUN useradd --create-home sk8
USER sk8

# exec: gunicorn gets Fly's stop signal and finishes requests in flight
CMD ["sh", "-c", "exec gunicorn app.main:app -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:${PORT}"]
