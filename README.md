# 인스타 오토 스튜디오 (캐러셀 작업)

유튜브 링크나 주제를 넣으면 인스타그램 캐러셀 이미지(1080×1350)를 자동으로 만들어 주는 프로그램입니다.  
Windows와 macOS(Apple Silicon / Intel) 모두 지원합니다.

---

## 0. 가장 쉬운 설치 (처음설치 파일 한 번 더블클릭)

- **Windows**: [처음설치_윈도우.bat 받기](https://github.com/owayeolcompany-dotcom/carousel-work/raw/main/설치파일/윈도우/처음설치_윈도우.bat)
- **Mac**: [처음설치_맥.command 받기](https://github.com/owayeolcompany-dotcom/carousel-work/raw/main/설치파일/맥/처음설치_맥.command)

받은 파일을 더블클릭하면 바탕화면에 `carousel-work` 폴더와 **인스타 캐러셀** 아이콘이 생깁니다.  
(Mac에서 받은 파일이 안 열리면 터미널에서 `chmod +x ~/Downloads/처음설치_맥.command` 후 우클릭 → 열기)

---

## 1. 사전 준비 (최초 1회)

1. **Python 3.10 이상** 설치
   - Windows: [python.org](https://www.python.org/downloads/) 에서 설치 (설치 시 **Add Python to PATH** 체크)
   - Mac: [python.org](https://www.python.org/downloads/) 또는 `brew install python`
2. **Git** 설치
   - Windows: [git-scm.com](https://git-scm.com/download/win)
   - Mac: 터미널에서 `xcode-select --install` 또는 `brew install git`
3. **Claude Code CLI** 설치 및 로그인 (`claude` 명령어가 동작해야 합니다)

---

## 2. 처음 내려받기 (`git clone`)

터미널(Windows는 PowerShell 또는 CMD, Mac은 터미널)에서 원하는 폴더로 이동한 뒤 아래 명령을 실행하세요.

```bash
git clone https://github.com/owayeolcompany-dotcom/carousel-work.git
cd carousel-work
```

패키지 설치:
- **Windows**: `python -m pip install -r requirements.txt`
- **Mac**: `python3 -m pip install -r requirements.txt`

---

## 3. 업데이트 및 실행 (더블클릭)

### Windows → `윈도우` 폴더
- **업데이트**: `윈도우/업데이트_윈도우.bat` 더블클릭 (최신 코드 받기 + 패키지 갱신)
- **실행**: `윈도우/실행_윈도우.bat` 더블클릭

### macOS (맥) → `맥` 폴더
- **업데이트**: `맥/업데이트_맥.command` 더블클릭
- **실행**: `맥/실행_맥.command` 더블클릭

> **Mac 처음 실행 시 "확인되지 않은 개발자" 경고가 뜨면:**  
> 파일 우클릭 → **열기** 를 한 번 눌러 실행하거나, 터미널에서 `chmod +x 맥/*.command` 후 실행하세요.
