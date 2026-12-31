# MergeMeet 後端映像（體驗版／部署雛形）
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 先裝相依套件：程式碼變動時可沿用這一層快取
COPY requirements.txt .
RUN pip install -r requirements.txt

# 以非 root 身分執行；/data 放上傳檔與隔離區（uploads、uploads_quarantine），由 volume 保存
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /data/uploads /data/uploads_quarantine \
    && chown -R app:app /data

COPY --chown=app:app alembic.ini .
COPY --chown=app:app alembic ./alembic
COPY --chown=app:app scripts ./scripts
COPY --chown=app:app app ./app

USER app
ENV UPLOAD_DIR=/data/uploads
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=15s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

# 單一 worker：WebSocket 連線表存在行程記憶體內，多 worker 會讓訊息送不到另一個行程上的連線。
# --proxy-headers：讓速率限制看到 nginx 轉來的真實用戶 IP（後端不直接對外，只有同網路的 nginx 連得到）
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]
