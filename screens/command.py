"""💬 명령하기 — 하고 싶은 것을 말로 적으면 AI가 알아듣고 이미 있는 설정·기능으로 대신 해 준다 (설명서 13장).

AI 에게는 «쓸 수 있는 명령» 목록만 주고, 실제로 바꾸고 실행하는 것은 이 프로그램이 한다.
"""
from __future__ import annotations

import json
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

from studio import ai, render

from .common import G, button, card, clear, col, label, note, page, row, save_settings

EXAMPLES = ["쿠키작업을 아침 9시 15분부터 밤 10시까지만 돌려 줘", "캐러셀 2편 만들어 줘", "소재를 동물 감동 사연으로 바꿔 줘",
            "표지 제목에 숫자를 넣어 줘", "지금 설정 알려 줘", "폰 연결은 어떻게 해?"]

TOOLS = """- cookie_hours {"start":"HH:MM","end":"HH:MM"} — 쿠키작업 하루 시작·끝 시각
- cookie_runs {"min":2,"max":4} — 쿠키작업 하루에 몇 번 (1~10)
- cookie_minutes {"min":18,"max":32} — 쿠키작업 한 번에 몇 분 (3~120)
- cookie_parallel {"n":3} — 쿠키작업 동시에 돌릴 폰 수 (1~10)
- cookie_fixed {"times":["09:15","21:30"]} — 쿠키작업을 정한 시각마다 (비우면 무작위 시각으로)
- cookie_start {"now":false} — 쿠키작업 시작 (now=true 면 첫 회차를 지금 바로)
- cookie_stop {} — 쿠키작업 멈춤
- cookie_test {"phone":"폰 별명","minutes":2} — 쿠키작업 짧은 시험 (1~60분, 말 안 하면 2)
- make {"count":2} — 캐러셀 만들기 시작 (1~20편, 지금 자동제작 설정으로)
- slides {"n":10} — 장수 (썸네일 포함 5~10)
- hook {"mode":"hide|summary"} — 첫 장 어그로 (숨기기/요약)
- find_mode {"mode":"youtube|issue"} — 소재를 찾는 곳 (유튜브에서 터진 영상 / 요즘 이슈 + 커뮤니티)
- criterion {"text":"동물 감동 실화"} — 소재 기준
- conditions {"min_views_man":100,"months":36,"max_sec":180,"korean_only":false,"kind":"both|story|info","tags":"감동실화, 미담","exclude":"광고, 협찬"} — 찾아올 영상 조건 (필요한 칸만)
- issue {"field":"연예","custom":""} — 이슈 분야 · 직접 정한 이슈
- design {"design":"card|soak|box|poster|lines|panel|band|frame|outline|center","font":"글꼴 이름","accent":"#RRGGBB","bg":"#RRGGBB 또는 빈칸","stroke":"none|thin|thick","channel":"표지 채널 이름","swipe":"넘겨보기 문구"} — 디자인 (필요한 칸만)
- face {"big":"avoid|ok","hide":"none|mosaic|blur"} — 얼굴 큰 장면 · 얼굴 가리기 (필요한 칸만)
- music {"on":true} — 폰 업로드 인기 음원 넣기
- rest {"min":2,"max":7} — 폰 업로드 편 사이 쉬는 시간(분)
- phone_upload {"phones":["폰 별명"],"per":2} — 폰 업로드 시작 (진짜로 올리기 전에 확인 창이 한 번 더 물음)
- add_rule {"text":"표지 제목에 숫자를 넣어 줘"} — 캐러셀 만들 때 지킬 «내 지시»에 저장
- goto {"screen":"home|make|auto|cookie|phone_up|pc_up|sched|phone|command|settings|oneclick"} — 그 화면 보여 주기"""

HELP = """[사용법 요약]
- 캐러셀 만들기: 링크(유튜브·기사·커뮤니티 글)를 넣거나 비워 두고 «만들기 시작». 디자인 10가지·글꼴·강조색·얼굴 가리기는 그 화면 오른쪽.
- 자동제작: 소재를 찾는 곳(유튜브에서 터진 영상 / 요즘 이슈 + 커뮤니티 7곳), 소재 기준, 영상 조건(조회수·기간·길이), 장수·어그로, 저장한 주제.
- 쿠키작업: 등록한 폰으로 하루 여러 번 릴스를 보고 가끔 좋아요. 먼저 «▶ 시험»(누르면 2·5·10·15분·직접 입력). 맨 위 «무엇을 볼까요?»에서 카테고리 고르기.
- 폰 연결: 폰 «설정 → 휴대전화 정보 → 소프트웨어 정보 → 빌드번호» 7번 → 개발자 옵션 → USB 디버깅 켜기 → USB 선 연결 → «이 컴퓨터에서 항상 허용» → «연결된 폰 찾기» → «한글 입력 앱 설치» → «등록하기»(별명·잠금 PIN). 무선은 QR 또는 6자리 코드.
- 폰 업로드: 올릴 폰 체크 → 폰 한 대에 몇 편 → 처음엔 시험 모드로 «올리기 시작».
- PC 업로드: 계정 추가 → 연결 열쇠 넣기 → 계정 체크 → 올리기 시작 (음원 없음).
- 원클릭: 준비 점검 6줄이 전부 초록이면 «원클릭 시작» — 찾기·만들기·폰 올리기까지.
- 자동 시작: 작업마다 시각·요일을 정하면 그 시각에 알아서 시작 (프로그램이 켜져 있는 동안만)."""

PROMPT = """너는 «인스타 오토 스튜디오» 프로그램 안의 비서다. 사용자의 말을 알아듣고, 아래 [쓸 수 있는 명령]만 골라 대신 해 준다.
규칙:
- 없는 기능을 새로 만들기, 화면 모양 바꾸기는 하지 않는다 → «이 프로그램에 없는 기능이라 할 수 없어요. 새 기능은 프로그램을 만든 사람에게 요청해 주세요.»
- 폰 등록·삭제와 AI 연동은 명령으로 하지 않는다 → «폰 연결»·«설정» 화면에서 직접 하라고 안내. 원클릭도 명령으로 시작하지 않는다(원클릭 화면에서 준비 점검을 보고 직접).
- 캐러셀 글·사진·소재에 대한 취향(예: 표지 제목에 숫자를 넣어 줘, 동물 이야기는 빼 줘)은 add_rule 로 저장한다.
- 고정 양식(글 2줄 · 한 줄 16자 · «~함»으로 끝나는 말투)은 바꾸지 않는다.
- 말이 애매하면 actions 를 비우고 되묻는다. 설정·사용법 질문은 reply 로 쉽게 답하고 맞는 화면을 goto 로 보여 준다.
- reply 는 쉬운 한국어 한두 문장.

[지금 설정]
{state}

{help}

[쓸 수 있는 명령]
{tools}

[앞선 대화]
{history}

[사용자] {msg}

JSON: {{"reply":"","actions":[{{"name":"","args":{{}}}}]}}"""

SCREENS = {"home": "홈", "make": "캐러셀 만들기", "auto": "자동제작", "cookie": "쿠키작업", "phone_up": "폰 업로드",
           "pc_up": "PC 업로드", "sched": "자동 시작", "phone": "폰 연결", "command": "명령하기", "settings": "설정", "oneclick": "원클릭"}


def _hm(t: str) -> str:
    m = re.match(r"\s*(\d{1,2})(?::(\d{2}))?", str(t))
    if not m or int(m.group(1)) > 23:
        raise ValueError(f"시각 «{t}» 을(를) 못 알아들었어요")
    return f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"


class CommandMixin:
    def rules(self) -> list[str]:
        return self.s.setdefault("rules", [])

    def build_command(self):
        self.cm_hist: list[tuple[str, str]] = []
        self.cm_area = QVBoxLayout()
        self.cm_area.setSpacing(10)
        self.cm_area.addStretch(1)
        area_w = QWidget()
        area_w.setObjectName("plain")
        area_w.setLayout(self.cm_area)
        self.cm_scroll = QScrollArea()
        self.cm_scroll.setWidgetResizable(True)
        self.cm_scroll.setMinimumHeight(420)
        self.cm_scroll.setWidget(area_w)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        ex = QWidget()
        ex.setObjectName("plain")
        exv = QVBoxLayout(ex)
        exv.setContentsMargins(0, 0, 0, 0)
        for i in range(0, len(EXAMPLES), 3):
            r = QHBoxLayout()
            for t in EXAMPLES[i:i + 3]:
                b = QPushButton(t)
                b.setObjectName("chip")
                b.clicked.connect(lambda _=False, t=t: self.cm_in.setPlainText(t))
                r.addWidget(b)
            r.addStretch(1)
            exv.addLayout(r)
        self.cm_in = _Input(self.cm_send)
        self.cm_in.setPlaceholderText("예: 쿠키작업을 아침 9시 15분부터 밤 10시까지만 돌려 줘")
        self.cm_in.setFixedHeight(80)
        self.cm_btn = button("보내기", self.cm_send, "big")
        chat = card(label("💬 명령하기", "h2"), self.cm_scroll, ex, row(self.cm_in, self.cm_btn),
                    label("Enter = 보내기 · Shift+Enter = 줄 바꿈 · 명령 한 번마다 구독 사용량을 조금 써요.", "small"))
        self.cm_rules = QVBoxLayout()
        self.cm_rule_in = QLineEdit()
        self.cm_rule_in.setPlaceholderText("예: 표지 제목에 숫자를 넣어 줘")
        self.cm_rule_in.returnPressed.connect(self.cm_add_rule)
        rules = card(label("캐러셀 만들 때 지킬 내 지시", "h2"),
                     label("여기 있는 것은 캐러셀을 만들 때마다 AI가 반영해요. 명령으로 말해도 되고, 아래 칸에 직접 적어도 돼요.", "small"),
                     col(self.cm_rules), row(self.cm_rule_in, button("추가", self.cm_add_rule)),
                     note("고정된 양식(글 2줄 · 한 줄 16자 · «~함»으로 끝나는 말투)은 지시로 바뀌지 않아요. "
                          "디자인·색·글꼴은 «캐러셀 만들기»에서 고르거나 말로 바꿀 수 있어요.", "warn"))
        can = card(label("되는 것 · 안 되는 것", "h2"),
                   label("✅ <b>설정 바꾸기</b> — 쿠키작업 시각·하루 횟수·회차별 시각·한 번 길이·폰 수, 캐러셀 장수·소재·어그로 방식·강조색, 음원, 편 사이 쉬는 시간<br>"
                         "✅ <b>기능 실행</b> — 캐러셀 만들기, 쿠키작업 시작(지금 바로 포함)·멈춤·짧은 시험, 폰 업로드<br>"
                         "✅ <b>궁금한 것 묻기</b> — 지금 설정, 사용법(맞는 화면을 열어 줘요)<br>"
                         "🚫 없는 기능을 새로 만들기, 화면 모양 바꾸기 — 프로그램을 만든 사람에게 요청해 주세요<br>"
                         "🚫 폰 등록·삭제, AI 연동 — «폰 연결»·«설정» 화면에서 직접 해 주세요"))
        cols = QHBoxLayout()
        cols.setSpacing(16)
        cols.addWidget(chat, 3)
        cols.addWidget(col(rules, can, spacing=16), 2)
        self.cm_draw_rules()
        return page(label("💬 명령하기 — 말로 시키기", "h1"),
                    label("하고 싶은 것을 말로 적으면 AI가 알아듣고 대신 해 줘요. 설정을 찾아다니지 않아도 돼요.", "sub"), cols)

    # ---------- 내 지시 ----------
    def cm_draw_rules(self):
        clear(self.cm_rules)
        if not self.rules():
            self.cm_rules.addWidget(label("아직 저장한 지시가 없어요.", "small"))
        for i, r in enumerate(self.rules()):
            h = QHBoxLayout()
            h.addWidget(label(f"<b>{i + 1}</b>  {r}"), 1)
            d = button("지우기", lambda i=i: self.cm_del_rule(i))
            d.setObjectName("danger")
            h.addWidget(d)
            w = QWidget()
            w.setObjectName("plain")
            w.setLayout(h)
            self.cm_rules.addWidget(w)

    def cm_add_rule(self, text: str | None = None):
        t = (text if text is not None else self.cm_rule_in.text()).strip()
        if not t:
            return
        if t not in self.rules():
            self.rules().append(t)
            save_settings(self.s)
        self.cm_rule_in.clear()
        self.cm_draw_rules()

    def cm_del_rule(self, i: int):
        self.rules().pop(i)
        save_settings(self.s)
        self.cm_draw_rules()

    # ---------- 대화 ----------
    def cm_bubble(self, text: str, me: bool, chips: list | None = None):
        f = QFrame()
        f.setStyleSheet(f"QFrame{{background:{G if me else '#F1F2F6'};border-radius:16px;}} QLabel{{background:transparent;color:{'white' if me else '#1F2330'};}}")
        v = QVBoxLayout(f)
        v.setContentsMargins(14, 10, 14, 10)
        v.addWidget(label(text))
        for ok, txt, screen in chips or []:
            c = QFrame()
            c.setStyleSheet(f"QFrame{{background:{'#ECFDF3' if ok else '#FFFBEB'};border-left:4px solid {'#16A34A' if ok else '#F59E0B'};border-radius:8px;}}")
            h = QHBoxLayout(c)
            h.addWidget(label(("✅ " if ok else "⚠️ ") + txt), 1)
            if screen:
                b = button("보러 가기 →", lambda s=screen: self.nav_to(s))
                b.setObjectName("link")
                h.addWidget(b)
            v.addWidget(c)
        h = QHBoxLayout()
        if me:
            h.addStretch(1)
        h.addWidget(f, 4)
        if not me:
            h.addStretch(1)
        w = QWidget()
        w.setObjectName("plain")
        w.setLayout(h)
        self.cm_area.insertWidget(self.cm_area.count() - 1, w)
        self.cm_scroll.verticalScrollBar().setValue(self.cm_scroll.verticalScrollBar().maximum() + 999)

    def cm_state(self) -> str:
        c, a, st, u = self.ck_cfg(), self.auto_cfg(), self.style_cfg(), self.up_cfg()
        phones = [self.phone_name(s) for s in self.s.get("phones", {})]
        return json.dumps({
            "쿠키작업": {"방식": c["mode"], "시작": c["start"], "끝": c["end"], "하루 횟수": c["per_day"], "한 번 분": c["minutes"],
                       "동시 폰 수": c["parallel"], "정한 시각": c["fixed"], "돌아가는 중": bool(self.s.get("cookie_auto"))},
            "자동제작": {"찾는 곳": a["mode"], "소재 기준": a["criterion"], "조회수(만)": a["min_views"], "개월": a["months"],
                     "최대 초": a["max_sec"], "장수": a["slides"], "어그로": a["hook"], "이슈 분야": a["field"]},
            "디자인": {"틀": render.DESIGNS.get(st["design"]), "강조색": st["accent"], "얼굴 큰 장면": st["face_big"], "얼굴 가리기": st["face_hide"]},
            "폰 업로드": {"음원": u["music"], "쉬는 시간(분)": u["rest"], "시험 모드": u["test"]},
            "등록한 폰": phones, "내 지시": self.rules()}, ensure_ascii=False)

    def cm_send(self):
        msg = self.cm_in.toPlainText().strip()
        if not msg or getattr(self, "cm_busy", False):
            return
        self.cm_in.clear()
        self.cm_bubble(msg, True)
        self.cm_busy = True
        self.cm_btn.setEnabled(False)
        self.cm_btn.setText("생각하는 중…")
        hist = "\n".join(f"[{'사용자' if me else '비서'}] {t}" for me, t in self.cm_hist[-6:]) or "(없음)"
        prompt = PROMPT.format(state=self.cm_state(), help=HELP, tools=TOOLS, history=hist, msg=msg)
        self.cm_hist.append((True, msg))
        self.run_bg(lambda say: ai.ask_json(prompt, timeout=300), self.cm_got, lambda m: None)

    def cm_got(self, d):
        self.cm_busy = False
        self.cm_btn.setEnabled(True)
        self.cm_btn.setText("보내기")
        if not isinstance(d, dict):
            self.cm_bubble("AI가 답하지 못했어요. 잠시 뒤 다시 보내 주세요. («설정 → AI 연동»을 확인해 주세요)", False)
            return
        chips = []
        for a in d.get("actions") or []:
            try:
                chips.append(self.cm_do(str(a.get("name", "")), a.get("args") or {}))
            except (ValueError, KeyError, TypeError) as exc:
                chips.append((False, f"«{a.get('name')}» 을(를) 하지 못했어요: {exc}", ""))
        reply = str(d.get("reply") or "")
        self.cm_hist.append((False, reply))
        self.cm_bubble(reply, False, chips)

    # ---------- 명령 실행 ----------
    def cm_do(self, name: str, a: dict) -> tuple[bool, str, str]:
        c = self.ck_cfg()
        if name == "cookie_hours":
            c["start"], c["end"] = _hm(a["start"]), _hm(a["end"])
            self.ck_changed()
            return True, f"쿠키작업 시각을 {c['start']} ~ {c['end']} 로 바꿨어요", "cookie"
        if name == "cookie_runs":
            lo, hi = sorted((max(1, min(10, int(a["min"]))), max(1, min(10, int(a["max"])))))
            c["per_day"] = [lo, hi]
            self.ck_changed()
            return True, f"쿠키작업을 하루 {lo}~{hi}번으로 바꿨어요", "cookie"
        if name == "cookie_minutes":
            lo, hi = sorted((max(3, min(120, int(a["min"]))), max(3, min(120, int(a["max"])))))
            c["minutes"] = [lo, hi]
            self.ck_changed()
            return True, f"쿠키작업 한 번 길이를 {lo}~{hi}분으로 바꿨어요", "cookie"
        if name == "cookie_parallel":
            c["parallel"] = max(1, min(10, int(a["n"])))
            self.ck_changed()
            return True, f"쿠키작업 동시에 돌릴 폰 수를 {c['parallel']}대로 바꿨어요", "cookie"
        if name == "cookie_fixed":
            times = sorted({_hm(t) for t in a.get("times") or []})[:10]
            c["mode"], c["fixed"] = ("fixed", times) if times else ("random", c["fixed"])
            self.ck_changed()
            return True, ("쿠키작업을 정한 시각 " + ", ".join(times) + " 에 돌게 했어요") if times else "쿠키작업을 무작위 시각으로 바꿨어요", "cookie"
        if name == "cookie_start":
            ok, why = self.ck_start(now=bool(a.get("now")))
            return ok, ("쿠키작업을 시작했어요" + (" (첫 회차는 지금 바로)" if a.get("now") else "")) if ok else why, "cookie"
        if name == "cookie_stop":
            self.ck_stop_all()
            return True, "쿠키작업을 멈췄어요", "cookie"
        if name == "cookie_test":
            s = self.phone_by_name(a.get("phone", ""))
            if not s:
                return False, f"«{a.get('phone')}» 이라는 폰을 못 찾았어요", "phone"
            n = max(1, min(60, int(a.get("minutes") or 2)))
            ok, why = self.cookie_test(s, n, quiet=True)
            return ok, why, "cookie"
        if name == "make":
            n = max(1, min(20, int(a.get("count") or 1)))
            ok, why = self.make_auto(n, "", show=False)
            return ok, f"캐러셀 {n}편 만들기를 시작했어요" if ok else why, "make"
        au = self.auto_cfg()
        if name == "slides":
            au["slides"] = max(5, min(10, int(a["n"])))
            self.au_changed()
            return True, f"장수를 {au['slides']}장(썸네일 포함)으로 바꿨어요", "auto"
        if name == "hook":
            au["hook"] = "summary" if a.get("mode") == "summary" else "hide"
            self.au_changed()
            return True, "첫 장 어그로를 «" + ("요약" if au["hook"] == "summary" else "숨기기") + "»로 바꿨어요", "auto"
        if name == "find_mode":
            au["mode"] = "issue" if a.get("mode") == "issue" else "youtube"
            self.au_changed()
            return True, "소재를 찾는 곳을 «" + ("요즘 이슈 + 커뮤니티" if au["mode"] == "issue" else "유튜브에서 터진 영상") + "»으로 바꿨어요", "auto"
        if name == "criterion":
            au["criterion"], au["mode"] = str(a["text"]).strip(), "youtube"
            self.au_changed()
            return True, f"소재 기준을 «{au['criterion']}» 로 바꿨어요", "auto"
        if name == "conditions":
            keys = {"min_views_man": ("min_views", int), "months": ("months", int), "max_sec": ("max_sec", int),
                    "korean_only": ("korean_only", bool), "kind": ("kind", str), "tags": ("tags", str), "exclude": ("exclude", str)}
            done = []
            for k, v in a.items():
                if k in keys:
                    au[keys[k][0]] = keys[k][1](v)
                    done.append(k)
            self.au_changed()
            return True, "찾아올 영상 조건을 바꿨어요: " + self.auto_summary(), "auto"
        if name == "issue":
            if "field" in a:
                au["field"] = str(a["field"])
            if "custom" in a:
                au["custom"] = str(a["custom"])
            au["mode"] = "issue"
            self.au_changed()
            return True, f"이슈 분야를 «{au['field']}»" + (f", 직접 정한 이슈를 «{au['custom']}»" if au["custom"] else "") + " 로 정했어요", "auto"
        if name == "design":
            st = self.style_cfg()
            if a.get("design") in render.DESIGNS:
                st["design"] = a["design"]
            if a.get("font"):
                f = next((k for k, v in render.FONTS.items() if a["font"] in (k, v) or a["font"] in v), None)
                if not f:
                    return False, f"«{a['font']}» 글꼴은 없어요 (있는 글꼴: {', '.join(render.FONTS.values())})", "make"
                st["font"] = f
            for k in ("accent", "bg"):
                if k in a and (a[k] == "" or re.fullmatch(r"#[0-9A-Fa-f]{6}", str(a[k]))):
                    st[k] = a[k]
            if a.get("stroke") in ("none", "thin", "thick"):
                st["stroke"] = a["stroke"]
            for k in ("channel", "swipe"):
                if k in a:
                    st[k] = str(a[k])
            save_settings(self.s)
            self.refresh_design()
            return True, f"디자인을 바꿨어요 (지금: {render.DESIGNS[st['design']]}, 강조색 {st['accent']})", "make"
        if name == "face":
            st = self.style_cfg()
            if a.get("big") in ("avoid", "ok"):
                self.set_style("face_big", a["big"])
            if a.get("hide") in ("none", "mosaic", "blur"):
                self.set_style("face_hide", a["hide"])
            return True, "얼굴 설정을 바꿨어요 (얼굴 큰 장면: " + {"avoid": "피하기", "ok": "써도 됨"}[st["face_big"]] + \
                ", 얼굴 가리기: " + {"none": "안 함", "mosaic": "모자이크", "blur": "흐림"}[st["face_hide"]] + ")", "make"
        if name == "music":
            self.up_cfg()["music"] = bool(a.get("on"))
            self.pu_music.setChecked(bool(a.get("on")))
            save_settings(self.s)
            return True, "인기 음원 넣기를 " + ("켰어요" if a.get("on") else "껐어요"), "phone_up"
        if name == "rest":
            u = self.up_cfg()
            lo, hi = sorted((max(1, min(120, int(a["min"]))), max(1, min(120, int(a["max"])))))
            u["rest"] = [lo, hi]
            self.pu_r1.setText(str(lo))
            self.pu_r2.setText(str(hi))
            save_settings(self.s)
            self.pu_draw()
            return True, f"편 사이 쉬는 시간을 {lo}~{hi}분으로 바꿨어요", "phone_up"
        if name == "phone_upload":
            ser = [self.phone_by_name(n) for n in a.get("phones") or []]
            if not ser or None in ser:
                return False, "올릴 폰 이름을 못 알아들었어요 (등록한 폰: " + ", ".join(self.phone_name(s) for s in self.s.get("phones", {})) + ")", "phone_up"
            u = self.up_cfg()
            u["phones"] = [s for s in self.s.get("phones", {}) if s in ser]
            if "per" in a:
                u["per"] = max(0, int(a["per"]))
                self.pu_per.setText(str(u["per"]))
            save_settings(self.s)
            self.pu_refresh()
            ok, why = self.pu_start()
            return ok, ("폰 업로드를 시작했어요: " + why) if ok else why, "phone_up"
        if name == "add_rule":
            self.cm_add_rule(str(a["text"]))
            return True, f"내 지시에 저장했어요(다음 캐러셀부터 반영): «{a['text']}»", "command"
        if name == "goto":
            k = a.get("screen")
            if k not in SCREENS:
                return False, "그 화면은 없어요", ""
            return True, f"«{SCREENS[k]}» 화면이에요", k
        return False, f"«{name}» 은(는) 이 프로그램에 없는 명령이에요", ""


class _Input(QPlainTextEdit):
    """Enter = 보내기 · Shift+Enter = 줄 바꿈."""

    def __init__(self, send):
        super().__init__()
        self.send = send

    def keyPressEvent(self, e):  # noqa: N802 — Qt 이름
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() & Qt.ShiftModifier:
            self.send()
            return
        super().keyPressEvent(e)
