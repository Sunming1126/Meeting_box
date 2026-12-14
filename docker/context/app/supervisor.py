import subprocess,signal,time,sys
children=[subprocess.Popen([sys.executable,p]) for p in ['/app/llm/server.py','/app/meeting/server.py','/app/gateway.py','/app/mobile_gateway.py']]
def stop(*args):
 for p in children:p.terminate()
 for p in children:
  try:p.wait(timeout=15)
  except subprocess.TimeoutExpired:p.kill()
 sys.exit(0 if args else 1)
signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
while all(p.poll() is None for p in children):time.sleep(1)
stop()
