FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for ML libraries
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements-prod.txt .

# Install Python dependencies (CPU-only PyTorch for smaller image)
RUN pip install --no-cache-dir -r requirements-prod.txt

# Copy application code
COPY . .
# Falha antes do deploy se o contexto real estiver incompleto ou divergente.
RUN python -m data.release

# Create data directory for cache
RUN mkdir -p /app/data

# Expose port for container platforms such as Coolify
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8080')+'/health', timeout=3)"

# Run with single worker (GLiNER2 is not thread-safe)
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1"]
