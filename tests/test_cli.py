"""End-to-end CLI runs against the fake Ollama server and the real catalog."""
import contextlib
import io
import json
import os
import shutil
from unittest.mock import patch
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from http.server import ThreadingHTTPServer  # noqa: E402

import fake_ollama  # noqa: E402
from uncaged import catalog, cli, ollama, paths  # noqa: E402

HAS_CATALOG = os.path.exists(paths.bundled_catalog())


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


@unittest.skipUnless(HAS_CATALOG, "data/catalog.json not built yet")
class CLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.mkdtemp()
        stack = contextlib.ExitStack()
        cls.addClassCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, UNCAGED_HOME=cls.home, UNCAGED_ALLOW_LARGE=""))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), fake_ollama.H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        stack.enter_context(patch.object(ollama, "HOST", "http://127.0.0.1:%d" % cls.srv.server_port))

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.home, ignore_errors=True)

    def test_catalog_is_sane(self):
        cat = catalog.load()
        self.assertGreater(len(cat["models"]), 30)
        for m in cat["models"]:
            self.assertIn(m["kind"], ("uncensored", "original"))
            self.assertTrue(m["quants"], m["id"])
            # Some authors keep GGUF files in a repo without a -GGUF suffix; Ollama pulls those too.
            self.assertRegex(m["gguf_repo"], r"^[\w.-]+/[\w.-]+$")
            self.assertTrue(m.get("arch"), m["id"])

    def test_every_profile_gets_a_best_pick(self):
        from uncaged import hw
        cat = catalog.load()
        for prof in hw.PROFILES:
            p = catalog.picks(cat, hw.detect(prof))
            self.assertIn("best", p, prof)
            plan = p["best"]["model"]["plan"]
            self.assertLessEqual(plan["need_gb"], hw.detect(prof)["budget_gb"], prof)

    def test_bigger_machine_never_gets_a_weaker_best(self):
        from uncaged import hw
        cat = catalog.load()
        order = ["laptop-8gb", "laptop-16gb", "rtx3060", "rtx5070ti", "rtx4090", "rtx5090"]
        ranks = [catalog.picks(cat, hw.detect(p))["best"]["model"]["rank"] for p in order]
        self.assertEqual(ranks, sorted(ranks), ranks)

    def test_pick_text(self):
        code, out = run("pick", "--profile", "rtx3060")
        self.assertEqual(code, 0)
        self.assertIn("Best overall", out)
        self.assertIn("context", out)

    def test_pick_json(self):
        code, out = run("pick", "--profile", "rtx3060", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn("best", data["lanes"])

    def test_top_json(self):
        code, out = run("top", "--profile", "rtx3060", "--json", "--top", "10")
        self.assertEqual(code, 0)
        rows = json.loads(out)["models"]
        self.assertEqual(len(rows), 10)
        self.assertEqual([r["hf_rank"] for r in rows], list(range(1, 11)))
        self.assertTrue(all(r["kind"] == "uncensored" and r["downloads"] for r in rows))
        code, out = run("top", "--profile", "rtx3060", "--json", "--fits")
        self.assertTrue(all(r["plan"]["verdict"] == "fits" for r in json.loads(out)["models"]))

    def test_install_test_remove(self):
        # A weekly refresh may put a direct download or a vision model in the fast lane.
        row = next(m for m in catalog.load()["models"] if not m.get("vision") and not m.get("files")
                   and 1e9 < m["quants"].get("Q4_K_M", 0) < 6e9)
        code, out = run("install", row["id"], "--quant", "Q4_K_M", "--profile", "rtx4090", "--yes", "--json")
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual(res["name"], "uncaged")
        self.assertGreater(res["tokens_per_s"], 0)
        self.assertTrue(ollama.has("uncaged"))
        code, out = run("test", "--limit", "3", "--json")
        self.assertEqual(json.loads(out)["asked"], 3)
        run("remove", "--yes")
        self.assertFalse(ollama.has("uncaged"))


if __name__ == "__main__":
    unittest.main()
