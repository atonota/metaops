"""Devir testleri için küçük bir sahte Paperclip API'si.

Sunucu 127.0.0.1 üzerinde boş bir portta dinler ve her isteği kaydeder.
Testler PAPERCLIP_API_URL değişkenini bu adrese verir.
Böylece hiçbir test gerçek Paperclip sunucusuna ulaşmaz.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


class FakePaperclip:
    def __init__(self):
        self.requests = []
        self.get_responses = {}  # sorgusuz yol -> (durum, gövde)
        self.write_responses = {}  # sorgusuz yol -> (durum, gövde)
        self.lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 (http.server API)
                with fake.lock:
                    fake.requests.append({"method": "GET", "path": self.path, "body": None})
                path = urlsplit(self.path).path
                self.reply(*fake.get_responses.get(path, (404, {"error": "yok"})))

            def do_POST(self):  # noqa: N802
                self.write("POST")

            def do_PUT(self):  # noqa: N802
                self.write("PUT")

            def do_PATCH(self):  # noqa: N802
                self.write("PATCH")

            def do_DELETE(self):  # noqa: N802
                self.write("DELETE")

            def write(self, method):
                size = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(size) if size else b""
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    body = {"_raw": raw.decode(errors="replace")}
                with fake.lock:
                    fake.requests.append({"method": method, "path": self.path, "body": body})
                path = urlsplit(self.path).path
                self.reply(*fake.write_responses.get(path, (200, {"ok": True})))

            def reply(self, status, reply):
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )

    @property
    def url(self):
        return "http://127.0.0.1:%d" % self.server.server_address[1]

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def writes(self):
        """Okuma olmayan bütün istekler."""
        with self.lock:
            return [r for r in self.requests if r["method"] != "GET"]
