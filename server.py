"""Local 1:1 health-information chat server.

- Binds to 127.0.0.1 only; nothing leaves this PC.
- Never logs request bodies (log_message is silenced).
- "Private" chats exist only in the browser tab's memory; this server keeps no copy.
  When a private chat ends, the page calls /api/forget, which erases the model's
  KV-cache slot so the text does not linger in llama-server's memory either.
- "Saved" chats are written after every answer, only in saved mode, to saved/chats.json.
"""
import json
import os
import sys
import threading
import urllib.request
import urllib.error
import webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
# RES: files shipped with the app (page, prompt). DATA: user files next to the app (model, saved chats).
RES = Path(getattr(sys, "_MEIPASS", HERE))
DATA = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else HERE
LLAMA = os.environ.get("MEDCHAT_LLAMA", "http://127.0.0.1:8099")
PORT = int(os.environ.get("MEDCHAT_PORT", "8098"))
SAVE_FILE = DATA / "saved" / "chats.json"
SYSTEM_PROMPT = (RES / "system_prompt.txt").read_text(encoding="utf-8")
_save_lock = threading.Lock()
# Only these script files are served (fixed list, no path lookups from the URL).
STATIC_JS = {
    "/body3d.js": "body3d.js",
    "/vendor/three/three.module.js": "vendor/three/three.module.js",
    "/vendor/three/three.core.js": "vendor/three/three.core.js",
    "/vendor/three/addons/loaders/GLTFLoader.js": "vendor/three/addons/loaders/GLTFLoader.js",
    "/vendor/three/addons/utils/BufferGeometryUtils.js": "vendor/three/addons/utils/BufferGeometryUtils.js",
    "/vendor/three/addons/utils/SkeletonUtils.js": "vendor/three/addons/utils/SkeletonUtils.js",
}
STATIC_BIN = {"/models/mannequin.glb": ("models/mannequin.glb", "model/gltf-binary")}


def _load_saved():
    if not SAVE_FILE.exists():
        return []
    try:
        return json.loads(SAVE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _write_saved(chats):
    SAVE_FILE.parent.mkdir(exist_ok=True)
    tmp = SAVE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(chats, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, SAVE_FILE)


def _erase_slots():
    """Erase every llama-server slot's KV cache (best effort)."""
    try:
        with urllib.request.urlopen(LLAMA + "/slots", timeout=5) as r:
            slots = json.loads(r.read())
        for s in slots:
            req = urllib.request.Request(
                f"{LLAMA}/slots/{s['id']}?action=erase", data=b"{}",
                headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=5).read()
        return True
    except Exception:
        return False


class QuietServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):  # closed window / aborted fetch: nothing to report
        pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # never write requests to the console
        pass

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def _same_origin(self):
        # Refuse cross-site requests so other web pages cannot read or drive this server.
        origin = self.headers.get("Origin")
        return origin in (None, f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            data = (RES / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; connect-src 'self' blob: data:; "
                             "img-src 'self' blob: data:")
            self.end_headers()
            self.wfile.write(data)
        elif self.path in STATIC_JS:
            data = (RES / STATIC_JS[self.path]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif self.path in STATIC_BIN:
            rel, ctype = STATIC_BIN[self.path]
            data = (RES / rel).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif self.path == "/api/health":
            try:
                with urllib.request.urlopen(LLAMA + "/health", timeout=3) as r:
                    ok = r.status == 200
            except Exception:
                ok = False
            self._json(200, {"model_ready": ok})
        elif self.path == "/api/saved":
            if not self._same_origin():
                return self._json(403, {"error": "forbidden"})
            with _save_lock:
                self._json(200, _load_saved())
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._same_origin():
            return self._json(403, {"error": "forbidden"})
        if self.path == "/api/chat":
            return self._chat()
        if self.path == "/api/forget":
            return self._json(200, {"erased": _erase_slots()})
        if self.path == "/api/saved":
            chat = self._body()
            with _save_lock:
                chats = [c for c in _load_saved() if c.get("id") != chat.get("id")]
                chats.insert(0, chat)
                _write_saved(chats)
            return self._json(200, {"ok": True})
        if self.path == "/api/saved/delete":
            cid = self._body().get("id")
            with _save_lock:
                chats = _load_saved()
                kept = [c for c in chats if c.get("id") != cid]
                _write_saved(kept)
            return self._json(200, {"deleted": len(chats) - len(kept)})
        self._json(404, {"error": "not found"})

    def _chat(self):
        req = self._body()
        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + [
            {"role": m["role"], "content": m["content"]}
            for m in req.get("messages", []) if m.get("role") in ("user", "assistant")
        ]
        payload = json.dumps({
            "messages": messages, "stream": True, "temperature": 0.4,
            "max_tokens": 4096, "cache_prompt": True,
        }).encode("utf-8")
        up = urllib.request.Request(LLAMA + "/v1/chat/completions", data=payload,
                                    headers={"Content-Type": "application/json"})
        try:
            resp = urllib.request.urlopen(up, timeout=600)
        except Exception as e:
            return self._json(502, {"error": f"Could not reach the model server: {e}"})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            for line in resp:
                self.wfile.write(line)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            resp.close()


def main():
    srv = QuietServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"Chat page: {url}  (close this window to stop)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _erase_slots()


if __name__ == "__main__":
    main()
