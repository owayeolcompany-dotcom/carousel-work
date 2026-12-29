#!/bin/bash
cd "$(dirname "$0")/.."
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 이 설치되어 있지 않습니다. https://www.python.org 에서 설치해 주세요."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi

PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python
"$PY" app.py
if [ $? -ne 0 ]; then
  echo ""
  echo "실행 중 오류가 발생했습니다. 먼저 맥 폴더의 업데이트_맥.command 를 실행해 보세요."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi
