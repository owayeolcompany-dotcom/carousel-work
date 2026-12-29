#!/bin/bash
# 인스타 캐러셀 - 맥 처음 설치 (더블클릭용). 맥 기본 bash 3.2 에서 동작하도록 작성.
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"
export GIT_TERMINAL_PROMPT=0

REPO="https://github.com/owayeolcompany-dotcom/carousel-work.git"
DESK="$HOME/Desktop"
APP="$DESK/carousel-work"
VPY="$APP/.venv/bin/python"
MARK="$APP/.git/carousel_installing"   # 이 설치 파일이 설치하다 만 폴더라는 표시
UV_HOME="$HOME/.local/share/carousel-uv"
LOCK="${TMPDIR:-/tmp}/carousel-work-install.lock"
WORK=""

cleanup() {
  [ -n "$WORK" ] && rm -rf "$WORK"
  [ "$(cat "$LOCK/pid" 2>/dev/null)" = "$$" ] && rm -rf "$LOCK"
}

stop() {   # 쉬운 안내를 보여 주고 멈춘다
  echo ""
  echo "--------------------------------------------------"
  for line in "$@"; do echo "$line"; done
  echo "--------------------------------------------------"
  read -r -p "엔터를 누르면 끝납니다..."
  exit 1
}

unlock() { xattr -dr com.apple.quarantine "$1" >/dev/null 2>&1 || true; }

git_ok() {
  # 맥의 /usr/bin/git 은 개발자 도구가 없어도 파일이 있으므로 실제 설치 여부를 함께 본다.
  local g
  g="$(command -v git)" || return 1
  if [ "$g" = "/usr/bin/git" ]; then xcode-select -p >/dev/null 2>&1 || return 1; fi
  git --version >/dev/null 2>&1
}

ensure_git() {
  git_ok && return 0
  echo ""
  echo "  맥에 필요한 기본 도구를 먼저 설치합니다."
  echo "  1) 화면에 뜬 설치 창에서 [설치] 버튼을 누르고, [동의]를 눌러 주세요."
  echo "  2) 설치가 끝나면 이 창에서 엔터를 눌러 주세요. (안 눌러도 자동으로 확인합니다)"
  echo "  * 인터넷 속도에 따라 5~30분쯤 걸릴 수 있습니다. 이 창은 닫지 마세요."
  xcode-select --install >/dev/null 2>&1
  local start=$SECONDS before try
  # 상한: 최대 60분 또는 400번 확인
  for ((try = 1; try <= 400; try++)); do
    [ $((SECONDS - start)) -ge 3600 ] && break
    before=$SECONDS
    read -r -t 20
    git_ok && { echo "  기본 도구 설치 확인!"; return 0; }
    if [ $((SECONDS - before)) -lt 2 ]; then
      echo "  아직 설치 중입니다. 설치 창이 끝날 때까지 기다려 주세요."
      sleep 3
    fi
  done
  return 1
}

find_python() {   # 이미 있는 Python 3.10 이상 찾기
  local p
  for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10 \
           /opt/homebrew/bin/python3 /usr/local/bin/python3 \
           /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
    command -v "$p" >/dev/null 2>&1 || continue
    "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1 && { echo "$p"; return 0; }
  done
  return 1
}

packages_ok() { "$VPY" -c 'import PySide6.QtWidgets, PIL, qrcode, cv2' >/dev/null 2>&1; }

install_packages() {
  "$VPY" -m pip --version >/dev/null 2>&1 || "$VPY" -m ensurepip >/dev/null 2>&1
  "$VPY" -m pip install --disable-pip-version-check -r "$APP/requirements.txt" && packages_ok
}

find_uv() {
  local u
  for u in "$UV_HOME/uv" uv; do
    command -v "$u" >/dev/null 2>&1 && { echo "$u"; return 0; }
  done
  return 1
}

setup_with_uv() {   # 관리자 암호 없이 전용 Python 3.12 준비 (Apple Silicon / Intel 자동)
  local uv
  if ! uv="$(find_uv)"; then
    curl -LsSf --retry 3 --connect-timeout 20 --max-time 300 https://astral.sh/uv/install.sh -o "$WORK/uv.sh" || return 1
    UV_UNMANAGED_INSTALL="$UV_HOME" sh "$WORK/uv.sh" >/dev/null 2>&1 || return 1
    uv="$(find_uv)" || return 1
  fi
  UV_PYTHON_PREFERENCE=only-managed "$uv" venv --no-project --seed --python 3.12 "$APP/.venv" || return 1
  install_packages
}

setup_python() {
  local py
  if [ -x "$VPY" ]; then install_packages && return 0; fi
  # 여기 오는 .venv 는 이 설치 파일이 만들다 만 것뿐이다 (사용자 자료 아님)
  rm -rf "$APP/.venv"
  if py="$(find_python)"; then
    "$py" -m venv "$APP/.venv" && install_packages && return 0
    echo "  맥에 있던 Python 으로는 안 되어, 전용 Python 을 준비합니다..."
    rm -rf "$APP/.venv"
  else
    echo "  Python 을 자동으로 준비합니다. (비밀번호 필요 없음)"
  fi
  setup_with_uv
}

make_icon() {   # 실패해도 설치는 계속한다
  [ -e "$DESK/인스타 캐러셀" ] && return 0
  osascript -e 'tell application "Finder" to make alias file to (POSIX file "'"$APP"'/맥/실행_맥.command") at (path to desktop folder) with properties {name:"인스타 캐러셀"}' >/dev/null 2>&1
  osascript -l JavaScript -e 'ObjC.import("AppKit"); var h=$.NSHomeDirectory().js; var img=$.NSImage.alloc.initWithContentsOfFile(h+"/Desktop/carousel-work/아이콘/insta.png"); $.NSWorkspace.sharedWorkspace.setIconForFileOptions(img, h+"/Desktop/인스타 캐러셀", 0);' >/dev/null 2>&1
  [ -e "$DESK/인스타 캐러셀" ] || echo "  (바탕화면 아이콘은 못 만들었습니다. carousel-work > 맥 > 실행_맥.command 를 더블클릭해도 켜집니다)"
  return 0
}

finish() {   # 권한 정리 → 아이콘 → 프로그램 켜기
  chmod +x "$APP/맥/"*.command 2>/dev/null
  unlock "$APP"
  make_icon
  echo ""
  echo "$1"
  echo "프로그램을 켭니다. 다음부터는 바탕화면의 「인스타 캐러셀」을 더블클릭하세요."
  if ! open "$APP/맥/실행_맥.command" >/dev/null 2>&1; then
    (cd "$APP" && nohup "$VPY" app.py >/dev/null 2>&1 &)
  fi
  sleep 2
  exit 0
}

main() {
  echo "=================================================="
  echo "  인스타 캐러셀 설치를 시작합니다"
  echo "  화면에 허용을 묻는 창이 뜨면 [허용]을 눌러 주세요."
  echo "=================================================="
  unlock "$0"

  # 두 번 연달아 더블클릭해도 한 번만 설치
  if ! mkdir "$LOCK" 2>/dev/null; then
    local old
    old="$(cat "$LOCK/pid" 2>/dev/null)"
    if [ -n "$old" ] && kill -0 "$old" 2>/dev/null; then
      stop "이미 다른 창에서 설치하고 있습니다. 그 창이 끝날 때까지 기다려 주세요."
    fi
    rm -rf "$LOCK"
    mkdir "$LOCK" 2>/dev/null
  fi
  echo "$$" > "$LOCK/pid"
  trap cleanup EXIT
  trap 'exit 1' HUP INT TERM

  ls "$DESK" >/dev/null 2>&1 || stop "바탕화면을 열 수 없습니다." \
    "시스템 설정 > 개인정보 보호 및 보안 > 파일 및 폴더 > 터미널 에서 [데스크탑 폴더]를 켠 뒤" \
    "이 설치 파일을 다시 더블클릭해 주세요."
  WORK="$(mktemp -d "${TMPDIR:-/tmp}/carousel-work.XXXXXX")" || stop "임시 폴더를 만들 수 없습니다. 맥의 남은 저장 공간을 확인해 주세요."

  if [ -e "$APP" ] && [ ! -e "$MARK" ]; then
    if [ -x "$VPY" ]; then
      echo "이미 설치되어 있습니다. 확인하고 바로 켭니다..."
      packages_ok || install_packages || stop "프로그램에 필요한 파일을 받지 못했습니다." \
        "인터넷 연결을 확인하고 이 설치 파일을 다시 더블클릭해 주세요."
      finish "확인 완료!"
    fi
    stop "바탕화면에 「carousel-work」 폴더가 이미 있는데, 설치가 끝나지 않은 폴더입니다." \
      "안에 있는 자료를 지키기 위해 손대지 않았습니다." "" \
      "1) 바탕화면의 carousel-work 폴더 이름을 「carousel-work-예전」 으로 바꿔 주세요." \
      "2) 이 설치 파일을 다시 더블클릭해 주세요."
  fi

  echo ""
  echo "[1/3] 프로그램 받는 중..."
  ensure_git || stop "기본 도구 설치가 아직 끝나지 않았습니다." \
    "화면의 설치 창에서 [설치]를 눌러 끝까지 마친 뒤, 이 설치 파일을 다시 더블클릭해 주세요."
  if [ ! -e "$APP" ]; then
    local n got=""
    for n in 1 2 3; do
      rm -rf "$WORK/app"
      git clone "$REPO" "$WORK/app" && { got=1; break; }
      sleep 3
    done
    [ -n "$got" ] || stop "프로그램을 받지 못했습니다." "인터넷 연결을 확인하고 이 설치 파일을 다시 더블클릭해 주세요."
    : > "$WORK/app/.git/carousel_installing"
    mv "$WORK/app" "$APP" || stop "바탕화면에 폴더를 만들지 못했습니다. 맥의 남은 저장 공간을 확인해 주세요."
  fi

  echo ""
  echo "[2/3] 필요한 파일 설치 중... (몇 분 걸립니다. 이 창을 닫지 마세요)"
  if ! setup_python; then
    open "https://www.python.org/downloads/macos/" >/dev/null 2>&1
    stop "자동 준비가 안 되었습니다. 먼저 인터넷 연결을 확인하고 이 설치 파일을 다시 더블클릭해 주세요." "" \
      "그래도 안 되면, 방금 열린 인터넷 화면(파이썬 공식 사이트)에서" \
      "1) 맨 위의 「Latest Python 3」 를 누르고, 아래쪽 「macOS installer」 를 받아 설치합니다." \
      "2) 이 설치 파일을 다시 더블클릭합니다. (하던 곳부터 이어서 설치됩니다)"
  fi
  rm -f "$MARK"

  echo ""
  echo "[3/3] 바탕화면 아이콘 만드는 중..."
  finish "설치 완료!"
}

main "$@"
