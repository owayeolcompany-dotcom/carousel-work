@echo off
chcp 65001 >nul
cd /d "%~dp0.."

where python >nul 2>nul
if errorlevel 1 (
  echo Python 이 설치되어 있지 않습니다. https://www.python.org 에서 설치해 주세요.
  pause
  exit /b 1
)

python app.py
if errorlevel 1 (
  echo.
  echo 실행 중 오류가 발생했습니다. 먼저 윈도우 폴더의 업데이트_윈도우.bat 을 실행해 보세요.
  pause
  exit /b 1
)
