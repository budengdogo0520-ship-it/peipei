"""原录音/盲听页的统一功能入口；需要时启动本机服务，不下载模型。"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen
from model_config import project_root


def ensure_workbench():
    root = project_root() / ".kaikou/web"
    info = root / "service.json"
    def running():
        try:
            url = json.loads(info.read_text("utf-8"))["url"]
            if not url.startswith("http://127.0.0.1:"):
                return None
            with urlopen(url + "/api/state", timeout=.4) as r:
                return url if json.load(r).get("app") == "kaikou-web" else None
        except (OSError, ValueError, KeyError):
            return None
    if url := running():
        return url
    root.mkdir(parents=True, exist_ok=True)
    with (root / "server.log").open("a") as log:
        p = subprocess.Popen([sys.executable, str(Path(__file__).parent / "web/server.py")],
                             cwd=project_root(), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True, env=os.environ.copy())
    for _ in range(80):
        if url := running():
            return url
        if p.poll() is not None:
            raise ValueError("功能服务未能启动，请查看 .kaikou/web/server.log")
        time.sleep(.1)
    raise ValueError("功能服务启动超时，请稍后重新点击")


def redirect(handler):
    from urllib.parse import parse_qs, urlsplit
    q = parse_qs(urlsplit(handler.path).query)
    view = q.get("view", ["setup"])[0]
    if view not in {"setup", "demos", "voices", "daily"}:
        view = "setup"
    try:
        url = ensure_workbench() + "/#" + view
    except ValueError as e:
        return handler.send_json({"error": str(e)}, 503)
    handler.send_response(303)
    handler.send_header("Location", url)
    handler.send_header("Content-Length", "0")
    handler.end_headers()
