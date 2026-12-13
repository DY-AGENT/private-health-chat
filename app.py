"""Desktop app: one window, no browser.

Starts llama-server (hidden, offline, no logs) and the local chat server on free ports,
shows the chat page in a native window (Edge WebView2 via pywebview, private mode:
no cookies or web storage are kept), and on close erases the model's memory and stops
everything.
"""
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import webview

import server

APP_TITLE = "Private Health Chat"
DATA = server.DATA


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_llama():
    for p in (os.environ.get("MEDCHAT_LLAMA_EXE"), DATA / "llama" / "llama-server.exe"):
        if p and Path(p).is_file():
            return Path(p)
    return None


def find_model():
    if os.environ.get("MEDCHAT_MODEL"):
        return Path(os.environ["MEDCHAT_MODEL"])
    for f in sorted((DATA / "model").glob("*.gguf")):
        if "mmproj" not in f.name.lower() and "mtp" not in f.name.lower():
            return f
    return None


def message_page(title, body):
    return f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><body style="margin:0;height:100vh;
display:flex;align-items:center;justify-content:center;background:#f6f5f1;color:#1f2328;
font:16px/1.6 system-ui,'Segoe UI',sans-serif"><div style="text-align:center;max-width:480px">
<h2>{title}</h2><p style="color:#6b6f76">{body}</p></div></body></html>"""


class App:
    def __init__(self):
        self.llama_proc = None
        self.window = None

    def start_llama(self):
        mock = os.environ.get("MEDCHAT_MOCK_LLAMA")  # for testing without a GPU
        if mock:
            server.LLAMA = mock
            return None
        exe, model = find_llama(), find_model()
        if not exe:
            return "llama-server.exe was not found. Put llama.cpp in the \"llama\" folder next to the app, or set MEDCHAT_LLAMA_EXE."
        if not model:
            return "No MedGemma 2 .gguf file in the \"model\" folder next to the app."
        port = free_port()
        server.LLAMA = f"http://127.0.0.1:{port}"
        slot_dir = DATA / "slot_dir_unused"  # required by llama-server for "erase"; never written
        slot_dir.mkdir(exist_ok=True)
        args = [str(exe), "-m", str(model), "--host", "127.0.0.1", "--port", str(port),
                "--offline", "--log-disable", "--no-webui", "--cache-ram", "0", "-np", "1",
                "-c", "8192", "-ngl", "99", "--slot-save-path", str(slot_dir)]
        self.llama_proc = subprocess.Popen(
            args, cwd=str(exe.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return None

    def wait_llama(self, timeout=180):
        end = time.time() + timeout
        while time.time() < end:
            if self.llama_proc and self.llama_proc.poll() is not None:
                return False
            try:
                with urllib.request.urlopen(server.LLAMA + "/health", timeout=2) as r:
                    if r.status == 200:
                        return True
            except Exception:
                pass
            time.sleep(0.5)
        return False

    def boot(self, window):
        err = self.start_llama()
        if err:
            window.load_html(message_page("Cannot start", err))
            return
        if not self.wait_llama():
            window.load_html(message_page("Could not start the model",
                             "There may not be enough graphics memory, or the model file may be damaged. Close other heavy programs and try again."))
            return
        server.PORT = free_port()
        httpd = server.QuietServer(("127.0.0.1", server.PORT), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        window.load_url(f"http://127.0.0.1:{server.PORT}/")

    def shutdown(self):
        server._erase_slots()
        if self.llama_proc and self.llama_proc.poll() is None:
            self.llama_proc.terminate()
            try:
                self.llama_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.llama_proc.kill()

    def run(self):
        self.window = webview.create_window(
            APP_TITLE, html=message_page("Loading the model", "The first start can take about 30 seconds. Your conversation never leaves this computer."),
            width=1100, height=780, min_size=(420, 520))
        self.window.events.closed += self.shutdown
        try:
            webview.start(self.boot, self.window, private_mode=True)
        finally:
            self.shutdown()
            remove_webview_temp()


def remove_webview_temp():
    """InPrivate WebView2 keeps page data in memory, but its empty profile folder in %TEMP%
    is sometimes still locked when pywebview tries to delete it. Retry for a few seconds."""
    try:
        from webview.platforms import winforms
        folder = winforms.cache_dir
    except Exception:
        return
    if not folder or not os.path.isdir(folder):
        return
    import shutil
    for _ in range(20):
        shutil.rmtree(folder, ignore_errors=True)
        if not os.path.exists(folder):
            return
        time.sleep(0.5)


if __name__ == "__main__":
    App().run()
