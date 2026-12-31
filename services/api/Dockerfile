FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/home/user \
    DATA_DIR=/home/user/data DEMO_PRELOAD=1 ANONYMIZED_TELEMETRY=False OMP_NUM_THREADS=2 \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True TOKENIZERS_PARALLELISM=false
RUN apt-get update && apt-get install --no-install-recommends -y libgl1 libglib2.0-0 libgomp1 libsm6 libxext6 antiword build-essential \
    && rm -rf /var/lib/apt/lists/* && useradd -m -u 1000 user
WORKDIR /home/user/app
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt
COPY --chown=user *.py ./
COPY --chown=user demo.zip ./
COPY --chown=user rag ./rag
USER user
EXPOSE 7860
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","7860","--workers","1"]
