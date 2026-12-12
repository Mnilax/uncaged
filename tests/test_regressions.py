"""Offline regression tests for the installer, browser bridge and catalog."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tests')]
import fake_ollama as fake
from uncaged import catalog, cli, hw, managed, net, ollama, paths, phone, ui, web


class DirectImport(unittest.TestCase):
    def test_pinned_vision_files(self):
        model = {"gguf_repo": "example/demo", "quants": {"Q4_K_M": 19_990_000_000}, "vision": True}
        data = {"sha": "a" * 40, "siblings": [
            {"rfilename": "folder/model-Q4_K_M.gguf", "size": 19_990_000_000, "lfs": {"sha256": "b" * 64}},
            {"rfilename": "mmproj-Q8_0.gguf", "size": 10_000_001, "lfs": {"sha256": "c" * 64}}]}
        with patch.object(net, "get_json", return_value=data):
            files = managed.direct_files(model, "Q4_K_M")
            self.assertEqual(sum(f["size"] for f in files), 20_000_000_001)
            for f in files:
                self.assertIn("/resolve/" + data["sha"] + "/", f["url"])
            data["siblings"][1]["lfs"].clear()
            with self.assertRaisesRegex(ValueError, "checksum"):
                managed.direct_files(model, "Q4_K_M")
            data["siblings"][0]["size"] += 1
            with self.assertRaisesRegex(ValueError, "changed"):
                managed.direct_files(model, "Q4_K_M")

    def test_two_copies_plus_working_space(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, UNCAGED_HOME=home, OLLAMA_MODELS=""):
            with patch("shutil.disk_usage") as disk:
                disk.return_value.free = 45_000_000_000
                with self.assertRaisesRegex(ValueError, "space"):
                    managed.check_space([{"size": 20_000_000_001}], {"free_disk_gb": 99})
                managed.check_space([{"size": 20_000_000_000}], {"free_disk_gb": 99})


class Installer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = catalog.load(paths.bundled_catalog())
        cls.mod = next(m for m in cls.cat["models"] if not m.get("vision") and not m.get("files")
                       and {"Q5_K_M", "Q2_K"} <= m["quants"].keys()
                       and 12e9 < m["quants"]["Q5_K_M"] < 19.5e9 and m["arch"]["context_length"] >= 8192)
        cls.ref = catalog.ref(cls.mod, "Q5_K_M")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), fake.H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, UNCAGED_HOME=self.home.name, UNCAGED_ALLOW_LARGE=""))
        stack.enter_context(patch.object(ollama, "HOST", "http://127.0.0.1:%d" % self.srv.server_port))
        stack.enter_context(patch.object(fake, "MODELS", {"existing:latest"}))
        stack.enter_context(patch.object(fake, "DIGESTS", {}))
        stack.enter_context(patch.object(ui, "JSON", False))
        stack.enter_context(patch.object(ui, "YES", False))
        stack.enter_context(patch.object(ollama, "install", side_effect=AssertionError("real installation")))
        stack.enter_context(patch.object(ollama, "start", return_value=False))
        stack.enter_context(patch.object(managed, "direct_files", side_effect=AssertionError("live network")))
        stack.enter_context(patch.object(cli, "speed_check", return_value={
            "tokens_per_s": 5, "gpu_percent": None, "loaded_ctx": 131072}))

    def cli(self, *args, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            result = cli.main([*args, "--json"])
        self.assertEqual(result, code, out.getvalue()[:500])
        return json.loads(out.getvalue())

    def install(self, *args, code=0):
        return self.cli("install", self.mod["id"], "--profile", "rtx4090", "--quant", "Q5_K_M",
                        "--yes", *args, code=code)

    def test_owned_and_reused(self):
        fake.MODELS.add(self.ref)
        self.assertEqual(self.install()["download_bytes"], 0)
        self.assertFalse(paths.load_state().get("pulled"))
        self.assertEqual(self.cli("remove", "--yes")["removed"], ["uncaged"])
        self.assertIn(self.ref, fake.MODELS)

    def test_alias_and_changed_model(self):
        fake.MODELS.add("Uncaged:latest")
        self.assertIn("already exists", self.install(code=1)["error"])
        self.assertEqual(paths.load_state(), {})
        fake.MODELS.remove("Uncaged:latest")
        fake.MODELS.add(self.ref)
        self.install()
        fake.DIGESTS["uncaged:latest"] = "manually replaced"
        self.assertIn("uncaged", self.cli("remove", "--yes", code=3)["kept"])
        self.assertTrue(ollama.has("uncaged"))
        with patch.object(ollama, "create") as create:
            cli.rebuild()
            create.assert_not_called()

    def test_old_installation(self):
        paths.save_state({"created": ["existing"]})
        self.assertIn("existing", self.cli("remove", "--yes", code=3)["kept"])
        self.assertTrue(ollama.has("existing"))

    def test_offline_and_refusal_do_not_forget(self):
        self.install()
        st = paths.load_state()
        self.cli("remove", code=3)
        self.assertEqual(st, paths.load_state())
        with patch.object(ollama, "running", return_value=False):
            self.cli("remove", "--yes", code=1)
        self.assertEqual(st, paths.load_state())
        self.assertEqual(len(self.cli("remove", "--yes")["removed"]), 2)
        self.assertEqual(fake.MODELS, {"existing:latest"})

    def test_partial_delete_retry(self):
        self.install()
        delete = ollama.delete

        def fail_base(name):
            if name == self.ref:
                raise OSError("temporary failure")
            return delete(name)

        with patch.object(ollama, "delete", fail_base):
            result = self.cli("remove", "--yes", code=1)
        self.assertEqual(result["removed"], ["uncaged"])
        self.assertEqual(paths.load_state()["pulled"], [self.ref])
        self.assertEqual(self.cli("remove", "--yes")["removed"], [self.ref])

    def test_recheck_after_prompt(self):
        fake.MODELS.add(self.ref)
        self.install()

        def replace(*args, **kwargs):
            fake.DIGESTS["uncaged:latest"] = "changed"
            return True

        with patch.object(ui, "ask_yes_no", replace):
            self.cli("remove", "--yes", code=3)
        self.assertTrue(ollama.has("uncaged"))

    def test_empty_and_invalid_json_commands(self):
        self.assertEqual(self.cli("phone", "unknown demo device", code=1)["status"], "error")
        self.assertEqual(self.cli("install", self.mod["id"], "--quant", "Q5_K_M", "--profile", "rtx4090", code=3)["status"], "cancelled")
        self.cli("fit", "--bad", code=2)

    def test_native_limits_and_manual_context(self):
        machine = hw.detect("rtx4090")
        for row in self.cat["models"]:
            plan = catalog.plan(row, machine)
            if plan and row["arch"].get("context_length"):
                self.assertLessEqual(plan["ctx"], row["arch"]["context_length"])
        self.assertIsNone(catalog.plan(self.mod, machine, "Q5_K_M", 999999))
        self.assertIsNone(catalog.plan(self.mod, hw.detect("laptop-8gb"), "Q5_K_M", 2048))
        ref = catalog.ref(self.mod, "Q2_K")
        fit = self.cli("fit", "ollama run " + ref, "--profile", "rtx4090", "--ctx", "4096")
        self.assertEqual((fit["plan"]["quant"], fit["plan"]["ctx"]), ("Q2_K", 4096))
        self.cli("fit", ref, "--profile", "rtx4090", "--quant", "Q4_K_M", code=1)
        self.cli("fit", ref, "--profile", "rtx4090", "--ctx", "0", code=1)

    def test_byte_threshold(self):
        with patch.object(ui, "YES", True), patch.object(ui, "JSON", True):
            cli.approve_download(self.mod, 20_000_000_000, "test", False)
            with self.assertRaises(cli.Cancelled):
                cli.approve_download(self.mod, 20_000_000_001, "test", False)

    def test_phone_formats(self):
        for x in ("iPhone 11", "iPhone 18", "Android 13"):
            self.assertIsNone(phone.lookup(x))
        self.assertEqual(phone.lookup("iPhone 12 GB"), ("iPhone", 12))
        self.assertEqual(phone.lookup("iPhone 16 8GB RAM"), ("iPhone", 8))

    def test_repair_catalog(self):
        file = Path(paths.user_catalog())
        file.write_text('{"models":[', encoding="utf8")
        self.assertEqual(catalog.load()["updated"], self.cat["updated"])
        with patch.object(net, "get_json", return_value=self.cat):
            self.cli("update", "--profile", "rtx3060")
        old = file.read_bytes()
        with patch.object(net, "get_json", return_value=dict(self.cat, models=[{"id": "bad"}])):
            self.cli("update", "--profile", "rtx3060", code=1)
        self.assertEqual(file.read_bytes(), old)

    def test_corrupt_resume_file(self):
        p = Path(self.home.name) / "incomplete"
        p.write_bytes(b"BAD")
        with self.assertRaisesRegex(RuntimeError, "checksum"):
            ollama.download("unused", str(p), 3, hashlib.sha256(b"GGU").hexdigest())
        self.assertFalse(p.exists())

    def test_unverified_chat(self):
        fake.MODELS.update({"bad:cloud", "unknown:latest", "remote-alias:latest"})
        with patch.object(net, "post_stream") as post:
            for model in ("bad:cloud", "unknown", "remote-alias"):
                with self.assertRaises(ValueError):
                    ollama.chat_once(model, [])
            post.assert_not_called()
        with patch.object(ollama, "HOST", "https://example.org"), patch.object(net, "get_json") as get:
            with self.assertRaises(ValueError):
                ollama.inventory()
            get.assert_not_called()

    def test_server_rechecks_alias(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        model = ollama.inspect_model("existing")
        fake.DIGESTS["existing:latest"] = "changed"
        payload = {"model": "existing", "digest": model["digest"],
                   "messages": [{"role": "user", "content": "hello"}]}
        request = urllib.request.Request("http://127.0.0.1:%d/api/chat" % server.server_port,
                                         data=json.dumps(payload).encode())
        before = len(fake.REQUESTS)
        with self.assertRaises(urllib.error.HTTPError) as error:
            net.open_request(request, timeout=5)
        self.assertEqual(error.exception.code, 409)
        self.assertEqual(len(fake.REQUESTS), before)


if __name__ == "__main__":
    unittest.main()
