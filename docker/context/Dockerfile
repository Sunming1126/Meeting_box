FROM scratch
ADD ubuntu-base-24.04.5-base-arm64.tar.gz /
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv python3-pip ffmpeg libgomp1 ca-certificates curl && rm -rf /var/lib/apt/lists/*
COPY wheels /tmp/wheels
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-index --find-links=/tmp/wheels sherpa-onnx==2.0.1 numpy==2.2.6 && rm -rf /tmp/wheels
ENV PATH=/opt/venv/bin:$PATH LD_LIBRARY_PATH=/app/llm/lib
WORKDIR /app
COPY app /app
EXPOSE 8100 8091 8090
HEALTHCHECK --interval=30s --timeout=8s --start-period=180s --retries=3 CMD python -c "import json,urllib.request; assert json.load(urllib.request.urlopen('http://127.0.0.1:8091/health',timeout=3))['status']=='ready'; assert json.load(urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3))['status']=='ready'"
ENTRYPOINT ["python", "/app/supervisor.py"]
