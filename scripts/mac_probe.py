"""How long asking for a program takes on a port nobody holds, one held without listening, and JARVIS's own start check."""
import os, socket, sys, time
sys.path.insert(0, os.getcwd())
from jcc import desktop, peer

def timed(name, ask):
    for _ in range(3):
        began = time.monotonic()
        try: said = repr(ask())
        except OSError as error: said = type(error).__name__
        print(f"{name}: {time.monotonic() - began:.4f} s, {said}", flush=True)

held = socket.socket(); held.bind(("127.0.0.1", 0)); port = held.getsockname()[1]
timed("held, not listening", lambda: peer.connect(port, 5))
held.close()
timed("nobody there", lambda: peer.connect(port, 5))
print("JARVIS's own address:", desktop.URL)
timed("JARVIS's start check, JARVIS not running", desktop.ready)
