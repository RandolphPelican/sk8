FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Fly.io sets PORT; default 8080
ENV PORT=8080
# lets `python -m app.admin` work from any directory, including `fly ssh console`
ENV PYTHONPATH=/app
CMD sh -c "gunicorn app.main:app -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:${PORT}"
