# Build an updated clean image, never commit the running user's container.
FROM rk3588-meeting:1.0
COPY app/llm/server.py /app/llm/server.py
COPY app/meeting/server.py /app/meeting/server.py
COPY app/meeting/web /app/meeting/web
COPY app/mobile_gateway.py /app/mobile_gateway.py
COPY app/group_meetings.py /app/group_meetings.py
COPY app/group_audio.py /app/group_audio.py
COPY app/meeting_v2 /app/meeting_v2
COPY app/supervisor.py /app/supervisor.py
EXPOSE 8091
HEALTHCHECK --interval=30s --timeout=8s --start-period=180s --retries=3 CMD python -c "import json,urllib.request; assert json.load(urllib.request.urlopen('http://127.0.0.1:8091/health',timeout=3))['status']=='ready'; assert json.load(urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3))['status']=='ready'"
