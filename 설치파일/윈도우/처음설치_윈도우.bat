@echo off
chcp 65001 >nul
cd /d "%USERPROFILE%\Desktop"
where git >nul 2>nul || (echo Git 을 먼저 설치해 주세요: https://git-scm.com & pause & exit /b 1)
where python >nul 2>nul || (echo Python 을 먼저 설치해 주세요: https://www.python.org  설치 때 Add Python to PATH 체크 & pause & exit /b 1)
if exist carousel-work (echo 바탕화면에 carousel-work 폴더가 이미 있습니다. 지우거나 이름을 바꾼 뒤 다시 실행하세요. & pause & exit /b 1)
echo [1/3] 프로그램 받는 중...
git clone https://github.com/owayeolcompany-dotcom/carousel-work.git || (pause & exit /b 1)
echo [2/3] 필요한 패키지 설치 중...
python -m pip install -r carousel-work\requirements.txt || (pause & exit /b 1)
echo [3/3] 바탕화면 아이콘 만드는 중...
set "CW=%CD%\carousel-work"
powershell -NoProfile -Command "$d=[Environment]::GetFolderPath('Desktop'); $pw=(Get-Command python).Source -replace 'python.exe$','pythonw.exe'; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($d+'\인스타 캐러셀.lnk'); $s.TargetPath=$pw; $s.Arguments='app.py'; $s.WorkingDirectory=$env:CW; $s.IconLocation=$env:CW+'\아이콘\insta.ico,0'; $s.Save()"
echo.
echo 설치 완료! 바탕화면의 «인스타 캐러셀» 아이콘을 누르면 프로그램이 켜집니다.
pause
