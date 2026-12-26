FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/data/models OUTPUT_DIR=/data/results
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home forge && mkdir -p uploads /data/private /data/models /data/results \
    && chown -R forge:forge uploads /data
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --upgrade pip setuptools \
    && python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY app ./app
USER forge
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s CMD python -c "import json,urllib.request,sys; sys.exit(not json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4))['ffmpeg'])"
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
