"""A small fake Paperclip API for the duty tests.

The server listens on 127.0.0.1 on a free port and records every request.
Tests set PAPERCLIP_API to its address, so no test reaches the real Paperclip.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakePaperclip:
    def __init__(self):
        self.requests = []
        self.responses = {}  # path -> (status, body)
        self.get_responses = {}
        self.lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                with fake.lock:
                    fake.requests.append({"method": "GET", "path": self.path})
                self.reply(*fake.get_responses.get(self.path, (404, {})))

            def do_POST(self):  # noqa: N802 (http.server API)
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
                    fake.requests.append({
                        "method": method,
                        "path": self.path,
                        "body": body,
                        "auth": self.headers.get("Authorization"),
                    })
                status, reply = fake.responses.get(self.path, (200, {}))
                self.reply(status, reply)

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
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)

    @property
    def url(self):
        return "http://127.0.0.1:%d/api" % self.server.server_address[1]

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def writes(self):
        """Every recorded request that is not a plain read."""
        with self.lock:
            return [r for r in self.requests if r["method"] != "GET"]

    def paths(self):
        with self.lock:
            return [r["path"] for r in self.requests]
