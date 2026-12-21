"""한국어 글자 인식 (윈도우 내장 OCR) — 폰 업로드에서 화면 구조를 못 읽을 때(영상이 움직이는 화면 등) 폰 화면 사진의 글자를 읽는다.

설치는 윈도우 «한국어 OCR 언어 기능»(관리자 권한 PowerShell)을 한 번 넣으면 된다. 확인·읽기는 관리자 권한이 필요 없다.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
CAPABILITY = "Language.OCR~~~ko-KR~0.0.1.0"

_PRE = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
"""

_STATUS = _PRE + r"""
([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }) -join ','
"""

_READ = _PRE + r"""
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, $type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $null = $t.Wait(-1); $t.Result }
$eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language 'ko'))
if (-not $eng) { Write-Output 'NO_KO'; exit 2 }
$file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:OCR_PATH)) ([Windows.Storage.StorageFile])
$stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$dec = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bmp = Wait-Op ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$res = Wait-Op ($eng.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
$rows = @()
foreach ($l in $res.Lines) {
  $b = $l.Words | ForEach-Object { $_.BoundingRect }
  $x1 = ($b | Measure-Object -Property X -Minimum).Minimum
  $y1 = ($b | Measure-Object -Property Y -Minimum).Minimum
  $x2 = ($b | ForEach-Object { $_.X + $_.Width } | Measure-Object -Maximum).Maximum
  $y2 = ($b | ForEach-Object { $_.Y + $_.Height } | Measure-Object -Maximum).Maximum
  $rows += [pscustomobject]@{ t = $l.Text; b = @([int]$x1, [int]$y1, [int]$x2, [int]$y2) }
}
ConvertTo-Json -InputObject @($rows) -Compress -Depth 4
"""


class OcrError(RuntimeError):
    pass


def _ps(script: str, env: dict | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    if os.name != "nt":
        raise OcrError("한국어 글자 인식은 윈도우에서만 써요.")
    return subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=_FLAGS, env=dict(os.environ, **(env or {})))


def installed() -> bool:
    try:
        p = _ps(_STATUS, timeout=40)
    except (OcrError, subprocess.TimeoutExpired, OSError):
        return False
    return any(t.lower().startswith("ko") for t in p.stdout.strip().split(","))


def install() -> None:
    """관리자 권한 창(사용자 계정 컨트롤)을 띄워 한국어 OCR 기능을 설치한다. 끝날 때까지 기다린다."""
    cmd = f"Add-WindowsCapability -Online -Name '{CAPABILITY}'"
    outer = ("Start-Process powershell.exe -Verb RunAs -Wait -ArgumentList "
             f"'-NoProfile -ExecutionPolicy Bypass -Command \"{cmd}\"'")
    p = _ps(outer, timeout=1800)
    if p.returncode != 0:
        raise OcrError("설치 창을 열지 못했어요 (관리자 권한 창에서 «예»를 눌러야 해요): " + (p.stderr or "").strip()[-200:])
    if not installed():
        raise OcrError("설치가 끝나지 않았어요. 인터넷을 확인하고 다시 눌러 주세요.")


def read(png: Path) -> list[tuple[str, tuple[int, int, int, int]]]:
    """그림 속 글자 줄과 그 위치 [(글, (x1, y1, x2, y2))]."""
    p = _ps(_READ, env={"OCR_PATH": str(Path(png).resolve())}, timeout=60)
    out = p.stdout.strip()
    if out == "NO_KO" or p.returncode == 2:
        raise OcrError("한국어 글자 인식이 설치돼 있지 않아요. «설정 → 필요한 도구»에서 설치해 주세요.")
    if p.returncode != 0 or not out:
        raise OcrError("글자를 읽지 못했어요: " + (p.stderr or "").strip()[-200:])
    rows = json.loads(out)
    return [(r["t"], tuple(r["b"])) for r in rows if r.get("t")]
