"""04 정보성꿀팁 캐러셀 단위 테스트 + 실물 7장 렌더 검증."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

SCRATCH_MOD = Path(__file__).resolve().parent
CAROUSEL_ROOT = Path(r"C:\Users\USER\Desktop\볼케이노작업\캐러셀")
sys.path.insert(0, str(SCRATCH_MOD))
sys.path.insert(0, str(CAROUSEL_ROOT))

import tips  # noqa: E402
from studio import render  # noqa: E402


VALID_TIP_SCRIPT = {
    "topic_line": "엔진오일 교체 주기와 정비소 과잉정비 피하는 기준",
    "title_lines": ["정비소 가면 다들", "속는 엔진오일 교체", "진짜 기준은 따로 있음"],
    "title_keyword": "엔진오일",
    "thumb_scene": "자동차 보닛을 열고 엔진오일 게이지를 확인하는 정비사 손",
    "thumb_search": "자동차 엔진오일 점검",
    "slides": [
        {
            "text": "매번 5천km마다\n오일을 갈고 있다면",
            "keyword": "5천km",
            "scene": "주행거리 계기판을 바라보는 운전자 뒷모습",
            "search": "자동차 계기판 주행거리",
        },
        {
            "text": "불필요한 지출을\n계속 하고 있는 것임",
            "keyword": "지출",
            "scene": "정비소 계산대에서 영수증을 확인하는 손",
            "search": "자동차 정비소 계산",
        },
        {
            "text": "요즘 차 대부분은\n합성유를 쓰니까",
            "keyword": "합성유",
            "scene": "엔진오일 통을 들고 있는 정비소 작업대",
            "search": "합성유 엔진오일 교체",
        },
        {
            "text": "제조사 매뉴얼 기준은\n1만km 주행마다 바꿈",
            "keyword": "1만km",
            "scene": "차량 매뉴얼 책자를 펼쳐 보는 손",
            "search": "자동차 매뉴얼 점검",
        },
        {
            "text": "단 시내 주행이 잦으면\n7천km 선에서 점검하고",
            "keyword": "7천km",
            "scene": "도심 정체 도로를 달리는 자동차들",
            "search": "도심 교통 정체 운전",
        },
        {
            "text": "게이지 색만 봐도\n교체 시기를 바로 암",
            "keyword": "게이지",
            "scene": "오일 레벨 게이지 끝을 닦아 색깔을 보는 장면",
            "search": "엔진오일 게이지 확인",
        },
    ],
    "caption": "정비소 가기 전에 차량 매뉴얼 기준부터 확인해 보세요. 저장해 두고 다음 점검 때 꺼내 보시면 과잉정비를 막을 수 있습니다.",
    "hashtags": "#자동차정비 #엔진오일 #운전꿀팁 #차량관리 #생활상식",
}


class TestTipsModule(unittest.TestCase):
    def test_code_check_tip_valid_and_bounds(self):
        self.assertEqual(tips.code_check_tip(VALID_TIP_SCRIPT), [])

        too_short = dict(VALID_TIP_SCRIPT, slides=VALID_TIP_SCRIPT["slides"][:5])
        errs_short = tips.code_check_tip(too_short)
        self.assertTrue(any("6~8장" in e for e in errs_short))

        too_long = dict(VALID_TIP_SCRIPT, slides=VALID_TIP_SCRIPT["slides"] + VALID_TIP_SCRIPT["slides"][:3])
        errs_long = tips.code_check_tip(too_long)
        self.assertTrue(any("6~8장" in e for e in errs_long))

    def test_find_expert_channels_without_link_and_exclude(self):
        fake_rows = [
            {"author": "박정비TV", "url": "https://youtu.be/aaaaaaaaaaa", "title": "엔진오일 진실", "views": 500000, "duration": 420},
            {"author": "예능클립", "url": "https://youtu.be/bbbbbbbbbbb", "title": "웃긴 차 영상", "views": 900000, "duration": 180},
            {"author": "김변호사법률", "url": "https://youtu.be/ccccccccccc", "title": "사고 처리 팁", "views": 200000, "duration": 600},
        ]
        with patch.object(tips.kit, "youtube_search", return_value=fake_rows), \
             patch.object(tips.ai, "ask_json", return_value={"channels": [{"channel": "박정비TV", "reason": "현직 정비사 채널"}]}):
            res = tips.find_expert_channels("자동차 정비", ref_input="")
            self.assertEqual(len(res), 1)
            self.assertEqual(res[0]["channel"], "박정비TV")
            self.assertEqual(res[0]["reason"], "현직 정비사 채널")

            res_excl = tips.find_expert_channels("자동차 정비", exclude=["박정비TV"])
            self.assertFalse(any(r["channel"] == "박정비TV" for r in res_excl))

    def test_find_tip_videos_sorts_by_views_and_filters_used(self):
        fake_rows = [
            {"author": "박정비TV", "url": "https://youtu.be/used1111111", "title": "이미 쓴 영상", "views": 999999, "duration": 300},
            {"author": "박정비TV", "url": "https://youtu.be/new22222222", "title": "저조회수", "views": 10000, "duration": 300},
            {"author": "박정비TV", "url": "https://youtu.be/new33333333", "title": "고조회수", "views": 800000, "duration": 300},
            {"author": "타채널", "url": "https://youtu.be/other444444", "title": "다른 채널 고조회수", "views": 950000, "duration": 300},
        ]
        with patch.object(tips.kit, "youtube_search", return_value=fake_rows), \
             patch.object(tips.pipeline, "used_before", side_effect=lambda vid: "이미 사용" if vid == "used1111111" else ""):
            res = tips.find_tip_videos("자동차 정비", channels=["박정비TV"])
            self.assertEqual([r["url"].rsplit("/", 1)[-1] for r in res], ["new33333333", "new22222222", "other444444"])

    def test_write_tip_script_retries_and_passes(self):
        bad_script = dict(VALID_TIP_SCRIPT, slides=VALID_TIP_SCRIPT["slides"][:4])
        responses = [
            bad_script,
            VALID_TIP_SCRIPT,
            {"ok": True, "problems": []},
        ]
        with patch.object(tips.ai, "ask_json", side_effect=responses):
            out = tips.write_tip_script("엔진오일 교체 진실", "원본 자막 내용 " * 50, topic="자동차 정비")
            self.assertEqual(out["checks"]["code"], "통과")
            self.assertEqual(out["checks"]["read"], "통과")
            self.assertEqual(out["checks"]["tries"], 2)

    def test_render_7_slides_and_contact_sheet(self):
        out_dir = SCRATCH_MOD / "test_out"
        out_dir.mkdir(parents=True, exist_ok=True)
        bg_paths = []
        colors = [(40, 70, 110), (50, 90, 70), (90, 60, 50), (60, 60, 100), (45, 85, 95), (85, 75, 45), (55, 70, 85)]
        for i, col in enumerate(colors):
            p = out_dir / f"_bg_{i}.jpg"
            im = Image.new("RGB", (1280, 720), col)
            dr = ImageDraw.Draw(im)
            dr.ellipse([420, 140, 860, 580], fill=(col[0] + 40, col[1] + 40, col[2] + 40))
            im.save(p, quality=90)
            bg_paths.append(p)

        render.choose_font("tips_test_seed")
        slides = VALID_TIP_SCRIPT["slides"]
        total = 1 + len(slides)
        rendered = []

        thumb = render.thumbnail(bg_paths[0], VALID_TIP_SCRIPT["title_lines"], VALID_TIP_SCRIPT["title_keyword"], "정비꿀팁연구소")
        p0 = out_dir / "01_썸네일.jpg"
        thumb.save(p0, quality=95)
        rendered.append(p0)

        for idx, s in enumerate(slides, 2):
            im = render.body(bg_paths[idx - 1], s["text"], s["keyword"], "정비꿀팁연구소", idx, total)
            pi = out_dir / f"{idx:02d}_본문.jpg"
            im.save(pi, quality=95)
            rendered.append(pi)

        sheet = render.contact(rendered, out_dir / "전체_미리보기.jpg")
        self.assertTrue(sheet.is_file())
        self.assertEqual(len(rendered), 7)
        with Image.open(p0) as check_im:
            self.assertEqual(check_im.size, (1080, 1350))


if __name__ == "__main__":
    unittest.main(verbosity=2)
