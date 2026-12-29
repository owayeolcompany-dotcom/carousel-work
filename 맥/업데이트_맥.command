#!/bin/bash
cd "$(dirname "$0")/.."
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"

echo "[1/2] 최신 코드 받는 중..."
if ! git --version >/dev/null 2>&1; then
  xcode-select --install >/dev/null 2>&1
  echo "화면에 뜬 설치 창에서 [설치]를 누르고, 끝나면 이 파일을 다시 더블클릭해 주세요."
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
if [ -x .venv/bin/python ]; then
  PY=.venv/bin/python
elif command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  echo "프로그램 설치가 끝나지 않았습니다. 받으신 「처음설치_맥.command」를 더블클릭해 주세요."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi
"$PY" -m pip install --upgrade -r requirements.txt
if [ $? -ne 0 ]; then
  echo "패키지 설치 중 오류가 발생했습니다."
  read -r -p "엔터를 누르면 닫힙니다..."
  exit 1
fi

echo ""
echo "업데이트가 완료되었습니다! 이제 맥 폴더의 실행_맥.command 를 실행하세요."
read -r -p "엔터를 누르면 닫힙니다..."
