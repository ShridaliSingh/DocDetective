FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --timeout=1000 -r requirements.txt

# Download the embedding model while building, so a restart does not download it again.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

COPY . .

# One process with several threads: the model is loaded once, and the rate-limit
# counters, index cache and upload queue all live in this process.
CMD ["sh", "-c", "gunicorn --chdir flask_app --workers 1 --threads 8 --timeout 120 --bind 0.0.0.0:${PORT:-7860} app:app"]
