"""录音前的语气示范，通过 Skill 对话播放；不改变录音页。

有匹配风格的已保存音色，用 --style-voices 映射复用 voice.py；首次无音色时用已安装的 macOS 中文系统语音。
系统语音只示范节奏、停顿和大致语调，不承诺演员式情绪表演。
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np
import soundfile as sf
from voice_store import resolve_voice

STYLES = {
    "explain": {"label": "讲解", "rate": 185, "pitch": 47, "hint": "平稳清楚，像给朋友解释；原因前稍停，句尾落稳。",
                "parts": [["先把窗户打开，让空气流通一下。", .35], ["因为屋里湿度降下来，玻璃上的水雾就会少一些。", .3]]},
    "chat": {"label": "聊天", "rate": 205, "pitch": 48, "hint": "像向朋友随口分享；第一句轻一点，嗯之后留一点反应时间，句尾放松。",
             "parts": [["我本来只想出去走走，没想到又买了一袋草莓。", .3], ["嗯，还挺甜的。", .4], ["下回你也尝尝吧。", .3]]},
    "story": {"label": "讲故事", "rate": 165, "pitch": 44, "hint": "前面慢慢铺开；转折前停一下，最后一句亮一点，不要从头到尾一个力度。",
              "parts": [["那天傍晚，我又走过了那条小巷。", .65], ["就在转身的时候，我忽然听见了熟悉的叫声。", .55], ["原来，小狗真的回来了。", .3]]},
    "formal": {"label": "正式播音", "rate": 180, "pitch": 43, "hint": "字头清楚、速度均匀；按意群停顿，句尾收稳，保持克制，不用喊。",
               "parts": [["各位听众，大家好。", .5], ["今天下午，社区图书馆正式开放。", .45], ["市民可凭有效证件，办理借阅手续。", .3]]},
    "mixed": {"label": "中英夹杂和数字", "rate": 180, "pitch": 47, "hint": "中文照常说；英文与数字不抢拍，专有名词前后留一点空间。",
              "parts": [["这次我用 Python 整理字幕。", .35], ["导出四 K 视频之前，先检查音量和画面。", .3]]},
    "opening": {"label": "有劲的开场", "rate": 225, "pitch": 52, "hint": "问题抛得清楚，停一下等对方反应；后半句提起精神，不要靠喊提高力度。",
                "parts": [["一粒黄豆，怎么变成你手里的豆浆？", .4], ["今天就带你走进店里，从第一步看起！", .3]]}
}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out"); ap.add_argument("--styles", nargs="+", choices=list(STYLES), default=list(STYLES))
    ap.add_argument("--style-voices", help="JSON：风格键 -> 匹配风格的已保存音色名或路径")
    ap.add_argument("--voices-dir"); ap.add_argument("--system-voice", default="Tingting")
    a = ap.parse_args(); out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    voices = json.loads(Path(a.style_voices).read_text("utf-8")) if a.style_voices else {}
    index = {}
    for key in a.styles:
        style = STYLES[key]; dst = out / f"{key}.wav"
        package = resolve_voice(voices[key], a.voices_dir) if key in voices else None
        if not package:
            if sys.platform != "darwin" or not shutil.which("say"):
                raise ValueError("本机没有可用系统示范语音。请通过 --style-voices 指定已保存的风格音色；不要要求用户在没听示范时录音。")
            available = subprocess.run(["say", "-v", "?"], check=True, capture_output=True, text=True).stdout
            if not any(line.split("#")[0].strip().startswith(a.system_voice + " ") for line in available.splitlines()):
                raise ValueError("指定系统语音尚未安装，请选择 say -v '?' 列出的中文语音，不自动下载")
        config = {"style": style, "voice": str(package) if package else a.system_voice,
                  "source": "saved_voice" if package else "macOS_say", "version": 1}
        if package:
            config["voice_config"] = json.loads((package / "voice.json").read_text("utf-8"))
        fingerprint = hashlib.sha256(json.dumps(config, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        info_file = out / f"{key}.json"
        if not (dst.exists() and info_file.exists() and json.loads(info_file.read_text("utf-8")).get("fingerprint") == fingerprint):
            if package:
                work = out / f"{key}_generation"; work.mkdir(exist_ok=True)
                script = work / "script.txt"
                script.write_text("\n".join(f"{text} | {pause}" for text, pause in style["parts"]), "utf-8")
                subprocess.run([sys.executable, str(Path(__file__).with_name("voice.py")), str(script), str(work),
                                "--voice", str(package)], check=True)
                sys.path.insert(0, str(Path(__file__).parent))
                from export_audio import export_audio
                export_audio(work, script, dst)
            else:
                with tempfile.TemporaryDirectory() as temp:
                    parts = []; sr = None
                    for i, (text, pause) in enumerate(style["parts"]):
                        p = Path(temp) / f"{i}.aiff"
                        # 输出到文件，不抢音频设备，不自动播放；由对话音频播放器供用户先听。
                        subprocess.run(["say", "-v", a.system_voice, "-r", str(style["rate"]), "-o", str(p),
                                        f"[[pbas {style['pitch']}]]{text}"], check=True)
                        y, rate = sf.read(p, dtype="float32", always_2d=True)
                        if sr is not None and rate != sr:
                            raise ValueError("系统语音采样率变化")
                        sr = rate; parts.extend([y.mean(1), np.zeros(round(pause * sr), np.float32)])
                    sf.write(dst, np.concatenate(parts), sr, subtype="PCM_24")
            info = {**config, "fingerprint": fingerprint, "audio": str(dst), "hint": style["hint"],
                    "limitation": "节奏、停顿及大致语调示范；情绪需结合提示理解，不代表目标音色或演员式表演"}
            info_file.write_text(json.dumps(info, ensure_ascii=False, indent=2), "utf-8")
        index[key] = json.loads(info_file.read_text("utf-8"))
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps(index, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        raise SystemExit(str(e))
