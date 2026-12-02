FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    NLTK_DATA=/opt/nltk_data \
    HF_HOME=/opt/hf_cache

# Poppler (PDF → images / text) and Tesseract (OCR without an LLM key)
RUN apt-get update && apt-get install -y --no-install-recommends \
        poppler-utils \
        tesseract-ocr \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only PyTorch first (the default Linux wheels pull in GBs of CUDA libraries).
RUN pip install torch==2.2.2 torchvision==0.17.2 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt

# Bake NLTK data and the embedding model into the image so containers start offline.
RUN python -c "import nltk; [nltk.download(p, download_dir='/opt/nltk_data', quiet=True) for p in ('punkt', 'punkt_tab', 'stopwords', 'wordnet', 'averaged_perceptron_tagger')]" \
 && python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

COPY . .

# Run as an unprivileged user; /app/data holds the database (SQLite mode),
# uploads, the vector store and generated secrets.
RUN useradd --create-home --uid 10001 explaingrade \
 && mkdir -p /app/data \
 && chown -R explaingrade /app/data
USER explaingrade

EXPOSE 8000 8501

# One process per container. docker-compose.yml runs the API, a job worker
# (`python -m app.worker`) and the Streamlit UI from this same image.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
