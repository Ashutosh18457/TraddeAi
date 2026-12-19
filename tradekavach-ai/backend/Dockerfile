FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install backend dependencies first for optimal Docker layer caching
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy and install the standalone quant-engine (`amie`) package and its ML dependencies
COPY quant-engine /opt/quant-engine
RUN pip install --no-cache-dir /opt/quant-engine

# Copy backend application source
COPY backend .

RUN useradd --create-home --shell /bin/sh appuser \
    && mkdir -p /app/uploads \
    && chown -R appuser:appuser /app /opt/quant-engine

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
