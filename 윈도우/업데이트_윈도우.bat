@echo off
chcp 65001 >nul
cd /d "%~dp0.."

echo [1/2] 최신 코드 받는 중...
where git >nul 2>nul
if errorlevel 1 (
  echo Git 이 설치되어 있지 않습니다. https://git-scm.com 에서 설치해 주세요.
  pause
  exit /b 1
)
git pull --ff-only origin main
if errorlevel 1 (
  echo 업데이트 중 오류가 발생했습니다.
  pause
  exit /b 1
)

echo [2/2] 필요한 패키지 확인 및 갱신 중...
where python >nul 2>nul
if errorlevel 1 (
  echo Python 이 설치되어 있지 않습니다. https://www.python.org 에서 설치해 주세요.
  pause
  exit /b 1
)
python -m pip install --upgrade -r requirements.txt
if errorlevel 1 (
  echo 패키지 설치 중 오류가 발생했습니다.
  pause
  exit /b 1
)

echo.
echo 업데이트가 완료되었습니다! 이제 윈도우 폴더의 실행_윈도우.bat 을 실행하세요.
pause
