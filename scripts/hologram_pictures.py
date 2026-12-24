"""Make the still picture of each hologram, by night and by day:  python scripts/hologram_pictures.py [id ...]

They are shown while a hologram gets ready, on a computer that cannot draw it, in small places and in Settings
(jcc/static/holo/<id>.webp and <id>-day.webp). Each is drawn by the app's own engine, then photographed twice, on black and
on white: the difference between the two is how see-through it is. Needs Pillow and numpy; run it after changing a drawing.
"""
from __future__ import annotations

import base64
import http.server
import io
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
STATIC, SIZE = ROOT / "jcc" / "static", 520
PAGE = b"""<!doctype html><style>html,body{margin:0;height:100%;background:#000}canvas{display:block;width:100vw;height:100vh}</style>
<canvas></canvas><script src="/nova-core.js"></script><script>NovaCore.mount(document.querySelector('canvas'))</script>"""


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        name = self.path.split("?")[0]
        file = STATIC / name.lstrip("/")
        data = PAGE if name == "/" else file.read_bytes() if file.is_file() else b""
        self.send_response(200 if data else 404)
        self.send_header("Content-Type", "text/html" if name == "/" else "text/javascript")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def main() -> int:
    import numpy as np
    from PIL import Image
    from jcc import webview
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    view = webview.WebView(types.SimpleNamespace(state_dir=Path(tempfile.mkdtemp(prefix="jcc-holo-"))),
                           types.SimpleNamespace(load=lambda: {}, save=lambda _: None))

    def run(code: str):
        return view.call("Runtime.evaluate", {"expression": code, "returnByValue": True, "awaitPromise": True})["result"].get("value")

    def photo(ground: str):
        run(f"document.body.style.background='{ground}';new Promise(d=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(d))))")
        data = view.call("Page.captureScreenshot", {"format": "png"})["data"]
        return np.asarray(Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")).astype(float) / 255
    try:
        view.start()
        view.call("Emulation.setDeviceMetricsOverride", {"width": SIZE, "height": SIZE, "deviceScaleFactor": 1, "mobile": False})
        view.call("Page.navigate", {"url": f"http://127.0.0.1:{server.server_port}/"})
        time.sleep(1)
        for ident in sys.argv[1:] or run("NovaCore.LIST.map(one=>one.id)"):
            run(f"NovaCore.freeze(null);NovaCore.choose('{ident}')")
            for _ in range(300):
                if run("NovaCore.shown") == ident:
                    break
                time.sleep(0.1)
            else:
                print(ident, "never got ready")
                return 1
            time.sleep(1.8)
            for day in (False, True):
                run(f"NovaCore.set({{state:'idle',light:{str(day).lower()}}});NovaCore.freeze(7)")
                time.sleep(0.4)
                black, white = photo("#000"), photo("#fff")
                alpha = np.clip(1 - (white - black), 0, 1).max(axis=2, keepdims=True)
                colour = np.where(alpha > 0.004, black / np.maximum(alpha, 0.004), 0)
                picture = Image.fromarray((np.concatenate([np.clip(colour, 0, 1), alpha], axis=2) * 255).round().astype("uint8"), "RGBA")
                out = STATIC / "holo" / f"{ident}{'-day' if day else ''}.webp"
                picture.save(out, quality=82, method=6)
                print(out.name, out.stat().st_size // 1024, "KB")
    finally:
        for name in ("close", "stop", "shutdown"):
            if hasattr(view, name):
                getattr(view, name)()
                break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
