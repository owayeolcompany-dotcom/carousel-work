#!/bin/bash
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"
cd "$HOME/Desktop" || exit 1
command -v git >/dev/null || { echo "Git 이 없습니다. 터미널에서 xcode-select --install 을 실행해 주세요."; read -r -p "엔터를 누르면 닫힙니다..."; exit 1; }
command -v python3 >/dev/null || { echo "Python 3 을 먼저 설치해 주세요: https://www.python.org"; read -r -p "엔터를 누르면 닫힙니다..."; exit 1; }
[ -e carousel-work ] && { echo "바탕화면에 carousel-work 폴더가 이미 있습니다. 지우거나 이름을 바꾼 뒤 다시 실행하세요."; read -r -p "엔터를 누르면 닫힙니다..."; exit 1; }
echo "[1/3] 프로그램 받는 중..."
git clone https://github.com/owayeolcompany-dotcom/carousel-work.git || { read -r -p "오류. 엔터..."; exit 1; }
echo "[2/3] 필요한 패키지 설치 중..."
python3 -m pip install -r carousel-work/requirements.txt || { read -r -p "오류. 엔터..."; exit 1; }
chmod +x carousel-work/맥/*.command
echo "[3/3] 바탕화면 아이콘 만드는 중..."
osascript -e 'tell application "Finder" to make alias file to (POSIX file "'"$HOME"'/Desktop/carousel-work") at (path to desktop folder) with properties {name:"인스타 캐러셀"}' >/dev/null
osascript -l JavaScript -e 'ObjC.import("AppKit"); var h=$.NSHomeDirectory().js; var img=$.NSImage.alloc.initWithContentsOfFile(h+"/Desktop/carousel-work/아이콘/insta.png"); $.NSWorkspace.sharedWorkspace.setIconForFileOptions(img, h+"/Desktop/인스타 캐러셀", 0);' >/dev/null
echo ""
echo "설치 완료! 바탕화면 carousel-work/맥/실행_맥.command 를 더블클릭하세요."
open carousel-work/맥
read -r -p "엔터를 누르면 닫힙니다..."
