"""Run the newly built image's real gateway against isolated data and existing QA NPU."""
from http.server import ThreadingHTTPServer
import mobile_gateway as gateway
from meeting_v2.summaries.llm_adapter import LocalModelAdapter
gateway.initialize()
gateway.meeting_v2.worker.llm=LocalModelAdapter('http://127.0.0.1:8180')
with ThreadingHTTPServer(('127.0.0.1',8197),gateway.Handler) as server:server.serve_forever()
