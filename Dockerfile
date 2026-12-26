FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    SOURCELOCK_PUBLIC=1 SOURCELOCK_DB=/data/dashboard.sqlite3 PORT=7860
WORKDIR /app
COPY pyproject.toml ./
COPY sourcelock/ sourcelock/
RUN pip install --no-cache-dir . && mkdir /data && chown 10001:10001 /data
COPY api/ api/
COPY web/ web/
COPY eval/results/summary.json eval/results/
USER 10001:10001
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ['PORT'] + '/healthz', timeout=3)"
CMD ["sh", "-c", "exec python -m uvicorn api.main:app --host 0.0.0.0 --port \"$PORT\" --workers 1 --no-proxy-headers --no-access-log"]
