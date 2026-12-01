"""把本次稿子的逐句成品按停顿导出；不把过期句子混进新稿。"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path
import model_config  # 使用当前 Python 环境中的 ffmpeg
import numpy as np
import pyloudnorm as pyln
import soundfile as sf


def export_audio(source, script, output, lufs=-16):
    # 独立解析稿子中实际句序（含占位句编号）；与 voice.py 同样跳过段落/注释。
    rows, idx = [], 0
    for raw in Path(script).read_text("utf-8").splitlines():
        s = raw.strip()
        if not s or s.startswith(("#", "@", "[")):
            continue
        idx += 1
        if "【" in s:
            continue
        p = Path(source) / "lines" / f"L{idx:03d}.wav"
        meta = json.loads(p.with_suffix(".json").read_text("utf-8"))
        # 输出目录里旧稿的同序号文件不得冒充本次结果。
        import re
        text = s.rsplit("|", 1)[0].strip()
        say = re.sub(r"\{([^}]*)=>[^}]*\}", r"\1", text).replace("*", "")
        if meta["say"] != say:
            raise ValueError(f"{p.name} 与本次稿子不符，请先完成生成")
        y, sr = sf.read(p, dtype="float32", always_2d=True)
        y = y.mean(1)
        if not np.isfinite(y).all() or len(y) < .1 * sr or np.max(np.abs(y)) < 1e-6:
            raise ValueError(f"无效音频：{p}")
        loud = float(pyln.Meter(sr, block_size=min(.4, len(y) / sr / 2)).integrated_loudness(y))
        y = y * np.float32(10 ** ((-23.5 - loud) / 20))
        rows.append((y, sr, float(s.rsplit("|", 1)[1]) if "|" in s else .4))
    if not rows:
        raise ValueError("没有可导出的句子")
    sr = rows[0][1]
    if any(r[1] != sr or r[2] < 0 for r in rows):
        raise ValueError("采样率不一致，或停顿小于 0")
    parts = []
    for i, (y, _, pause) in enumerate(rows):
        parts.append(y)
        if i < len(rows) - 1:
            parts.append(np.zeros(round(pause * sr), np.float32))
    out = Path(output).resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        raw = Path(d) / "raw.wav"
        sf.write(raw, np.concatenate(parts), sr, subtype="FLOAT")
        cmd = ["ffmpeg", "-v", "info", "-y", "-i", str(raw), "-af",
               f"loudnorm=I={lufs}:TP=-1.5:LRA=7:print_format=json", "-ar", str(sr), "-c:a", "pcm_s24le", str(out)]
        res = subprocess.run(cmd, check=True, capture_output=True, text=True)
    report = {"audio": str(out), "script": str(Path(script).resolve()), "lines": len(rows),
              "seconds": sf.info(out).duration, "target_lufs": lufs,
              "processing": "逐句 -23.5 LUFS；稿子句后停顿另加；FFmpeg loudnorm 最终规整，真峰值目标 -1.5 dBTP",
              "ffmpeg_loudnorm": json.JSONDecoder().raw_decode(res.stderr[res.stderr.rfind("{"):])[0]}
    out.with_suffix(".json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("source"); ap.add_argument("script"); ap.add_argument("output")
    ap.add_argument("--lufs", type=float, default=-16)
    a = ap.parse_args()
    print(json.dumps(export_audio(a.source, a.script, a.output, a.lufs), ensure_ascii=False, indent=2))
