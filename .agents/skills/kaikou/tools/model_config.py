"""模型发现与解析。只读本地配置；未允许下载时不向 Hub 发请求。"""
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# 直接运行虚拟环境 Python 也能让 Whisper 找到同一环境的 ffmpeg。
os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
BACKENDS = {"qwen3"}
GENERATION_KEYS = {"top_k", "top_p", "repetition_penalty"}


def project_root():
    for p in (Path.cwd(), *Path.cwd().parents):
        if (p / ".agents/skills/kaikou").exists() or (p / ".kaikou/models.json").exists():
            return p
    # 项目安装：<项目>/.agents/skills/kaikou/tools
    if HERE.parents[2].name == ".agents":
        return HERE.parents[3]
    return Path.cwd()


def load_config(path=None):
    root = project_root()
    chosen = path or os.environ.get("KAIKOU_MODEL_CONFIG")
    p = Path(chosen).expanduser().resolve() if chosen else root / ".kaikou/models.json"
    if not chosen and not p.exists():
        p = HERE / "models.json"
    return json.loads(p.read_text("utf-8")), root


def complete_model(path):
    """识别半下载目录：配置、主权重及索引中的每个分片都要存在。"""
    p = Path(path)
    if not (p / "config.json").is_file():
        return False
    indices = list(p.rglob("*.safetensors.index.json"))
    try:
        if not any(p.glob("*.safetensors")) and not (p / "weights.npz").is_file() and not any(i.parent == p for i in indices):
            return False
        for i in indices:
            weights = set(json.loads(i.read_text("utf-8"))["weight_map"].values())
            if not weights or any(not (i.parent / w).is_file() for w in weights):
                return False
        # Qwen 的语音 tokenizer 也有独立权重。
        t = p / "speech_tokenizer"
        if t.is_dir() and not any(t.glob("*.safetensors")):
            return False
    except (KeyError, ValueError, OSError):
        return False
    return True


def local_path(entry, root):
    p = Path(entry.get("path", "")).expanduser()
    return (p if p.is_absolute() else root / p).resolve()


def cached_repo(repo):
    try:
        from huggingface_hub import snapshot_download
        p = Path(snapshot_download(repo, local_files_only=True))
        return p if complete_model(p) else None
    except Exception:
        return None


def resolve_model(value, config=None, allow_download=False):
    if not value:
        raise ValueError("尚未选择模型。先运行 workflow.py models，说明选项并让用户决定；再传 --model，或用 --voice 沿用音色包。")
    cfg, root = load_config(config)
    entry = cfg["models"].get(value)
    if entry:
        backend = entry["backend"]
        if backend not in BACKENDS:
            raise ValueError(f"尚未实现后端：{backend}")
        p = local_path(entry, root)
        target = str(p) if complete_model(p) else entry.get("repo")
        if not target:
            raise ValueError(f"模型不完整：{p}")
        generation = entry.get("generation", {})
    else:
        p = Path(value).expanduser()
        if p.is_dir() or p.is_absolute() or value.startswith((".", "~")):
            if not complete_model(p):
                raise ValueError(f"模型目录缺少完整权重：{p}。请检查下载或显式选择其他模型。")
            target = str(p.resolve())
        else:
            target = value
        backend, generation = "qwen3", {}
    validate_generation(generation)
    if not Path(target).is_dir():
        cached = cached_repo(target)
        if cached:
            target = str(cached)
        elif not allow_download:
            raise ValueError(f"{value} 尚未完整下载。先说明下载和内存需求；用户决定后显式加 --allow-download。")
        else:
            from huggingface_hub import snapshot_download
            target = snapshot_download(target)
            if not complete_model(target):
                raise ValueError(f"下载后权重仍不完整：{target}")
    if Path(target).is_dir():
        model_cfg = json.loads((Path(target) / "config.json").read_text("utf-8"))
        if model_cfg.get("model_type") != "qwen3_tts" or model_cfg.get("tts_model_type", "base").lower() != "base":
            raise ValueError("当前统一后端只支持 Qwen3-TTS Base 克隆权重；其他架构需新增适配器。")
    return {"model": target, "backend": backend, "generation": generation, "model_choice": value}


def resolve_asr(value=None, config=None, allow_download=False):
    cfg, root = load_config(config)
    if value:
        p = Path(value).expanduser()
        if p.is_dir():
            if not complete_model(p):
                raise ValueError(f"ASR 权重不完整：{p}")
            return str(p.resolve())
        if p.is_absolute() or value.startswith((".", "~")):
            raise ValueError(f"找不到 ASR：{p}")
        repo = value
    else:
        p = local_path(cfg["asr"], root)
        if complete_model(p):
            return str(p)
        repo = cfg["asr"]["repo"]
    cached = cached_repo(repo)
    if cached:
        return str(cached)
    if not allow_download:
        raise ValueError("文字核对模型未就绪。配置本地 ASR，或经用户决定后加 --allow-download；录音可用 --no-asr。")
    from huggingface_hub import snapshot_download
    downloaded = snapshot_download(repo)
    if not complete_model(downloaded):
        raise ValueError(f"ASR 下载不完整：{downloaded}")
    return downloaded


def validate_generation(params):
    if not isinstance(params, dict) or set(params) - GENERATION_KEYS:
        raise ValueError(f"generation 只支持 {sorted(GENERATION_KEYS)}")


def model_identity(target):
    p = Path(target)
    if not p.is_dir():
        return target
    h = hashlib.sha256()
    for f in sorted(p.rglob("*")):
        if f.is_file() and f.suffix in {".json", ".safetensors"}:
            h.update(str(f.relative_to(p)).encode())
            if f.suffix == ".json":
                h.update(f.read_bytes())
            else:
                s = f.stat()
                h.update(f"{s.st_size}:{s.st_mtime_ns}".encode())
    return h.hexdigest()
