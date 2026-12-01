#!/bin/zsh
set -euo pipefail
cd -- "${0:A:h}"
peipei_python="${PEIPEI_PYTHON:-$PWD/.venv/bin/python}"
if [[ ! -x "$peipei_python" ]]; then
  print -u2 '尚未找到项目 Python 环境。请先运行 ./安装.command。'
  exit 1
fi
print '配配将在本机启动。请打开下面显示的地址；按 Control+C 结束服务。'
exec "$peipei_python" .agents/skills/kaikou/tools/web/server.py "$@"
