"""Skeleton of the control service: one durable workflow and a health address.

The service proves two things on every install. The durable engine works on
this PostgreSQL. The running container is the commit that was installed.
Admission rules, queues and task flows arrive in later pull requests.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

from dbos import DBOS, SetWorkflowID

VERSION = os.environ.get("SURUM", "bilinmiyor")
PORT = 8790
SELF_TEST_ID = "self-test-%s" % VERSION


def database_url(env):
    return "postgresql://%s:%s@%s:%s/%s" % (
        quote(env["PGUSER"], safe=""), quote(env["PGPASSWORD"], safe=""),
        env["PGHOST"], env.get("PGPORT", "5432"), quote(env["PGDATABASE"], safe=""))


@DBOS.step()
def echo(value):
    return value


@DBOS.workflow()
def self_test(value):
    return echo(value)


def engine_state():
    """Read the recorded self test back from the database. Writes nothing."""
    status = DBOS.get_workflow_status(SELF_TEST_ID)
    return status.status if status else "YOK"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 (name fixed by the standard library)
        if self.path != "/health":
            self.send_error(404)
            return
        try:
            state = engine_state()
        except Exception as error:  # the health answer must never crash the server
            state = "HATA: %s" % type(error).__name__
        good = state == "SUCCESS"
        body = json.dumps({"durum": "ok" if good else "bozuk", "surum": VERSION, "motor": state}).encode()
        self.send_response(200 if good else 503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    DBOS(config={"name": "kontrol", "system_database_url": database_url(os.environ)})
    DBOS.launch()
    with SetWorkflowID(SELF_TEST_ID):
        self_test("ok")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

