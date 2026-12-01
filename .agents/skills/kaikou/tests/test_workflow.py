"""运行：python -m unittest discover -s tests -v（从 Skill 目录）。无需下载或真实麦克风。"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import soundfile as sf

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import model_config as mc
import workflow
from export_audio import export_audio
from voice_store import valid_name, resolve_voice

spec = importlib.util.spec_from_file_location("audition_server", TOOLS / "audition/server.py")
audition = importlib.util.module_from_spec(spec); spec.loader.exec_module(audition)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def audio(self, p):
        p.parent.mkdir(parents=True, exist_ok=True)
        sr = 24000; t = np.arange(sr) / sr
        sf.write(p, (.1 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), sr)
        return p

    def test_no_implicit_model(self):
        with self.assertRaisesRegex(ValueError, "尚未选择"):
            mc.resolve_model(None)

    def test_partial_shards_are_not_ready(self):
        (self.d / "config.json").write_text("{}")
        (self.d / "one.safetensors").touch()
        index = self.d / "model.safetensors.index.json"
        index.write_text(json.dumps({"weight_map": {"a": "one.safetensors", "b": "two.safetensors"}}))
        self.assertFalse(mc.complete_model(self.d))
        (self.d / "two.safetensors").touch()
        self.assertTrue(mc.complete_model(self.d))

    def test_whisper_npz_supported(self):
        (self.d / "config.json").write_text("{}")
        (self.d / "weights.npz").touch()
        self.assertTrue(mc.complete_model(self.d))

    def test_missing_local_model_never_falls_back(self):
        with patch.object(mc, "cached_repo") as cache:
            with self.assertRaisesRegex(ValueError, "完整权重"):
                mc.resolve_model(str(self.d / "missing"))
            cache.assert_not_called()

    def test_uncached_repo_requires_explicit_download(self):
        with patch.object(mc, "cached_repo", return_value=None):
            with self.assertRaisesRegex(ValueError, "allow-download"):
                mc.resolve_model("test-owner/test-model")

    def test_unknown_backend_and_parameters_rejected(self):
        cfg = {"models": {"other": {"backend": "not_implemented"}}}
        with patch.object(mc, "load_config", return_value=(cfg, self.d)):
            with self.assertRaisesRegex(ValueError, "尚未实现"):
                mc.resolve_model("other")
        with self.assertRaises(ValueError):
            mc.validate_generation({"unsupported_emotion": True})

    def test_content_change_invalidates_model_identity(self):
        p = self.d / "config.json"; p.write_text('{"bits":8}')
        before = mc.model_identity(self.d)
        p.write_text('{"bits":16}')
        self.assertNotEqual(before, mc.model_identity(self.d))

    def make_round(self):
        self.audio(self.d / "chat__qwen__base.wav")
        self.audio(self.d / "story__qwen__base.wav")
        self.audio(self.d / "_real.wav")
        return audition.Round(self.d, -23, True, True, "")

    def test_anonymous_state_and_original_comparison(self):
        r = self.make_round(); s = r.state()
        self.assertFalse(s["revealed"])
        self.assertNotIn("picks", s)
        self.assertNotIn("chat__qwen", json.dumps(s))
        self.assertNotIn("story__qwen", json.dumps(s))
        self.assertIsNotNone(s["real"])
        self.assertEqual(set(s["cards"][0]), {"n", "dur"})

    def test_no_scores_selection_persists_and_reveals(self):
        r = self.make_round(); r.save({"chosen": 2})
        s = r.state(); self.assertTrue(s["revealed"])
        self.assertEqual(s["picks"]["chosen"], r.order[1])
        for scores in s["picks"]["scores"].values():
            self.assertIsNone(scores["like"]); self.assertIsNone(scores["natural"])
        again = audition.Round(self.d, -23, True, True, "")
        self.assertEqual(again.state()["picks"]["chosen"], r.order[1])

    def test_user_choice_wins_over_highest_score(self):
        r = self.make_round()
        r.save({"chosen": 2, "cards": {"1": {"like": 5, "natural": 5}}})
        package = self.d / "packages" / r.order[1]
        package.mkdir(parents=True)
        # workflow expects a dedicated round/ directory.
        round_dir = self.d / "round"; round_dir.mkdir()
        (round_dir / "picks.json").write_text((self.d / "picks.json").read_text())
        s = {"dir": str(self.d), "candidates": {r.order[1]: {"package": str(package)}}}
        cid, got = workflow.chosen(s)
        self.assertEqual(cid, r.order[1]); self.assertEqual(got, package)

    def test_selection_rejects_missing_or_invalid_choice(self):
        r = self.make_round()
        for choice in (None, True, 0, 3):
            with self.assertRaises(ValueError):
                r.save({"chosen": choice})

    def test_package_name_path_and_name_switch(self):
        p = self.d / "我的聊天版"; p.mkdir(); (p / "voice.json").write_text("{}")
        self.assertEqual(resolve_voice("我的聊天版", self.d), p.resolve())
        self.assertEqual(resolve_voice(str(p), self.d), p.resolve())
        with self.assertRaises(ValueError): valid_name("../覆盖")
        with self.assertRaises(ValueError): resolve_voice("不存在", self.d)

    def test_export_rejects_stale_script(self):
        lines = self.d / "lines"; lines.mkdir()
        self.audio(lines / "L001.wav")
        (lines / "L001.json").write_text(json.dumps({"say": "旧稿"}))
        script = self.d / "script.txt"; script.write_text("新稿 | 0.4")
        with self.assertRaisesRegex(ValueError, "本次稿子不符"):
            export_audio(self.d, script, self.d / "output.wav")

    def test_export_writes_audio_and_parseable_loudness_report(self):
        lines = self.d / "lines"; lines.mkdir()
        self.audio(lines / "L001.wav")
        (lines / "L001.json").write_text(json.dumps({"say": "测试句。"}))
        script = self.d / "script.txt"; script.write_text("测试句。 | 0.4")
        out = self.d / "output.wav"
        r = export_audio(self.d, script, out)
        self.assertEqual(sf.info(out).subtype, "PCM_24")
        self.assertIn("output_i", r["ffmpeg_loudnorm"])
        self.assertEqual(json.loads(out.with_suffix(".json").read_text())["lines"], 1)


if __name__ == "__main__":
    unittest.main()
