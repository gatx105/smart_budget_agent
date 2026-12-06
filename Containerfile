FROM docker.io/library/python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 appuser

COPY --chown=appuser:appuser agent/ agent/
COPY --chown=appuser:appuser database/ database/
COPY --chown=appuser:appuser tools/ tools/
COPY --chown=appuser:appuser main.py .

USER appuser

CMD ["python", "main.py"]
