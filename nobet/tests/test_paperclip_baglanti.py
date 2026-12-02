"""Tests for paperclip_baglanti.py, the shared connection code."""
import os
import re
import shutil
import tempfile
import unittest

from yardim import NOBET, DutyCase, load

FAKE_PG = r"""
const fs = require('fs');
class Client {
  constructor(config) { this.config = config; this.log = []; }
  async connect() {}
  async query(text, values) {
    this.log.push({ text, values: values || null });
    if (text.toLowerCase().startsWith('select')) return { rows: [{ ok: 1 }] };
    return { rows: [] };
  }
  async end() {
    fs.writeFileSync(process.env.FAKE_PG_RECORD, JSON.stringify({ config: this.config, log: this.log }));
  }
}
module.exports = { Client };
"""


class ReadOnlyTests(unittest.TestCase):
    def setUp(self):
        self.mod = load("paperclip_baglanti")

    def test_select_and_with_are_allowed(self):
        self.mod.check_read_only("select 1")
        self.mod.check_read_only("  WITH x as (select 1) select * from x")

    def test_write_queries_are_refused(self):
        for query in ("update agents set name='x'", "delete from issues", "insert into x values (1)",
                      "select 1; delete from issues", "with x as (delete from issues returning *) select 1",
                      "select pg_terminate_backend(1)"):
            with self.assertRaises(ValueError, msg=query):
                self.mod.check_read_only(query)


class SqlTests(DutyCase):
    def setUp(self):
        super().setUp()
        self.mod = load("paperclip_baglanti")
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        self.pg = os.path.join(self.root, "fake-pg")
        os.makedirs(self.pg)
        with open(os.path.join(self.pg, "index.js"), "w") as handle:
            handle.write(FAKE_PG)
        self.record = os.path.join(self.root, "pg-record.json")
        os.environ["PAPERCLIP_PG_MODULE"] = self.pg
        os.environ["FAKE_PG_RECORD"] = self.record
        os.environ["PAPERCLIP_DB_URL"] = "postgres://u:p@127.0.0.1:1/db"

    def tearDown(self):
        os.environ.pop("FAKE_PG_RECORD", None)
        super().tearDown()

    def test_query_runs_read_only_with_parameters(self):
        import json
        rows = self.mod.sql("select id from agents where id=$1", ["a-1"])
        self.assertEqual(rows, [{"ok": 1}])
        with open(self.record) as handle:
            record = json.load(handle)
        texts = [entry["text"].lower() for entry in record["log"]]
        self.assertEqual(texts[0], "begin read only")
        self.assertEqual(record["log"][1], {"text": "select id from agents where id=$1", "values": ["a-1"]})
        self.assertEqual(texts[-1], "rollback")
        self.assertEqual(record["config"]["connectionString"], "postgres://u:p@127.0.0.1:1/db")

    def test_database_url_is_required(self):
        os.environ.pop("PAPERCLIP_DB_URL")
        with self.assertRaises(RuntimeError) as ctx:
            self.mod.sql("select 1")
        self.assertIn("PAPERCLIP_DB_URL", str(ctx.exception))

    def test_write_query_never_reaches_the_database(self):
        with self.assertRaises(ValueError):
            self.mod.sql("delete from issues")
        self.assertFalse(os.path.exists(self.record))


class PgModuleTests(unittest.TestCase):
    def setUp(self):
        self.mod = load("paperclip_baglanti")
        self.home = tempfile.mkdtemp(prefix="nobet-home-")
        self.saved = os.environ.pop("PAPERCLIP_PG_MODULE", None)

    def tearDown(self):
        if self.saved is not None:
            os.environ["PAPERCLIP_PG_MODULE"] = self.saved
        shutil.rmtree(self.home, ignore_errors=True)

    def test_env_wins(self):
        os.environ["PAPERCLIP_PG_MODULE"] = "/x/pg"
        try:
            self.assertEqual(self.mod.find_pg_module(), "/x/pg")
        finally:
            os.environ.pop("PAPERCLIP_PG_MODULE")

    def test_npx_cache_is_not_searched(self):
        modules = os.path.join(self.home, ".npm", "_npx", "abc123", "node_modules")
        os.makedirs(os.path.join(modules, "@paperclipai"))
        os.makedirs(os.path.join(modules, "pg"))
        saved = os.environ.get("HOME")
        os.environ["HOME"] = self.home
        try:
            with self.assertRaises(RuntimeError):
                self.mod.find_pg_module()
        finally:
            os.environ["HOME"] = saved

    def test_missing_module_names_the_variable(self):
        with self.assertRaises(RuntimeError) as ctx:
            self.mod.find_pg_module()
        self.assertIn("PAPERCLIP_PG_MODULE", str(ctx.exception))


class SourceTests(unittest.TestCase):
    """The scripts keep no password, key or fixed npx path."""

    def sources(self):
        for name in sorted(os.listdir(NOBET)):
            if name.endswith(".py"):
                with open(os.path.join(NOBET, name), encoding="utf-8") as handle:
                    yield name, handle.read()

    def test_four_scripts_exist(self):
        names = {n for n, _ in self.sources()}
        self.assertTrue({"nobet.py", "baglanti_karti_reddet.py", "kota_beklemesi_ac.py",
                         "paperclip_baglanti.py"} <= names)
        self.assertNotIn("sinir01.py", names)

    def test_no_secret_and_no_fixed_npx_path(self):
        for name, text in self.sources():
            self.assertNotIn("_npx", text, name)
            self.assertNotRegex(text, r"password\s*[:=]\s*['\"]", name)
            self.assertNotRegex(text, r"postgres(ql)?://[^\s'\"]*:[^\s'\"]*@", name)
            self.assertNotIn("/Users/", text, name)
            self.assertIsNone(re.search(r"(sk-ant|ghp_|pcp_)[A-Za-z0-9]", text), name)


if __name__ == "__main__":
    unittest.main()
