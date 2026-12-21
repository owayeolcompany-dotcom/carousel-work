"""장면 사진: 볼케이노킷으로 크롬에서 영상을 열어 장면을 캡처 → 후보 모음 → AI 가 직접 보고 고르기.
뉴스에서 맞는 장면이 없으면 영화·드라마의 비슷한 장면에서 찾는다."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageStat

from . import render, ai, kit

NEWS = ("뉴스", "news", "ytn", "mbc", "kbs", "sbs", "jtbc", "연합뉴스", "채널a", "mbn", "tv조선")
CACHE = Path.home() / ".carousel_studio" / "capture_cache"
SHOTS = 16

CAPTURE_JS = r'''(async(vid,times)=>{const sl=ms=>new Promise(r=>setTimeout(r,ms));
const P=document.querySelector('#movie_player');if(!P)return {err:'유튜브 플레이어 없음'};if(P.mute){P.mute();P.setVolume(0)}
const t0=Date.now();
while(Date.now()-t0<120000){
 const v=P.querySelector('video');const ad=P.classList.contains('ad-showing');
 const sk=document.querySelector('.ytp-skip-ad-button,.ytp-ad-skip-button,.ytp-ad-skip-button-modern');if(sk)sk.click();
 const id=P.getVideoData&&P.getVideoData().video_id;
 if(P.mute)P.mute();
 if(id!==vid){P.loadVideoById(vid);await sl(2500);continue;}
 if(!ad&&v&&v.readyState>=2)break;
 if(v){v.muted=true;v.play().catch(()=>{})}
 await sl(1000);}
const v=P.querySelector('video');
if(P.classList.contains('ad-showing')||P.getVideoData().video_id!==vid)return {err:'광고가 끝나지 않았거나 다른 영상'};
if(P.setPlaybackQualityRange)P.setPlaybackQualityRange('hd1080','hd1080');
P.pauseVideo();const out=[];
for(const t of times){P.seekTo(t,true);
 await new Promise(r=>{const h=()=>{v.removeEventListener('seeked',h);r()};v.addEventListener('seeked',h);setTimeout(r,10000)});
 await sl(900);P.pauseVideo();
 const c=document.createElement('canvas');c.width=v.videoWidth;c.height=v.videoHeight;c.getContext('2d').drawImage(v,0,0);
 out.push(c.toDataURL('image/jpeg',0.92));}
return {id:P.getVideoData().video_id,w:v.videoWidth,h:v.videoHeight,dur:P.getDuration(),shots:out}})'''

# 사진 기준은 한 곳에만 둔다 — 고를 때와 최종 검사 때 같은 잣대 (서로 달라서 골랐다가 떨어지는 일 막기)
PHOTO_RULES = """- 글이 말하는 대상(사람·장소·물건·장면)이 사진만 봐도 알아볼 수 있게 보여야 한다(손가락·피부·물건 일부만 크게 찍힌 사진은 안 됨)
- 실제 사람 얼굴이 또렷이 정면으로 보여 그 사람이 이 일을 한 것처럼 보이면 안 된다(뒷모습·옆모습 멀리·손·가린 얼굴은 괜찮음)
- 방송 자막·자막띠·로고·서류 글씨가 화면을 크게 덮으면 안 된다. 단 글이 말하는 앱·문자·경고창이 휴대폰 화면에 보이는 것은 오히려 맞는 사진이다
- 흐리거나 어둡거나 검은 화면, 만화·애니메이션·그림 화면은 안 된다(실제로 찍은 장면만)"""

PICK = """인스타 캐러셀 한 장에 넣을 사진을 고른다. 그 장의 글과 사진 설명은 다음과 같다.
[글] {text}
[보여야 할 장면] {scene}

후보 모음 그림을 Read 로 직접 열어 보고, 아래 기준을 모두 지키는 번호 하나를 골라라.
{rules}
맞는 게 없으면 0.
JSON: {{"number":0,"why":"한 줄 이유"}}
"""


class FrameError(RuntimeError):
    pass


def is_news(row: dict) -> bool:
    a = (row.get("author") or "").lower()
    return any(k in a for k in NEWS)


def too_dark(im: Image.Image) -> bool:
    """어둡고 대비도 낮으면 무엇인지 알아볼 수 없는 사진 (실측: 알아볼 수 없던 사진 밝기 30·대비 27)."""
    st = ImageStat.Stat(im.convert("L"))
    return st.mean[0] < 45 and st.stddev[0] < 40


def sharp(im: Image.Image) -> float:
    g = im.convert("L").resize((320, 180))
    return ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).var[0]


MUTE_JS = r'''(()=>{const now=Date.now();
localStorage.setItem('yt-player-volume',JSON.stringify({data:JSON.stringify({volume:0,muted:true}),expiration:now+31536000000,creation:now}));
sessionStorage.setItem('yt-player-volume',JSON.stringify({data:JSON.stringify({volume:0,muted:true}),creation:now}));
return 'ok'})()'''


def silence(tab: "kit.Tab") -> None:
    """영상을 열기 전에 유튜브 음소거 설정을 먼저 켠다 (캡처 중 소리가 나지 않게)."""
    tab.go("https://www.youtube.com/robots.txt", 0)
    tab.run(MUTE_JS)


def capture(vid: str, duration: float, say) -> list[Path]:
    """크롬(볼케이노킷)에서 영상 장면을 고르게 캡처하고 위 로고·아래 자막 띠를 잘라 저장."""
    d = CACHE / vid
    done = d / "frames.json"
    if done.is_file():
        return [Path(p) for p in json.loads(done.read_text("utf-8")) if Path(p).is_file()]
    d.mkdir(parents=True, exist_ok=True)
    dur = max(30.0, float(duration or 120))
    times = [round(dur * (i + 0.5) / SHOTS, 1) for i in range(SHOTS)]
    say(f"크롬에서 영상 장면 캡처 중 ({vid}) · 소리 꺼짐")
    # 이 일만 하는 탭 하나에서 하고 끝나면 닫는다 (다음 영상 자동 재생으로 소리가 나지 않게)
    try:
        with kit.Tab() as tab:
            silence(tab)
            tab.go(f"https://www.youtube.com/watch?v={vid}", 2500)
            r = kit._post("/browser", {"op": "eval", "args": {"expr": CAPTURE_JS + f"({json.dumps(vid)},{json.dumps(times)})",
                                                              "timeout_ms": 280000, "tab_id": tab.id, "owner": "carousel"}}, timeout=320)
    except kit.KitError as exc:
        say(f"캡처 실패: {exc}")
        return []
    v = r.get("v") or {}
    if not r.get("ok") or v.get("err"):
        return []
    keep = []
    for i, data in enumerate(v.get("shots") or []):
        if not data.startswith("data:image/jpeg;base64,") or len(data) < 5000:
            continue  # 영상이 아직 안 그려진 순간(빈 캔버스 «data:,») 은 사진이 아니다
        im = Image.open(io.BytesIO(base64.b64decode(data.split(",", 1)[1]))).convert("RGB")
        w, h = im.size
        im = im.crop((0, int(h * 0.11), w, int(h * 0.78)))  # 위 방송 로고, 아래 자막·뉴스 띠 잘라내기
        if im.width < 1280 or sharp(im) < 150 or too_dark(im):  # 720p 미만 영상은 인스타 한 장에 늘리면 흐려진다
            continue
        p = d / f"f_{i:02d}.jpg"
        im.save(p, quality=92)
        keep.append(p)
    done.write_text(json.dumps([str(k) for k in keep]), "utf-8")
    return keep


def sheet(paths: list[Path], out: Path) -> Path:
    w, cols = 420, 4
    ims = [Image.open(p).convert("RGB") for p in paths]
    h = int(w * ims[0].height / ims[0].width)
    rows = (len(ims) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * w, rows * h), "black")
    dr = ImageDraw.Draw(canvas)
    from .render import font
    f = font(46)
    for i, im in enumerate(ims):
        x, y = (i % cols) * w, (i // cols) * h
        canvas.paste(im.resize((w, h)), (x, y))
        dr.rectangle([x, y, x + 74, y + 60], fill=(255, 214, 0))
        dr.text((x + 8, y + 4), str(i + 1), fill="black", font=f)
        dr.rectangle([x, y, x + w - 1, y + h - 1], outline="white", width=2)
    canvas.save(out, quality=88)
    return out


def digest(p: Path) -> str:
    return hashlib.sha1(Image.open(p).convert("L").resize((16, 16)).tobytes()).hexdigest()


def _candidates(query: str, news_only: bool, banned: set[str], used: set[str], say) -> list[tuple[Path, str]]:
    say(f"영상 찾는 중: {query}")
    rows = kit.youtube_search(query, 20)
    rows = [r for r in rows if 40 <= (r.get("duration") or 0) <= 3600 and (not news_only or is_news(r))]
    out = []
    for r in rows[:3]:
        vid = r["url"].rsplit("=", 1)[-1]
        if vid in banned:
            continue
        avoid = render.style().get("face_big") == "avoid"
        for f in capture(vid, r.get("duration") or 0, say):
            if avoid and render.big_face(Image.open(f)):
                continue                      # 글과 상관없는 사람 얼굴이 크게 나온 장면은 고르지 않는다
            if digest(f) not in used:
                out.append((f, r["url"]))
        if len(out) >= 20:
            break
    return out[:20]


def pick_for(text: str, scene: str, search: str, work: Path, used: set[str], banned: set[str], say) -> tuple[Path, str, str]:
    """한 장에 맞는 사진 하나. 뉴스 → 영화·드라마 장면 순서로 찾는다. (사진, 출처, 이유)"""
    for query, news_only in ((search + " 뉴스", True), (search + " 영화 장면", False), (search + " 드라마 장면", False)):
        cands = _candidates(query, news_only, banned, used, say)
        if not cands:
            continue
        sh = sheet([c[0] for c in cands], work / f"후보_{hashlib.md5((text + query).encode()).hexdigest()[:8]}.jpg")
        say("후보 사진을 직접 보고 고르는 중")
        r = ai.ask_json(PICK.format(text=text, scene=scene, rules=PHOTO_RULES), [str(sh)], timeout=300)
        n = int(r.get("number") or 0)
        if 1 <= n <= len(cands):
            path, url = cands[n - 1]
            used.add(digest(path))
            return path, url, str(r.get("why", ""))
    raise FrameError(f"«{scene}» 에 맞는 장면을 뉴스·영화·드라마에서 못 찾았어요.")
