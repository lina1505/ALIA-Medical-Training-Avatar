FROM python:3.11-slim

WORKDIR /app

# Dépendances système pour PaddleOCR + Pillow
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libsm6 libxext6 libxrender-dev libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Les fichiers RAG sont montés en volume read-only
# docker run -v /chemin/vers/data:/app/data ...
VOLUME ["/app/data"]

EXPOSE 8001

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
