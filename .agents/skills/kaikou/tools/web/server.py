#!/usr/bin/env python3
"""配配本机功能页：复用现有工具，原录音与盲听页面只增加导航按钮。"""
import argparse
import json
import mimetypes
import os
import re
import socket
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path.insert(0, str(TOOLS))
from demos import STYLES
from model_config import project_root, load_config, local_path, complete_model
from voice_store import voices_root, valid_name
from workflow import read, write


class Workspace:
    def __init__(self, root, voices=None, config=None):
        self.root = Path(root).resolve(); self.root.mkdir(parents=True, exist_ok=True)
        self.voices = voices_root(voices)
        self.config = config
        self.lock = threading.Lock()
        self.children = {}
        self.job = None
        self.job_file = self.root / "last_job.json"
        if self.job_file.exists():
            self.job = read(self.job_file)
            if self.job["status"] == "running":
                self.job.update(status="error", message="服务重启中断了任务，请检查进度后重试")

    @property
    def config_args(self):
        return ["--config", str(Path(self.config).resolve())] if self.config else []

    @property
    def library_args(self):
        return ["--voices-dir", str(self.voices)]

    def current(self):
        f = self.root / "current.json"
        if not f.exists():
            return None, None
        sid = read(f)["session"]
        if not re.fullmatch(r"[a-f0-9]{12}", sid):
            raise ValueError("会话编号无效")
        f = self.root / "sessions" / sid / "session.json"
        return f, read(f)

    def file_url(self, p):
        return "/files/" + quote(str(Path(p).resolve().relative_to(self.root)))

    def selected(self, s):
        f = Path(s["dir"]) / "round/picks.json"
        if f.exists():
            p = read(f); seed = f.parent / "seed.json"
            if seed.exists() and p.get("seed") != read(seed).get("seed"):
                return None
            return p.get("chosen")

    def model_rows(self):
        cfg, root = load_config(self.config)
        return [{"id": key, "label": item["label"], "use": item["use"],
                 "ready": complete_model(local_path(item, root)), "supported": item.get("backend") == "qwen3"}
                for key, item in cfg["models"].items()]

    def voice_rows(self):
        rows = []
        for p in sorted(self.voices.glob("*/voice.json")):
            c = read(p)
            rows.append({"name": p.parent.name, "path": str(p.parent), "model": c.get("model"),
                         "validated": c.get("validated", False), "test_fixture": c.get("test_fixture", False),
                         "has_reference": (p.parent / "ref.wav").is_file()})
        return rows

    def state(self):
        f, s = self.current()
        session = None
        if s:
            raw = Path(s["dir"]) / "ref/raw"
            takes = read(raw / "takes.json") if (raw / "takes.json").exists() else {}
            cfg = read(Path(s["dir"]) / "recording_list.json")
            required = sum((len(i["lines"]) if "lines" in i else len(i["prompts"]) if "prompts" in i else i.get("takes", 3 if i["type"] == "read" else 1))
                           for i in cfg["items"] if not i.get("optional"))
            chosen = self.selected(s)
            session = {"step": s["step"], "name": s.get("intended_name", ""), "dir": s["dir"],
                       "recorded": len(takes), "required": required, "candidate_count": len(s["candidates"]),
                       "chosen": chosen, "recorder_url": self.child_url("recorder"), "audition_url": self.child_url("audition"),
                       "saved_voice": s.get("saved_voice")}
            # 只有用户选定以后才向功能页提供赢家配置；盲听前不返回候选映射。
            v = s.get("validation", {})
            if chosen and v.get("chosen") == chosen and Path(v.get("audio", "")).is_file():
                session["validation_audio"] = self.file_url(v["audio"]) + "?v=" + str(Path(v["audio"]).stat().st_mtime_ns)
        demos = [{"key": k, "label": v["label"], "hint": v["hint"],
                  "audio": self.file_url(self.root / "demos" / f"{k}.wav") if (self.root / "demos" / f"{k}.wav").is_file() else None}
                 for k, v in STYLES.items()]
        deliveries = []
        for p in sorted((self.root / "deliveries").glob("*/delivery.json"), reverse=True)[:10]:
            d = read(p)
            if Path(d["audio"]).is_file():
                deliveries.append({"voice": d["voice_name"], "path": d["audio"], "audio": self.file_url(d["audio"]),
                                   "report": self.file_url(p), "seconds": d["seconds"]})
        return {"app": "kaikou-web", "models": self.model_rows(), "voices": self.voice_rows(),
                "voices_dir": str(self.voices), "session": session, "demos": demos, "deliveries": deliveries,
                "job": self.job}

    def child_url(self, key):
        c = self.children.get(key)
        if c and c["process"].poll() is None:
            return c["url"]

    def run(self, *args):
        log = self.root / "task.log"
        with log.open("a") as stream:
            stream.write("\n" + self.job["message"] + "\n"); stream.flush()
            p = subprocess.run([sys.executable, *map(str, args)], cwd=project_root(), env=os.environ.copy(),
                               stdin=subprocess.DEVNULL, stdout=stream, stderr=stream)
        if p.returncode:
            tail = log.read_text("utf-8", errors="replace")[-1800:]
            raise ValueError("操作未完成，请检查以下详情：\n" + tail)

    def workflow(self, *args):
        self.run(TOOLS / "workflow.py", *self.config_args, *self.library_args, *args)

    def child(self, key, *args):
        if url := self.child_url(key):
            return url
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]
        with (self.root / f"{key}.log").open("a") as log:
            p = subprocess.Popen([sys.executable, *map(str, args), "--port", str(port)], cwd=project_root(),
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        for _ in range(80):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.1):
                    url = f"http://127.0.0.1:{port}/"
                    self.children[key] = {"process": p, "url": url}
                    return url
            except OSError:
                if p.poll() is not None:
                    raise ValueError(f"页面服务未能启动：{key}")
                time.sleep(.1)
        p.terminate()
        raise ValueError("页面服务启动超时，请重试")

    def begin(self, action, data):
        # 先验证用户输入，不为错误点击创建任务或目录。
        if action == "init":
            choices = {m["id"]: m for m in self.model_rows()}
            if data.get("model") not in choices:
                raise ValueError("请先选择模型，页面不会替你使用默认模型")
            m = choices[data["model"]]
            if not m["supported"]:
                raise ValueError("该模型尚未接入")
            if not m["ready"] and data.get("allow_download") is not True:
                raise ValueError("所选模型尚未下载完整，请选本地模型或明确勾选允许下载")
            if data.get("name"):
                valid_name(data["name"])
        elif action in {"prepare", "validate", "save", "record", "audition"}:
            _, s = self.current()
            if not s:
                raise ValueError("请先选择模型并开始建立音色")
            if action == "prepare" and len(self._recording_plan(s)) < 2:
                raise ValueError("至少需要两种已完整录制的语气")
            if action in {"validate", "save"} and not self.selected(s):
                raise ValueError("请先在盲听页选定一个候选，无需评分")
            if action == "save":
                if data.get("accepted") is not True:
                    raise ValueError("请先试听验证样段，满意后勾选确认")
                valid_name(data.get("name", ""))
        elif action in {"daily", "rename"}:
            if data.get("voice") not in {v["name"] for v in self.voice_rows()}:
                raise ValueError("请先选择一个已保存音色")
            if action == "rename":
                valid_name(data.get("name", ""))
                if (self.voices / data["name"]).exists():
                    raise ValueError("已存在同名音色，请换个名字")
        elif action not in {"demos", "doctor"}:
            raise ValueError("未知操作")
        if action in {"daily", "validate"} and not str(data.get("text", "")).strip():
            raise ValueError("请输入新文案")
        if action == "prepare" and not str(data.get("text", "")).strip():
            raise ValueError("请输入未录过的试听稿")
        with self.lock:
            if self.job and self.job["status"] == "running":
                raise ValueError("当前任务尚未完成，请等待，不必重复点击")
            self.job = {"id": uuid.uuid4().hex[:12], "action": action, "status": "running", "message": "正在准备…", "error": None}
            write(self.job_file, self.job)
            threading.Thread(target=self._worker, args=(action, data), daemon=True).start()
        return self.job

    def progress(self, message):
        self.job["message"] = message; write(self.job_file, self.job)

    def _worker(self, action, data):
        try:
            self.execute(action, data)
            self.job["status"] = "done"
        except Exception as e:
            self.job.update(status="error", message="操作未完成", error=str(e))
        finally:
            write(self.job_file, self.job)

    def _recording_plan(self, s):
        raw = Path(s["dir"]) / "ref/raw"
        cfg = read(Path(s["dir"]) / "recording_list.json")
        takes = read(raw / "takes.json") if (raw / "takes.json").exists() else {}
        plan = []
        for item in cfg["items"]:
            if item.get("optional"):
                continue
            n = len(item["lines"]) if "lines" in item else len(item["prompts"]) if "prompts" in item else item.get("takes", 3 if item["type"] == "read" else 1)
            if any(f"{item['key']}_{i}" not in takes for i in range(1, n + 1)):
                raise ValueError(f"{item['title']}还没有录齐，请先完成清单中的必录条目")
        for item in cfg["items"]:
            if item["type"] != "read" or item.get("lines"):
                continue
            slots = [f"{item['key']}_{i}" for i in range(1, item.get("takes", 3) + 1)]
            present = all(k in takes and (raw / f"{k}.wav").is_file() for k in slots)
            if not present:
                if not item.get("optional"):
                    raise ValueError(f"{item['title']}还没有录齐，请先完成每种语气的全部录音")
                continue
            for k in slots:
                t = takes[k]
                if t.get("clipped", 0) or t.get("snr_room_db", 99) < 22 or t.get("asr", {}).get("ratio", 1) is not None and t.get("asr", {}).get("ratio", 1) < .9:
                    raise ValueError(f"{k}有削波、噪声或念字问题，请回录音页检查并重录")
            plan.append((item, [raw / f"{k}.wav" for k in slots]))
        room = [k for k, t in takes.items() if t.get("type") == "room"]
        if not room or not any(takes[k].get("pass") for k in room):
            raise ValueError("请先完成合格的房间底噪检测")
        return plan

    def execute(self, action, data):
        if action == "doctor":
            self.progress("正在检查环境，不下载模型…")
            r = subprocess.run([sys.executable, str(TOOLS / "doctor.py"), *self.config_args],
                               cwd=project_root(), capture_output=True, text=True)
            self.job["report"] = r.stdout + r.stderr
            if r.returncode:
                raise ValueError("环境检查未完成：" + r.stderr[-1000:])
            self.progress("环境检查完成，可展开查看结果；模型就绪状态见下方")
            return
        if action == "demos":
            self.progress("正在准备六种语气示范…")
            self.run(TOOLS / "demos.py", self.root / "demos")
            self.progress("示范已准备好，可以直接播放")
            return
        if action == "init":
            old = self.child_url("recorder")
            if old:
                self.children.pop("recorder")["process"].terminate()
            if self.child_url("audition"):
                self.children.pop("audition")["process"].terminate()
            sid = uuid.uuid4().hex[:12]; d = self.root / "sessions" / sid
            self.progress("正在使用你选定的模型建立录音会话…")
            args = ["init", d, "--model", data["model"]]
            if data.get("allow_download") is True:
                args.append("--allow-download")
            self.workflow(*args)
            s = read(d / "session.json"); s["intended_name"] = data.get("name", "")
            write(d / "session.json", s)
            write(d / "recording_list.json", read(TOOLS / "recorder/list_zh.json"))
            write(self.root / "current.json", {"session": sid})
            self.progress("模型已确认。先听语气示范，再打开录音页录制")
            return
        if action == "rename":
            self.progress("正在重命名音色…")
            self.run(TOOLS / "voice_store.py", *self.library_args, "rename", data["voice"], data["name"])
            self.progress("名称已更新，可按新名称选择配音")
            return
        if action == "daily":
            d = self.root / "deliveries" / (time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6])
            d.mkdir(parents=True)
            script = d / "script.txt"; script.write_text(data["text"].strip() + "\n", "utf-8")
            self.progress("正在沿用已存音色，为新文案生成并检查配音…")
            self.workflow("daily", "--voice", data["voice"], "--text", script, "--out", d)
            self.progress("配音已导出，可试听或下载")
            return
        f, s = self.current(); d = Path(s["dir"])
        if action == "record":
            self.child("recorder", TOOLS / "recorder/server.py", "--out", d / "ref/raw", "--list", d / "recording_list.json", "--asr", s["asr"])
            self.progress("录音页已就绪，点击“打开录音页”开始录制")
        elif action == "audition":
            if not (d / "round/text.txt").is_file():
                raise ValueError("请先完成录音并生成候选")
            self.child("audition", TOOLS / "audition/server.py", d / "round")
            self.progress("盲听页已就绪，听完可直接选择，无需评分")
        elif action == "prepare":
            if s["step"] not in {"recording", "candidates"}:
                raise ValueError("已有盲听轮次，请直接打开盲听页；新一轮另建会话")
            plan = self._recording_plan(s)
            raw = d / "ref/raw"; state = read(raw / "takes.json")
            originals = [raw / f"{k}.wav" for k, v in state.items() if v.get("item") == "V" and (raw / f"{k}.wav").is_file()]
            if not originals:
                raise ValueError("请录制至少一条不进入参考的真人对照句")
            text = d / "audition_new.txt"
            if s.get("audition_text") and s["audition_text"].strip() != data["text"].strip():
                raise ValueError("已有候选，请保持同一轮试听稿不变，或新建会话")
            text.write_text(data["text"].strip() + "\n", "utf-8")
            for n, (item, audio) in enumerate(plan, 1):
                cid = f"{item['key']}__qwen__base"
                if cid in read(f)["candidates"]:
                    continue
                self.progress(f"正在准备{item['title']}参考与候选（{n}/{len(plan)}）…")
                ref = d / "ref" / item["key"]
                script = d / f"{item['key']}_read.txt"
                script.write_text("\n".join(x.strip() for x in re.split(r"(?<=[。！？])", item["text"]) if x.strip()), "utf-8")
                self.run(TOOLS / "ref_prep.py", *audio, "--script", script, "--lang", "zh", "--asr", s["asr"], "--out", ref, *self.config_args)
                self.workflow("candidate", f, "--ref", ref / "ref.wav", "--style", item["key"], "--text", text)
            self.progress("正在整理匿名候选与原声对照…")
            self.workflow("round", f, "--real", originals[0])
            self.child("audition", TOOLS / "audition/server.py", d / "round")
            self.progress("候选已准备好，请打开盲听页直接选择满意的一版")
        elif action == "validate":
            self.progress("正在用另一段新文案验证所选音色…")
            script = d / "validation_new.txt"; script.write_text(data["text"].strip() + "\n", "utf-8")
            self.workflow("validate", f, "--text", script)
            self.progress("验证音频已生成，请试听，满意后命名保存")
        elif action == "save":
            self.progress("正在保存你已确认的音色与配置…")
            self.workflow("save", f, "--name", data["name"], "--accepted")
            self.progress("音色已命名保存，下次在“日常配音”直接选择即可")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, mime="application/json; charset=utf-8", status=200):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status); self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store"); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def host_ok(self):
        port = self.server.server_address[1]
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self.host_ok():
            return self.send({"error": "bad host"}, status=403)
        path = urlsplit(self.path).path; w = self.server.workspace
        try:
            if path == "/":
                return self.send((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            if path in {"/ui.css", "/ui.js"}:
                return self.send((TOOLS / path[1:]).read_bytes(), "text/css; charset=utf-8" if path.endswith(".css") else "text/javascript; charset=utf-8")
            if path == "/api/state":
                return self.send(w.state())
            if path.startswith("/files/"):
                p = (w.root / unquote(path[7:])).resolve()
                if not p.is_relative_to(w.root) or p.suffix not in {".wav", ".json", ".txt"}:
                    return self.send({"error": "forbidden"}, status=403)
                # 原始参考和候选不能通过功能页绕开盲听；只允许公开示范、验证和配音成品。
                rel = p.relative_to(w.root)
                allowed = rel.parts[0] in {"demos", "deliveries"} or (len(rel.parts) > 3 and rel.parts[0] == "sessions" and rel.parts[2] == "validation")
                if not allowed:
                    return self.send({"error": "forbidden"}, status=403)
                return self.send(p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream")
            if path == "/voice-reference":
                name = parse_qs(urlsplit(self.path).query).get("name", [""])[0]
                p = w.voices / valid_name(name) / "ref.wav"
                return self.send(p.read_bytes(), "audio/wav")
        except (ValueError, OSError, KeyError) as e:
            return self.send({"error": str(e)}, status=400)
        self.send({"error": "not found"}, status=404)

    def do_POST(self):
        if not self.host_ok() or self.headers.get("X-Kaikou") != "1":
            return self.send({"error": "forbidden"}, status=403)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 50_000:
                raise ValueError("文案过长或请求无效")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("请求格式无效")
            action = urlsplit(self.path).path.removeprefix("/api/action/")
            return self.send({"job": self.server.workspace.begin(action, data)})
        except (ValueError, OSError, KeyError) as e:
            return self.send({"error": str(e)}, status=400)


def main():
    ap = argparse.ArgumentParser(description="配配功能按钮服务，仅本机访问")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--workspace", default=str(project_root() / ".kaikou/web"))
    ap.add_argument("--voices-dir"); ap.add_argument("--config")
    a = ap.parse_args()
    w = Workspace(a.workspace, a.voices_dir, a.config)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.workspace = w
    url = f"http://127.0.0.1:{server.server_address[1]}"
    write(w.root / "service.json", {"url": url, "pid": os.getpid()})
    print(f"配配功能页：{url}", flush=True)
    try:
        server.serve_forever()
    finally:
        for c in w.children.values():
            if c["process"].poll() is None:
                c["process"].terminate()


if __name__ == "__main__":
    main()
