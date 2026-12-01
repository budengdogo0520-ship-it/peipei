#!/bin/zsh
set -euo pipefail
cd -- "${0:A:h}"

if [[ "$(uname -s)" != Darwin || "$(uname -m)" != arm64 ]]; then
  print -u2 '配配的克隆后端当前需要 Apple Silicon Mac。其他平台尚未接入完整配音流程。'
  exit 1
fi

peipei_python="${PEIPEI_PYTHON:-}"
if [[ -z "$peipei_python" ]]; then
  for candidate in python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(sys.version_info < (3, 10))' 2>/dev/null; then
      peipei_python="$candidate"
      break
    fi
  done
fi
if [[ -z "$peipei_python" ]] || ! "$peipei_python" -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'; then
  print -u2 '请先安装 Python 3.12，再运行本文件。可用 PEIPEI_PYTHON=/完整路径/python3 指定解释器。'
  exit 1
fi

print '正在安装 Python 依赖；这一步不会下载克隆模型。'
if [[ ! -x .venv/bin/python ]]; then
  "$peipei_python" -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python .agents/skills/kaikou/tools/doctor.py
chmod +x 安装.command 配配.command
print '\n安装流程已结束。环境检查缺项请先补齐；之后运行 zsh 配配.command。'
print 'ffmpeg 和 ffprobe 需可从 PATH 调用。模型在网页中选定并允许下载后才会下载。'
