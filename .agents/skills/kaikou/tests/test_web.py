"""网页按钮后端的输入、匿名状态和访问边界。"""
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location("kaikou_web_server", TOOLS / "web/server.py")
web = importlib.util.module_from_spec(spec); spec.loader.exec_module(web)


class WebTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.w = web.Workspace(self.root / "work", self.root / "voices")

    def tearDown(self):
        self.tmp.cleanup()

    def session(self):
        d = self.w.root / "sessions/abc012abc012"; d.mkdir(parents=True)
        web.write(self.w.root / "current.json", {"session": d.name})
        s = {"dir": str(d), "step": "blind_listening", "candidates": {"S2__qwen__base": {"secret": "hidden_source"}}}
        web.write(d / "session.json", s)
        web.write(d / "recording_list.json", {"items": []})
        return d

    def test_model_choice_required_before_side_effect(self):
        with self.assertRaisesRegex(ValueError, "先选择模型"):
            self.w.begin("init", {})
        self.assertIsNone(self.w.job)
        self.assertFalse((self.w.root / "sessions").exists())

    def test_unready_model_needs_explicit_download(self):
        with patch.object(self.w, "model_rows", return_value=[{"id": "partial", "supported": True, "ready": False}]):
            with self.assertRaisesRegex(ValueError, "明确勾选"):
                self.w.begin("init", {"model": "partial"})

    def test_no_fake_voices_and_no_candidate_map_before_choice(self):
        self.session()
        s = self.w.state()
        self.assertEqual(s["voices"], [])
        self.assertIsNone(s["session"]["chosen"])
        self.assertNotIn("hidden_source", json.dumps(s))
        self.assertNotIn("S2__qwen", json.dumps(s))

    def test_save_requires_active_human_confirmation(self):
        d = self.session()
        web.write(d / "round/picks.json", {"chosen": "S2__qwen__base"})
        with self.assertRaisesRegex(ValueError, "勾选确认"):
            self.w.begin("save", {"name": "我的声音", "accepted": False})

    def test_reshuffled_round_cannot_reuse_previous_choice(self):
        d = self.session()
        web.write(d / "round/picks.json", {"chosen": "S2__qwen__base", "seed": 1})
        web.write(d / "round/seed.json", {"seed": 2})
        self.assertIsNone(self.w.state()["session"]["chosen"])
        from workflow import chosen
        with self.assertRaisesRegex(ValueError, "重新选定"):
            chosen(web.read(d / "session.json"))

    def test_no_parallel_generation_from_double_click(self):
        entered, finish = threading.Event(), threading.Event()
        def wait(*args):
            entered.set(); finish.wait(2)
        with patch.object(self.w, "execute", side_effect=wait):
            self.w.begin("doctor", {})
            self.assertTrue(entered.wait(1))
            with self.assertRaisesRegex(ValueError, "尚未完成"):
                self.w.begin("demos", {})
            finish.set()
            for t in threading.enumerate():
                if t.name.endswith("(_worker)"): t.join(2)

    def test_http_rejects_cross_site_mutation_and_raw_candidate_download(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler); server.workspace = self.w
        t = threading.Thread(target=server.serve_forever, daemon=True); t.start()
        url = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with self.assertRaises(HTTPError) as e:
                urlopen(Request(url + "/api/action/init", data=b"{}"))
            self.assertEqual(e.exception.code, 403)
            secret = self.w.root / "sessions/abc/candidates/S2.wav"; secret.parent.mkdir(parents=True); secret.write_bytes(b"secret")
            with self.assertRaises(HTTPError) as e:
                urlopen(url + "/files/sessions/abc/candidates/S2.wav")
            self.assertEqual(e.exception.code, 403)
            demo = self.w.root / "demos/chat.wav"; demo.parent.mkdir(); demo.write_bytes(b"RIFFtest")
            self.assertEqual(urlopen(url + "/files/demos/chat.wav").read(), b"RIFFtest")
        finally:
            server.shutdown(); server.server_close(); t.join(2)


if __name__ == "__main__":
    unittest.main()
