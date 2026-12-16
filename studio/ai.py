"""클로드 코드 CLI(구독)로 글쓰기·판정을 맡긴다. 결과는 항상 JSON."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile


class AIError(RuntimeError):
    pass


def _exe() -> str:
    exe = shutil.which("claude")
    if exe and os.path.exists(exe):
        return exe
    candidates = [
        "~/.local/bin/claude.exe" if os.name == "nt" else "~/.local/bin/claude",
        "/opt/homebrew/bin/claude",
        "/usr/local/bin/claude",
    ]
    for c in candidates:
        p = os.path.expanduser(c)
        if os.path.exists(p):
            return p
    raise AIError("클로드 코드가 설치되어 있지 않아요.")


def _extract_json(text: str):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    for opener, closer in (("{", "}"), ("[", "]")):
        a, b = text.find(opener), text.rfind(closer)
        if a != -1 and b > a:
            try:
                return json.loads(text[a:b + 1])
            except json.JSONDecodeError:
                continue
    raise AIError("AI 답을 읽지 못했어요: " + text[:300])


def _run(full: str, images: list[str] | None, timeout: int, model: str) -> str:
    """클로드 코드 CLI 를 한 번 불러 답 글을 돌려준다."""
    args = [_exe(), "-p", "--output-format", "json"]
    if model:
        args += ["--model", model]
    if images:
        full += "\n\n아래 그림 파일을 Read 도구로 하나씩 직접 열어 보고 판단하세요:\n" + "\n".join(images)
        args += ["--allowedTools", "Read"]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with tempfile.TemporaryDirectory() as cwd:
        try:
            p = subprocess.run(args, input=full, capture_output=True, text=True, encoding="utf-8",
                               timeout=timeout, cwd=cwd, creationflags=flags)
        except subprocess.TimeoutExpired as exc:
            raise AIError("AI 응답이 너무 오래 걸려요.") from exc
    if p.returncode != 0:
        try:
            err = json.loads(p.stdout)
            msg = err.get("result") or err.get("api_error") or p.stderr or p.stdout
        except json.JSONDecodeError:
            msg = p.stderr or p.stdout
        raise AIError("AI 호출 실패: " + str(msg)[:300])
    try:
        outer = json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        raise AIError("AI 출력 형식 오류: " + p.stdout[:300]) from exc
    if outer.get("is_error"):
        raise AIError("AI 오류: " + str(outer.get("result"))[:300])
    return str(outer.get("result", ""))


def ask_json(prompt: str, images: list[str] | None = None, timeout: int = 600, model: str = "") -> dict | list:
    """prompt 를 보내고 JSON 을 돌려받는다. images 가 있으면 그 파일을 직접 열어 보게 한다."""
    return _extract_json(_run(prompt + "\n\n답은 설명 없이 JSON 하나만 출력하세요.", images, timeout, model))


def ask_text(prompt: str, timeout: int = 600, model: str = "") -> str:
    """JSON 이 아닌 긴 글(예: SVG 그림 코드)을 그대로 돌려받는다."""
    return _run(prompt, None, timeout, model)


def status() -> tuple[bool, str]:
    """클로드 코드 설치·로그인 상태."""
    try:
        exe = _exe()
    except AIError as exc:
        return False, str(exc)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        p = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, encoding="utf-8",
                           timeout=30, creationflags=flags)
        info = json.loads(p.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return False, "클로드 상태를 읽지 못했어요. 클로드 코드를 최신으로 업데이트해 주세요."
    if not info.get("loggedIn"):
        return False, "클로드 코드가 설치돼 있지만 로그인이 안 돼 있어요."
    who = info.get("email") or info.get("authMethod") or ""
    return True, f"클로드 연결됨 ({who})" if who else "클로드 연결됨"


def open_login() -> None:
    """로그인 창(터미널)을 띄워 사용자가 직접 로그인하게 한다."""
    exe = _exe()
    if os.name == "nt":
        subprocess.Popen(["cmd", "/c", "start", "클로드 로그인", "cmd", "/k", exe, "auth", "login"])
    else:
        script = f'tell application "Terminal" to do script "\\"{exe}\\" auth login"'
        subprocess.Popen(["osascript", "-e", script, "-e", 'tell application "Terminal" to activate'])
