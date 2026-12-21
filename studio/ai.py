"""AI 연동 — 클로드 코드 또는 코덱스(둘 다 구독 계정 CLI)로 글쓰기·판정을 맡긴다. 결과는 항상 JSON.

어느 쪽을 쓸지는 설정(data/설정.json 의 ai.engine · ai.model)에서 고른다. API 키는 쓰지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile


class AIError(RuntimeError):
    pass


ENGINES = {"claude": "클로드 코드", "codex": "코덱스"}
MODELS = {"claude": [("", "기본 (추천)"), ("opus", "Opus — 가장 똑똑함"), ("sonnet", "Sonnet — 빠름")],
          "codex": [("", "기본 (추천)")]}
_cfg = {"engine": "claude", "model": ""}


def configure(engine: str = "claude", model: str = "") -> None:
    """설정 화면에서 고른 AI 를 이후 모든 호출에 쓴다."""
    _cfg.update(engine=engine if engine in ENGINES else "claude", model=model or "")


def engine() -> str:
    return _cfg["engine"]


def _codex() -> str:
    exe = shutil.which("codex")
    if exe:
        return exe
    raise AIError("코덱스가 설치되어 있지 않아요.")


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
    model = model or _cfg["model"]
    if _cfg["engine"] == "codex":
        return _run_codex(full, images, timeout, model)
    return _run_claude(full, images, timeout, model)


def _run_codex(full: str, images: list[str] | None, timeout: int, model: str) -> str:
    """코덱스 CLI 를 한 번 불러 마지막 답을 돌려준다 (그림은 -i 로 직접 붙임)."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with tempfile.TemporaryDirectory() as cwd:
        out = os.path.join(cwd, "answer.txt")
        args = [_codex(), "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-o", out]
        if model:
            args += ["-m", model]
        for im in images or []:
            args += ["-i", im]
        args.append("-")
        try:
            p = subprocess.run(args, input=full, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout, cwd=cwd, creationflags=flags)
        except subprocess.TimeoutExpired as exc:
            raise AIError("AI 응답이 너무 오래 걸려요.") from exc
        if p.returncode != 0 or not os.path.isfile(out):
            msg = (p.stderr or p.stdout or "").strip()[-300:]
            if "usage limit" in msg.lower() or "rate limit" in msg.lower():
                raise AIError("구독 사용량 한도에 걸렸어요. 몇 시간 뒤 다시 하거나 «설정 → AI 연동»에서 클로드 코드로 바꿔 주세요.")
            raise AIError("AI 호출 실패: " + msg)
        with open(out, encoding="utf-8") as f:
            return f.read()


def _run_claude(full: str, images: list[str] | None, timeout: int, model: str) -> str:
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


def status(which: str = "") -> tuple[bool, str]:
    """고른 AI(또는 which)의 설치·로그인 상태."""
    which = which or _cfg["engine"]
    if which == "codex":
        try:
            exe = _codex()
        except AIError as exc:
            return False, str(exc)
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            p = subprocess.run([exe, "login", "status"], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=30, creationflags=flags)
        except (subprocess.TimeoutExpired, OSError):
            return False, "코덱스 상태를 읽지 못했어요."
        txt = (p.stdout + p.stderr).strip()
        return ("Logged in" in txt), ("코덱스 연결됨" if "Logged in" in txt else "코덱스가 설치돼 있지만 로그인이 안 돼 있어요.")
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


def open_login(which: str = "") -> None:
    """로그인 창(터미널)을 띄워 사용자가 직접 로그인하게 한다."""
    which = which or _cfg["engine"]
    exe = _codex() if which == "codex" else _exe()
    cmd = [exe, "login"] if which == "codex" else [exe, "auth", "login"]
    if os.name == "nt":
        subprocess.Popen(["cmd", "/c", "start", ENGINES[which] + " 로그인", "cmd", "/k"] + cmd)
    else:
        script = f'tell application "Terminal" to do script "\\"{exe}\\" {" ".join(cmd[1:])}"'
        subprocess.Popen(["osascript", "-e", script, "-e", 'tell application "Terminal" to activate'])
