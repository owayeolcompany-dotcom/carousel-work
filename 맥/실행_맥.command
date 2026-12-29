#!/bin/bash
cd "$(dirname "$0")/.."
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"

if [ -x .venv/bin/python ]; then
  PY=.venv/bin/python
elif command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  echo "프로그램 설치가 끝나지 않았습니다. 받으신 「처음설치_맥.command」를 더블클릭해 주세요."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi
"$PY" app.py
if [ $? -ne 0 ]; then
  echo ""
  echo "실행 중 오류가 발생했습니다. 먼저 맥 폴더의 업데이트_맥.command 를 실행해 보세요."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi
