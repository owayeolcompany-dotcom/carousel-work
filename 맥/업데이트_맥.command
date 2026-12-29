#!/bin/bash
cd "$(dirname "$0")/.."
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"

echo "[1/2] 최신 코드 받는 중..."
if ! command -v git >/dev/null 2>&1; then
  echo "Git 이 설치되어 있지 않습니다. 터미널에서 xcode-select --install 을 실행해 주세요."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi

git pull --ff-only origin main
if [ $? -ne 0 ]; then
  echo "업데이트 중 오류가 발생했습니다."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi

echo "[2/2] 필요한 패키지 확인 및 갱신 중..."
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 이 설치되어 있지 않습니다. https://www.python.org 에서 설치해 주세요."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi

PY=python3
[ -x .venv/bin/python ] && PY=.venv/bin/python
"$PY" -m pip install --upgrade -r requirements.txt
if [ $? -ne 0 ]; then
  echo "패키지 설치 중 오류가 발생했습니다."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi

echo ""
echo "업데이트가 완료되었습니다! 이제 맥 폴더의 실행_맥.command 를 실행하세요."
read -r -p "엔터를 누르면 닫힙니다..."
