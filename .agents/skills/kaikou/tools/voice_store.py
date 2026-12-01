"""音色包命名、发现与重命名；每个名字是一个可搬迁的独立文件夹。"""
import argparse
import json
import os
import re
from pathlib import Path
from model_config import project_root


def voices_root(value=None):
    return Path(value or os.environ.get("KAIKOU_VOICES_DIR") or project_root() / "voices").expanduser().resolve()


def valid_name(name):
    if not name or name.startswith(".") or len(name) > 80 or re.search(r'[\\/:*?"<>|\x00-\x1f]', name):
        raise ValueError("音色名用 1–80 个字符，不能以 . 开头或包含路径符号")
    return name


def resolve_voice(value, root=None):
    p = Path(value).expanduser()
    if not (p / "voice.json").is_file():
        p = voices_root(root) / valid_name(value)
    if not (p / "voice.json").is_file():
        raise ValueError(f"找不到音色包：{value}。先列出已有音色；不要因此自动重新建音色。")
    return p.resolve()


def main():
    ap = argparse.ArgumentParser(description="列出、查看或重命名音色；切换时直接 --voice 新名字")
    ap.add_argument("--voices-dir")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    show = sub.add_parser("show"); show.add_argument("voice")
    ren = sub.add_parser("rename"); ren.add_argument("voice"); ren.add_argument("name")
    a = ap.parse_args()
    root = voices_root(a.voices_dir)
    if a.cmd == "list":
        rows = []
        for p in sorted(root.glob("*/voice.json")):
            c = json.loads(p.read_text("utf-8"))
            rows.append({"name": p.parent.name, "path": str(p.parent), "model": c.get("model"), "validated": c.get("validated", False)})
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        p = resolve_voice(a.voice, root)
        if a.cmd == "rename":
            dest = root / valid_name(a.name)
            if dest.exists():
                raise ValueError(f"已存在同名音色：{dest}")
            root.mkdir(parents=True, exist_ok=True)
            p.rename(dest)
            c = json.loads((dest / "voice.json").read_text("utf-8")); c["name"] = a.name
            (dest / "voice.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), "utf-8")
            p = dest
        print(json.dumps({"path": str(p), **json.loads((p / "voice.json").read_text("utf-8"))}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as e:
        raise SystemExit(str(e))
