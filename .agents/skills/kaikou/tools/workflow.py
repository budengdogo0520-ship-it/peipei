"""首次建音色与日常配音的 CLI 编排；录音页、盲听页保持原状。"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from model_config import load_config, local_path, complete_model, resolve_model, resolve_asr
from voice_store import resolve_voice, valid_name, voices_root
from export_audio import export_audio

HERE = Path(__file__).resolve().parent


def read(p):
    return json.loads(Path(p).read_text("utf-8"))


def write(p, value):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    temp = p.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), "utf-8"); temp.replace(p)


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True)


def chosen(session):
    round_dir = Path(session["dir"]) / "round"
    picks = read(round_dir / "picks.json")
    if (round_dir / "seed.json").exists() and picks.get("seed") != read(round_dir / "seed.json").get("seed"):
        raise ValueError("本轮已重新盲听，请重新选定候选后再验证或保存")
    cid = picks["chosen"]  # 始终服从主动选择，不从 ranking 或总分推断赢家。
    if cid not in session["candidates"]:
        raise ValueError("所选候选没有可复用配置，请重新生成并建立本轮")
    return cid, Path(session["candidates"][cid]["package"])


def canonical(text):
    return re.sub(r"[\W_]+", "", text).lower()


def main():
    ap = argparse.ArgumentParser(description="配配流程：先选择模型；日常只用已保存音色")
    ap.add_argument("--config"); ap.add_argument("--voices-dir")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("models")
    init = sub.add_parser("init"); init.add_argument("dir"); init.add_argument("--model", required=True)
    init.add_argument("--allow-download", action="store_true")
    for cmd in ("status", "candidate", "round", "validate", "save"):
        p = sub.add_parser(cmd); p.add_argument("session", help="init 创建的 session.json")
        if cmd == "candidate":
            p.add_argument("--ref", required=True); p.add_argument("--text", required=True)
            p.add_argument("--style", required=True); p.add_argument("--variant", default="base")
            p.add_argument("--temperature", type=float, default=.9); p.add_argument("--takes", type=int, default=4)
        elif cmd == "round":
            p.add_argument("--real", required=True, help="没有进参考的真人录音")
        elif cmd == "validate":
            p.add_argument("--text", required=True, help="不同于参考和试听稿的新文案")
        elif cmd == "save":
            p.add_argument("--name", required=True); p.add_argument("--accepted", action="store_true", help="仅在用户确认验证样段后使用")
    daily = sub.add_parser("daily"); daily.add_argument("--voice", required=True)
    daily.add_argument("--text", required=True); daily.add_argument("--out", required=True)
    a = ap.parse_args()
    config_args = ["--config", a.config] if a.config else []
    if a.cmd == "models":
        cfg, root = load_config(a.config)
        rows = [{"choice": k, **v, "local_path": str(local_path(v, root)),
                 "ready": complete_model(local_path(v, root))} for k, v in cfg["models"].items()]
        print(json.dumps({"selected": None, "models": rows, "examples_only": cfg.get("examples_only", {})}, ensure_ascii=False, indent=2))
        return
    if a.cmd == "init":
        d = Path(a.dir).resolve(); f = d / "session.json"
        if f.exists():
            raise ValueError("已有 session.json，先 status 查看或换新目录；不覆盖进度")
        selected = resolve_model(a.model, a.config, a.allow_download)
        asr = resolve_asr(config=a.config, allow_download=a.allow_download)
        s = {"schema_version": 1, "dir": str(d), "step": "recording", **selected,
             "asr": asr, "allow_download": a.allow_download, "candidates": {}}
        write(f, s)
        print(f"首次建立音色：模型选择已记录。接下来检测环境、先听示范，再用原录音页录房间声及多语气多遍参考。进度：{f}")
        return
    if a.cmd == "daily":
        v = resolve_voice(a.voice, a.voices_dir); out = Path(a.out).resolve()
        print(f"日常配音：沿用「{v.name}」的模型、参考和参数，直接生成新文案。", flush=True)
        run(HERE / "voice.py", Path(a.text).resolve(), out, "--voice", v, *config_args)
        report = export_audio(out, a.text, out / "narration.wav")
        write(out / "delivery.json", {"voice_package": str(v), "voice_name": v.name, **report})
        print(f"配音成品：{out / 'narration.wav'}；复用音色：{v}。需要调整时先试听并只重配有问题的句子。")
        return
    f = Path(a.session).resolve(); s = read(f); d = Path(s["dir"])
    if a.cmd == "status":
        next_step = {"recording": "先听语气示范，再录制并清理参考；candidate 生成候选",
                     "candidates": "完成各语气候选后 round，并在原盲听页选一版（评分可跳过）",
                     "blind_listening": "先在盲听页选择，再 validate 用新文案验证",
                     "validation": "试听验证成品；用户满意后 save --accepted，未满意则调整后重验",
                     "saved": "音色已保存，下一次 daily --voice 名称 --text 新文案 --out 输出目录"}
        print(json.dumps({**s, "next": next_step.get(s["step"])}, ensure_ascii=False, indent=2)); return
    if a.cmd == "candidate":
        if s["step"] not in {"recording", "candidates"}:
            raise ValueError("盲听轮次已锁定；新变体请新建会话，保留原候选和选择记录")
        valid_name(a.style); valid_name(a.variant)
        cid = f"{a.style}__qwen__{a.variant}"
        if cid in s["candidates"]:
            raise ValueError("已有同名候选，请更换 variant")
        out, package = d / "candidates" / cid, d / "packages" / cid
        text = Path(a.text).read_text("utf-8")
        if s.get("audition_text") is not None and text != s["audition_text"]:
            raise ValueError("同一轮所有候选必须念同一段试听稿")
        ref = Path(a.ref).resolve()
        if canonical(text) == canonical(ref.with_suffix(".txt").read_text("utf-8")):
            raise ValueError("试听稿需要换成未录过的新稿")
        args = [HERE / "voice.py", Path(a.text).resolve(), out, "--model", s["model"], "--asr", s["asr"],
                "--ref", ref, "--takes", a.takes, "--temperature", a.temperature,
                "--generation", json.dumps(s["generation"]), "--save-voice", package, *config_args]
        if s["allow_download"]: args.append("--allow-download")
        run(*args)
        s["audition_text"] = text
        s["candidates"][cid] = {"output": str(out), "package": str(package), "reference": str(ref), "style": a.style}
        s["step"] = "candidates"; write(f, s)
        print("候选已生成，未选定音色。各语气准备完后建立盲听轮次。")
    elif a.cmd == "round":
        if s["step"] != "candidates" or len(s["candidates"]) < 2:
            raise ValueError("至少准备两个候选，且本轮尚未建立")
        real = Path(a.real).resolve()
        if any(hashlib.sha256(real.read_bytes()).digest() == hashlib.sha256(Path(c["reference"]).read_bytes()).digest() for c in s["candidates"].values()):
            raise ValueError("原声对照不能使用已进参考的同一个文件")
        text = d / "audition.txt"; text.write_text(s["audition_text"], "utf-8")
        run(HERE / "audition/make_round.py", d / "round", "--text", text, "--real", real,
            *[f"{cid}={c['output']}" for cid, c in s["candidates"].items()])
        s["step"] = "blind_listening"; write(f, s)
        print(f"接下来打开原盲听页：python {HERE / 'audition/server.py'} {d / 'round'}。可以直接选，不必打星；选定才揭晓。")
    elif a.cmd == "validate":
        cid, package = chosen(s)
        text = Path(a.text).read_text("utf-8")
        cfg = read(package / "voice.json")
        ref_text = (package / "ref.txt").read_text("utf-8") if (package / "ref.txt").exists() else ""
        if canonical(text) in {canonical(s["audition_text"]), canonical(ref_text)}:
            raise ValueError("验证请换一段不同于参考和试听稿的新文案")
        out = d / "validation" / cid
        run(HERE / "voice.py", Path(a.text).resolve(), out, "--voice", package, *config_args)
        export_audio(out, a.text, out / "narration.wav")
        s.update(step="validation", validation={"chosen": cid, "package_config": cfg,
                 "text": text, "audio": str(out / "narration.wav")})
        write(f, s)
        print(f"验证音频：{out / 'narration.wav'}。请用户听清念字、像不像和自然度；确认后才保存正式命名音色。")
    elif a.cmd == "save":
        cid, package = chosen(s); v = s.get("validation", {})
        if not a.accepted or v.get("chosen") != cid or not Path(v.get("audio", "")).is_file():
            raise ValueError("先 validate 生成新稿样段；用户确认后才加 --accepted 保存，评分不是条件")
        if v["package_config"] != read(package / "voice.json"):
            raise ValueError("音色配置已变化，需要重新验证")
        dest = voices_root(a.voices_dir) / valid_name(a.name)
        if dest.exists():
            raise ValueError("同名音色已存在，请换一个名称；不会覆盖旧音色")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(package, dest)
        cfg = read(dest / "voice.json"); cfg.update(name=a.name, validated=True,
            selection={"chosen": cid, "picks": str(d / "round/picks.json"), "validation_audio": v["audio"]})
        write(dest / "voice.json", cfg)
        s.update(step="saved", saved_voice=str(dest)); write(f, s)
        print(f"音色包：{dest}（参考与配置，用于以后复用）；本次验证音频：{v['audio']}。下次 daily --voice '{a.name}' --text 新文案.txt --out 新输出目录。")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as e:
        raise SystemExit(str(e))
