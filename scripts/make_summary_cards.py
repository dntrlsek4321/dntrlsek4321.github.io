#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate 1080x1080 summary card-news PNGs for every post.

출력: assets/cards/{slug}.png
사용법: python3 scripts/make_summary_cards.py
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "cards"
SANS = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
SERIF = "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf"

W = H = 1080
BG = "#f5f0e6"
GRID = "#e7dfd0"
PANEL = "#fffdf8"
LINE = "#e1d8c8"
INK = "#1e1b16"
INK2 = "#4a443a"
INK3 = "#7b7264"
CREDIT = "박상면의 수면·공간환경 연구소"
DOMAIN = "sleepspacelab.kr"

# 글별 요약 카드 데이터 — 새 글을 발행하면 여기에 한 항목을 추가하고 다시 실행하세요.
CARDS = {
    "bed-frame-level-breathability": {
        "accent": "#1f5b4f", "accent2": "#2e7d6b", "soft": "#d5e8e1",
        "kicker": "INSIGHT 01 · 침대 구조",
        "category": "침대 구조",
        "title": "아침마다 허리·목이\n뻐근한 진짜 이유",
        "subtitle": "매트리스보다 먼저 봐야 할 프레임 수평과 통기성",
        "metrics": [("±0.5°", "프레임 수평 허용 기준"), ("3.5cm", "2m 침대 1° 기울기"), ("5~7cm", "폼·라텍스 갈빗대 간격")],
    },
    "bedroom-humidity-air-quality": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "INSIGHT 02 · 침실 공기",
        "category": "침실 공기",
        "title": "아이 방 비염·아토피가\n안 잡힌다면?",
        "subtitle": "침실 습도·온도·TVOC·미세먼지 관리법",
        "metrics": [("45~55%", "침실 습도 목표"), ("20~22℃", "아이 방 목표 온도"), ("1,000ppm↓", "이산화탄소 기준")],
    },
    "bedroom-emf-layout": {
        "accent": "#8a5a2b", "accent2": "#a9763f", "soft": "#f3e3c2",
        "kicker": "INSIGHT 03 · 전자파·배치",
        "category": "전자파·배치",
        "title": "돌침대·전자기기 옆에서\n자는 게 위험할까?",
        "subtitle": "수면 공간 전자파 측정과 안전한 침실 배치 기준",
        "metrics": [("83.3µT", "국내 전자파 인체보호기준"), ("0.37%", "생활가전 30cm 거리"), ("30cm", "충전기·멀티탭 최소 거리")],
    },
    "uijeongbu-apartment-winter-condensation": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "INSIGHT 04 · 침실 공기",
        "category": "침실 공기",
        "title": "의정부 아파트\n겨울 결로·곰팡이",
        "subtitle": "침실 습도 45~55% 맞추는 법과 30초 자가진단",
        "metrics": [("-3.5℃", "의정부 1월 평년기온"), ("45~55%", "침실 목표 습도"), ("9.3℃", "20℃·50% 이슬점")],
    },
    "yangju-house-first-floor-bed-moisture": {
        "accent": "#1f5b4f", "accent2": "#2e7d6b", "soft": "#d5e8e1",
        "kicker": "INSIGHT 05 · 침대 구조",
        "category": "침대 구조",
        "title": "양주 전원주택·빌라 1층\n침대 습기 점검법",
        "subtitle": "마루 기울기와 프레임 수평·하단 통풍",
        "metrics": [("-4.8℃", "양주 1월 평년기온"), ("0.17°", "1m 수평자 틈 3mm"), ("5~7cm", "폼·라텍스 갈빗대 간격")],
    },
    "pocheon-dongducheon-kids-room-condensation": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "INSIGHT 06 · 침실 공기",
        "category": "침실 공기",
        "title": "포천·동두천 아이 방\n결로·곰팡이",
        "subtitle": "겨울 가습기·제습기 위치와 습도 관리 기준",
        "metrics": [("-4.5℃", "포천 1월 평년기온"), ("45~55%", "아이 방 목표 습도"), ("30cm·2m", "가습기 벽·코 거리")],
    },
    "northern-gyeonggi-condensation-index-202612": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "MONTHLY 01 · 결로·습도 지수",
        "category": "침실 공기",
        "title": "경기 북부 6개 시군\n12월 결로·습도 지수",
        "subtitle": "의정부·양주·동두천·포천·철원·연천 실측 30일",
        "metrics": [("0일", "표준 창호(TDR 0.28) 위험일"), ("9일", "노후 창호 최다 · 철원"), ("53.1%", "철원 권장 습도 상한")],
    },
    "back-knee-scoliosis-mattress-frame-combination": {
        "accent": "#1f5b4f", "accent2": "#2e7d6b", "soft": "#d5e8e1",
        "kicker": "INSIGHT 08 · 침대 구조",
        "category": "침대 구조",
        "title": "허리·무릎·측만증\n아침 통증과 침대 조합",
        "subtitle": "매트리스 경도·침대 높이·프레임 수평",
        "metrics": [("OR 2.36", "중간 단단함이 침상 통증 호전"), ("3.5cm", "2m 침대 1° 기울기"), ("90°", "앉았을 때 무릎 각도 기준")],
    },
    "winter-heating-dry-bedroom-humidity-40-50": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "INSIGHT 09 · 침실 공기",
        "category": "침실 공기",
        "title": "겨울 난방 건조\n침실 습도 40~50%",
        "subtitle": "30% 아래일 때 올리는 법",
        "metrics": [("약 15%", "0℃·60% 공기 → 21℃"), ("40~50%", "겨울 침실 목표 습도"), ("5~10분", "하루 2~3회 맞통풍")],
    },
    "hoeryong-parkview-january-movein-condensation-checklist": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "INSIGHT 11 · 침실 공기",
        "category": "침실 공기",
        "title": "회룡역파크뷰 1월 입주\n겨울 신축 결로·침대 점검",
        "subtitle": "기존 침대 옮기기 전 체크리스트",
        "metrics": [("-3.5℃", "의정부 1월 평년기온"), ("53.8%", "권장 습도 상한(21℃)"), ("40~50%", "침실 목표 습도")],
    },
    "center-support-slats-sagging-check-reinforce": {
        "accent": "#1f5b4f", "accent2": "#2e7d6b", "soft": "#d5e8e1",
        "kicker": "INSIGHT 10 · 침대 구조",
        "category": "침대 구조",
        "title": "침대 가운데가 꺼질 때\n중앙 지지대 점검",
        "subtitle": "5분 자가 점검과 보강 순서",
        "metrics": [("5~7cm", "폼·라텍스 갈빗대 간격"), ("1cm↑", "가운데 처짐 기준"), ("3.5cm", "2m 침대 1° 기울기")],
    },
    "wood-vs-steel-vs-fabric-bed-frame-comparison": {
        "accent": "#1f5b4f", "accent2": "#2e7d6b", "soft": "#d5e8e1",
        "kicker": "INSIGHT 12 · 침대 구조",
        "category": "침대 구조",
        "title": "원목 vs 철제 vs 패브릭\n침대 프레임 비교",
        "subtitle": "소음·진동·통기성·수명",
        "metrics": [("원목", "진동 흡수·통기성"), ("철제", "하중·정밀 조립"), ("패브릭", "정숙함·관리 필요")],
    },
    "mattress-firmness-for-back-medium-firm": {
        "accent": "#1f5b4f", "accent2": "#2e7d6b", "soft": "#d5e8e1",
        "kicker": "INSIGHT 13 · 침대 구조",
        "category": "침대 구조",
        "title": "허리에 좋은\n매트리스 경도",
        "subtitle": "딱딱한 매트리스가 허리를 더 아프게 하는 이유",
        "metrics": [("OR 2.36", "중간 단단함이 더 유리"), ("Hs 1~10", "EN 1957 경도 척도"), ("2.3 vs 5.6", "단단함 vs 중간 단단함")],
    },
    "bedroom-mold-root-cause-humidity-map": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "INSIGHT 14 · 침실 공기",
        "category": "침실 공기",
        "title": "침실 곰팡이\n제거보다 원인 차단",
        "subtitle": "창틀·벽지·베개 뒤 습도 지도",
        "metrics": [("80~85%", "벽지 표면 곰팡이 임계 습도"), ("53.8%", "양주·의정부 권장 상한"), ("40~50%", "겨울 침실 목표 습도")],
    },
    "bed-frame-load-limit-queen-king-center-support": {
        "accent": "#1f5b4f", "accent2": "#2e7d6b", "soft": "#d5e8e1",
        "kicker": "INSIGHT 15 · 침대 구조",
        "category": "침대 구조",
        "title": "침대 프레임\n하중 한계",
        "subtitle": "2인 체중·퀸·킹 지지 하중과 중앙 지지대 기준",
        "metrics": [("1,400 N", "EN 1725 수평면 정하중"), ("약 163kg", "2인 평균 + 퀸 매트리스"), ("1~3개", "퀸·킹 중앙 지지 다리")],
    },
    "bed-dust-mite-breeding-conditions-humidity": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "INSIGHT 16 · 침실 공기",
        "category": "침실 공기",
        "title": "침대 진드기\n번식 조건과 관리",
        "subtitle": "습도 60% 이하·55℃ 세탁·자외선 소독의 한계",
        "metrics": [("55℃ 이상", "침구 세탁 온도"), ("70~80%", "번식 최적 상대습도"), ("20.9%", "성인 알레르기비염")],
    },
    "mattress-topper-vs-replace-sag-resilience": {
        "accent": "#1f5b4f", "accent2": "#2e7d6b", "soft": "#d5e8e1",
        "kicker": "INSIGHT 17 · 침대 구조",
        "category": "침대 구조",
        "title": "매트리스 토퍼 vs\n본체 교체 판단 기준",
        "subtitle": "허리 배김·탄성 저하 구분법과 3.8cm 기준",
        "metrics": [("3.8cm", "보증 꺼짐 기준(퀼팅)"), ("40mm", "국내 내구성 시험 기준"), ("30mm", "가장 좋은 토퍼 두께")],
    },
    "northern-gyeonggi-condensation-index-202701": {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": "MONTHLY 02 · 월간 경기 북부 6개 시군 결로·습도 실측 지수",
        "category": "침실 공기",
        "title": "우리 집 창문 물방울,\n환기 문제일까 단열 문제일까?",
        "subtitle": "경기 북부 1월 기준 · 의정부·양주·동두천·포천·철원·연천 실측 31일",
        "metrics": [("10일", "표준 창호 위험일 합계 · 지역별 1~2일"), ("12일", "노후 창호 최다 · 철원"), ("46.3%", "철원 권장 습도 상한")],
    },
    "the-platinum-central-foret-d30-movein-bedroom-checklist": {
        "accent": "#7a5a2c", "accent2": "#9a7442", "soft": "#f0e2c8",
        "kicker": "MOVE-IN NOTE 01 · 우리동네 입주 노트",
        "category": "우리동네 입주 노트",
        "title": "더 플래티넘 센트럴포레\n2월 입주 D-30 체크",
        "subtitle": "사전점검 뒤 보수 재확인·안방 실측·침대 반입 동선·결로 기준",
        "metrics": [("600세대", "8개동 · 전용 59~84㎡ 6타입"), ("2026.12.18~20", "사전점검 실시 확인"), ("40~50%", "침실 목표 습도")],
    },
}


def font(path, size):
    return ImageFont.truetype(path, size)


def text_w(draw, s, f):
    box = draw.textbbox((0, 0), s, font=f)
    return box[2] - box[0]


def fit_font(draw, lines, path, start, minimum, max_w):
    size = start
    while size > minimum and max(text_w(draw, ln, font(path, size)) for ln in lines) > max_w:
        size -= 2
    return size


def draw_tracked(draw, xy, s, f, fill, tracking=2, stroke=0):
    x, y = xy
    for ch in s:
        draw.text((x, y), ch, font=f, fill=fill, stroke_width=stroke, stroke_fill=fill)
        x += text_w(draw, ch, f) + tracking
    return x


def make_card(slug, data):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    accent = data["accent"]
    accent2 = data["accent2"]
    soft = data["soft"]

    # subtle grid background
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=GRID, width=1)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=GRID, width=1)

    # decorative soft circle (top-right)
    d.ellipse([(W - 300, -170), (W + 130, 260)], fill=soft)
    d.ellipse([(W - 246, -116), (W + 76, 206)], outline=accent, width=2)

    M = 72
    # top brand line
    d.rounded_rectangle([(M, 64), (M + 44, 108)], radius=12, fill=accent)
    d.ellipse([(M + 11, 75), (M + 33, 97)], fill=PANEL)
    d.ellipse([(M + 19, 73), (M + 37, 91)], fill=accent)
    d.line([(M + 8, 100), (M + 36, 100)], fill=PANEL, width=3)
    draw_tracked(d, (M + 60, 66), "SLEEP & SPACE LAB", font(SANS, 22), accent, tracking=2)
    d.text((M + 60, 94), CREDIT, font=font(SANS, 20), fill=INK3)

    # category chip (top-right, below circle)
    chip_f = font(SANS, 22)
    cw = text_w(d, data["category"], chip_f) + 46
    cx = W - M - cw
    d.rounded_rectangle([(cx, 66), (cx + cw, 112)], radius=23, fill=accent)
    d.text((cx + 23, 73), data["category"], font=chip_f, fill=PANEL, stroke_width=1, stroke_fill=PANEL)

    # kicker
    draw_tracked(d, (M, 188), data["kicker"], font(SANS, 22), accent2, tracking=2)

    # title
    lines = data["title"].split("\n")
    tsize = fit_font(d, lines, SERIF, 88, 60, W - 2 * M)
    tf = font(SERIF, tsize)
    y = 234
    for ln in lines:
        d.text((M - 4, y), ln, font=tf, fill=INK, stroke_width=2, stroke_fill=INK)
        y += int(tsize * 1.22)

    # subtitle
    sub_lines = [data["subtitle"]]
    if text_w(d, data["subtitle"], font(SANS, 30)) > W - 2 * M:
        # simple split at middle space
        words = data["subtitle"].split(" ")
        best, acc = None, ""
        for i in range(1, len(words)):
            left = " ".join(words[:i])
            right = " ".join(words[i:])
            score = max(text_w(d, left, font(SANS, 30)), text_w(d, right, font(SANS, 30)))
            if best is None or score < best:
                best, best_pair = score, (left, right)
        sub_lines = list(best_pair)
    sf = font(SANS, 30)
    y = min(y + 22, 514)
    for ln in sub_lines:
        d.text((M, y), ln, font=sf, fill=INK2)
        y += 42

    # divider
    d.line([(M, 594), (W - M, 594)], fill=LINE, width=2)
    d.line([(M, 594), (M + 84, 594)], fill=accent, width=5)

    # metrics
    row_y = 626
    row_h = 104
    gap = 14
    val_f_size = 58
    for val, label in data["metrics"]:
        d.rounded_rectangle([(M, row_y), (W - M, row_y + row_h)], radius=22, fill=PANEL, outline=LINE, width=2)
        d.rounded_rectangle([(M + 18, row_y + 20), (M + 28, row_y + row_h - 20)], radius=5, fill=accent)
        vf = font(SERIF, val_f_size)
        while text_w(d, val, vf) > 372 and val_f_size > 34:
            val_f_size -= 2
            vf = font(SERIF, val_f_size)
        d.text((M + 46, row_y + (row_h - val_f_size * 1.28) // 2 + 2), val, font=vf, fill=accent, stroke_width=2, stroke_fill=accent)
        lf = font(SANS, 27)
        lw = text_w(d, label, lf)
        d.text((W - M - 30 - lw, row_y + (row_h - 36) // 2), label, font=lf, fill=INK2)
        row_y += row_h + gap

    # footer
    fy = 1006
    d.line([(M, fy - 16), (W - M, fy - 16)], fill=LINE, width=2)
    d.text((M, fy), DOMAIN, font=font(SERIF, 34), fill=INK, stroke_width=1, stroke_fill=INK)
    right = "핵심 수치 3줄 요약 · 저장·공유용"
    rf = font(SANS, 21)
    d.text((W - M - text_w(d, right, rf), fy + 10), right, font=rf, fill=INK3)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / ("%s.png" % slug)
    img.save(out, "PNG", optimize=True)
    return out


def main():
    for slug, data in CARDS.items():
        out = make_card(slug, data)
        print("saved", out.relative_to(ROOT), out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
