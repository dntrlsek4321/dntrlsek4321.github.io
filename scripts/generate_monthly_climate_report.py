#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""경기 북부 6개 시군 '월간 겨울 결로·습도 지수' 리포트 생성기.

- Open-Meteo Historical Weather API(ERA5 재분석, 무료·API 키 불필요)에서
  의정부·양주·동두천·포천·철원·연천의 일별·시간별 기온과 상대습도를 조회한다.
- 실내 21℃ 기준 이슬점(Magnus), 추정 창 표면온도(TDR 가정), 결로 위험일수,
  권장 습도 상한, 환기 적기를 계산해
  posts/{발행일}-northern-gyeonggi-condensation-index-{YYYYMM}.md 를 만든다.
- scripts/make_summary_cards.py 의 CARDS 에 카드 항목을 추가하고
  make_summary_cards.py 로 PNG(1080×1080)를 생성한다.
- 기본 동작으로 build.py 도 실행한다(--no-build 로 생략).

사용 예:
  # 첫 호(창간호) · 최근 30일
  python3 scripts/generate_monthly_climate_report.py \
      --issue 2026-12 --publish-date 2026-12-19 \
      --start 2026-11-19 --end 2026-12-18

  # 매월 1일 자동 실행: 전월 1일~말일 집계, date/slug는 발행일 기준
  python3 scripts/generate_monthly_climate_report.py --issue 2027-01 --publish-date 2027-01-01

데이터 정직성:
  - 모든 기온·습도 수치는 Open-Meteo API에서 실제 조회한 값만 사용한다.
  - 표면온도는 TDR(온도차이비율) 가정에 따른 '추정값'이며 글 본문과 캡션에 가정을 밝힌다.
  - 결측치가 있는 날이 있으면 그 날은 계산에서 빼고, 결측이 10%를 넘으면 중단한다.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT / "posts"
CARDS_SCRIPT = ROOT / "scripts" / "make_summary_cards.py"
BUILD_SCRIPT = ROOT / "build.py"
DATA_DIR = ROOT / "data" / "climate"

SITE_URL = "https://sleepspacelab.kr"
KST = timezone(timedelta(hours=9))
API_URL = "https://archive-api.open-meteo.com/v1/archive"
USER_AGENT = "sleepspacelab-climate-report/1.0 (https://sleepspacelab.kr/)"

# ── 전환 구조 (2026-12-23 확정) ──────────────────────────────────────────────
# 제목 3번(즉시 판별형) + 중간 전환 블록 + 하단 CTA.
# 하단 CTA는 자가진단 페이지(진단 A안) → 구글폼 4칸으로 이어지며, UTM 규칙을 고정한다.
DIAGNOSIS_CTA_URL = f"{SITE_URL}/diagnosis/?utm_source=monthly_report&utm_medium=blog"
DIAGNOSIS_CTA_LABEL = "우리 집 매트리스·침실 30초 무료 점검하기"
ARROW_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
MID_BLOCK_HEADING = "결로 위험일이 많은 달, 매트리스 밑면·프레임 교체/점검을 먼저 확인해야 하는 신호 3가지"
KEYWORD_LINE = "월간 경기 북부 6개 시군 결로·습도 실측 지수"

# ── 실내 기준과 가정 ────────────────────────────────────────────────────────
T_IN = 21.0           # 실내 기준 온도(℃)
TDR_STD = 0.28        # 표준 시나리오: 국토교통부 결로 방지 설계기준 중부2(-15℃) 창틀·창짝 TDR(PVC)
TDR_OLD = 0.45        # 노후 창호 시나리오(설계기준 미달 창호·단열 취약부 가정)
RH_LOW, RH_MID, RH_HIGH = 45.0, 50.0, 55.0
SAFETY_MARGIN = 2.0   # 권장 습도 상한: 이슬점이 표면온도보다 2℃ 이상 낮게 유지
RH_CAP_CEILING = 55.0 # 일반 목표 상한(45~55%)을 넘기지 않게 캡

# 대표 좌표: 2026-12-19 Open-Meteo Geocoding API로 확인한 시청·군청 소재지 좌표
# (같은 날 geocoding-api.open-meteo.com/v1/search 응답 기준)
REGIONS = [
    {"key": "uijeongbu", "name": "의정부", "lat": 37.7415, "lon": 127.0474, "norm_dec": -1.5, "norm_jan": -3.5,
     "hint": "아파트 고층이라도 창가·커튼 뒤는 더 차갑습니다. 베란다 창과 안방 창틀 물기를 아침마다 확인하세요."},
    {"key": "yangju", "name": "양주", "lat": 37.83311, "lon": 127.06169, "norm_dec": -2.5, "norm_jan": -4.8,
     "hint": "전원주택·빌라 1층은 바닥과 외벽이 차가워 침대 하단 습기와 함께 관리해야 합니다."},
    {"key": "dongducheon", "name": "동두천", "lat": 37.911, "lon": 127.0568, "norm_dec": -1.9, "norm_jan": -3.8,
     "hint": "아이 방이라면 가습기를 벽에서 30cm, 코에서 2m 이상 띄우고 55%를 넘기지 마세요."},
    {"key": "pocheon", "name": "포천", "lat": 37.89444, "lon": 127.19917, "norm_dec": -2.4, "norm_jan": -4.5,
     "hint": "아이 방 가습기·제습기 위치와 습도 45~55% 기준을 함께 확인하세요."},
    {"key": "cheorwon", "name": "철원", "lat": 38.20917, "lon": 127.2175, "norm_dec": -3.2, "norm_jan": -5.7,
     "hint": "6개 시군 중 가장 추운 지역입니다. 한파 날 새벽에는 실내 습도를 50% 안팎으로 낮추고, 아침에 창틀 물기를 바로 닦아 주세요."},
    {"key": "yeoncheon", "name": "연천", "lat": 38.10113, "lon": 127.07727, "norm_dec": -3.2, "norm_jan": -5.7,
     "hint": "철원에 이어 추운 지역입니다. 1층·외벽 쪽 침실은 습도 상한을 더 낮게 잡으세요."},
]

RELATED_POSTS = [
    ("uijeongbu-apartment-winter-condensation.html", "의정부 아파트 겨울 결로·곰팡이 — 침실 습도 45~55% 맞추는 법"),
    ("yangju-house-first-floor-bed-moisture.html", "양주 전원주택·빌라 1층 침대 습기 — 프레임 수평·하단 통풍"),
    ("pocheon-dongducheon-kids-room-condensation.html", "포천·동두천 아이 방 결로·곰팡이 — 가습기·제습기 위치"),
    ("bedroom-humidity-air-quality.html", "아이 방 습도·온도·TVOC·미세먼지 관리법"),
]


# ── 물리 계산 ──────────────────────────────────────────────────────────────
def saturation_vapor_pressure(t: float) -> float:
    """Magnus 포화수증기압(hPa)."""
    return 6.112 * math.exp(17.62 * t / (243.12 + t))


def dew_point(t: float, rh: float) -> float:
    """Magnus-Tetens 이슬점(℃)."""
    a, b = 17.62, 243.12
    alpha = math.log(max(rh, 0.1) / 100.0) + a * t / (b + t)
    return b * alpha / (a - alpha)


def rh_for_dew_point(t_in: float, td: float) -> float:
    """실내 온도 t_in에서 이슬점이 td가 되는 상대습도(%)."""
    return max(1.0, min(100.0, 100.0 * saturation_vapor_pressure(td) / saturation_vapor_pressure(t_in)))


def absolute_humidity(t: float, rh: float) -> float:
    """절대습도(g/m³)."""
    e_pa = saturation_vapor_pressure(t) * rh / 100.0 * 100.0
    return e_pa / (461.5 * (t + 273.15)) * 1000.0


def surface_temp(t_out: float, tdr: float, t_in: float = T_IN) -> float:
    """TDR로 추정한 창 표면온도(℃): T_s = T_in − TDR × (T_in − T_out)."""
    return t_in - tdr * (t_in - t_out)


# ── 한국어 조사 도우미 ──────────────────────────────────────────────────────
def has_batchim(word: str) -> bool:
    if not word:
        return False
    ch = word[-1]
    if "가" <= ch <= "힣":
        return (ord(ch) - ord("가")) % 28 != 0
    return False


def josa(word: str, after_batchim: str, after_vowel: str) -> str:
    return word + (after_batchim if has_batchim(word) else after_vowel)


def fm(v: float, digits: int = 1) -> str:
    """부호 포함 소수 표기 (음수는 ASCII 하이픈)."""
    return f"{v:.{digits}f}"


def ft(v: float) -> str:
    return f"{fm(v)}℃"


def fth(v: float) -> str:
    """소제목·목차용 온도 표기: build.py의 plain_text가 ASCII 하이픈을 지우므로 유니코드 마이너스(U+2212)를 쓴다."""
    return ft(v).replace("-", "\u2212")


def fp(v: float) -> str:
    return f"{fm(v)}%"


def dot_date(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{int(y)}.{int(m)}.{int(d)}"


def md_date(iso: str) -> str:
    _y, m, d = iso.split("-")
    return f"{int(m)}/{int(d)}"


def compact_date(iso: str) -> str:
    _y, m, d = iso.split("-")
    return f"{int(m)}월 {int(d)}일"


def md_escape(text: str) -> str:
    return str(text).replace("|", "\\|")


# ── 수집 ────────────────────────────────────────────────────────────────────
def get_json(url: str, tries: int = 4) -> dict:
    last_error = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=45) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < tries - 1:
                time.sleep(3 * (2 ** attempt))  # 3s → 6s → 12s
    raise RuntimeError(f"Open-Meteo 요청 실패: {url} ({last_error})")


def fetch_region(region: dict, start: str, end: str) -> dict:
    params = urllib.parse.urlencode({
        "latitude": region["lat"],
        "longitude": region["lon"],
        "start_date": start,
        "end_date": end,
        "daily": "temperature_2m_mean,temperature_2m_min,temperature_2m_max,relative_humidity_2m_mean",
        "hourly": "temperature_2m,relative_humidity_2m",
        "timezone": "Asia/Seoul",
    })
    data = get_json(f"{API_URL}?{params}")
    daily = data.get("daily") or {}
    hourly = data.get("hourly") or {}
    need_daily = ["time", "temperature_2m_mean", "temperature_2m_min", "temperature_2m_max",
                  "relative_humidity_2m_mean"]
    for key in need_daily:
        if key not in daily or not daily[key]:
            raise RuntimeError(f"{region['name']}: 일별 자료 '{key}' 누락 — 보고서를 만들지 않습니다.")
    expected_days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    if len(daily["time"]) != expected_days:
        raise RuntimeError(
            f"{region['name']}: 요청 {expected_days}일인데 {len(daily['time'])}일 응답 — 기간을 확인하세요."
        )
    for key in ("temperature_2m", "relative_humidity_2m"):
        if key not in hourly or len(hourly[key]) != expected_days * 24:
            raise RuntimeError(f"{region['name']}: 시간별 자료 '{key}' 길이가 맞지 않습니다.")
    return data


# ── 계산 ────────────────────────────────────────────────────────────────────
def compute_stats(region: dict, raw: dict, start: str, end: str) -> dict:
    daily = raw["daily"]
    hourly = raw["hourly"]
    times = daily["time"]
    tmean_all = daily["temperature_2m_mean"]
    tmin_all = daily["temperature_2m_min"]
    tmax_all = daily["temperature_2m_max"]
    rh_all = daily["relative_humidity_2m_mean"]

    # 결측(None)이 있는 날은 계산에서 제외한다.
    valid_idx = [
        i for i in range(len(times))
        if None not in (tmean_all[i], tmin_all[i], tmax_all[i], rh_all[i])
    ]
    missing_days = len(times) - len(valid_idx)
    if missing_days > max(1, int(len(times) * 0.10)):
        raise RuntimeError(f"{region['name']}: 결측일이 {missing_days}일 — 자료 품질이 낮아 중단합니다.")

    tmean = [tmean_all[i] for i in valid_idx]
    tmin = [tmin_all[i] for i in valid_idx]
    tmax = [tmax_all[i] for i in valid_idx]
    rh = [rh_all[i] for i in valid_idx]
    days = [times[i] for i in valid_idx]
    n = len(days)

    td45 = dew_point(T_IN, RH_LOW)
    td50 = dew_point(T_IN, RH_MID)
    td55 = dew_point(T_IN, RH_HIGH)

    # 일별 추정 표면온도(일 최저기온 기준 = 새벽 최악 조건)
    surf_std = [surface_temp(t, TDR_STD) for t in tmin]
    surf_old = [surface_temp(t, TDR_OLD) for t in tmin]

    std_risk_idx = [i for i, s in enumerate(surf_std) if s <= td55]
    std_risk50_idx = [i for i, s in enumerate(surf_std) if s <= td50]
    old_risk_idx = [i for i, s in enumerate(surf_old) if s <= td50]
    old_risk45_idx = [i for i, s in enumerate(surf_old) if s <= td45]
    old_risk55_idx = [i for i, s in enumerate(surf_old) if s <= td55]

    # 권장 습도 상한: 모든 날 중 가장 낮은 상한(가장 추운 날 기준), 2℃ 안전 여유, 55% 캡
    cap_std_daily = [rh_for_dew_point(T_IN, s - SAFETY_MARGIN) for s in surf_std]
    cap_old_daily = [rh_for_dew_point(T_IN, s - SAFETY_MARGIN) for s in surf_old]
    rh_cap_std = min(RH_CAP_CEILING, min(cap_std_daily))
    rh_cap_old = min(RH_CAP_CEILING, min(cap_old_daily))

    coldest_i = min(range(n), key=lambda i: tmin[i])
    warmest_i = max(range(n), key=lambda i: tmean[i])

    # 시간별 평균 기온 프로파일(결측 시각 제외)
    h_temp_sum = [0.0] * 24
    h_temp_cnt = [0] * 24
    h_rh_sum = [0.0] * 24
    h_rh_cnt = [0] * 24
    for ts, tv, rv in zip(hourly["time"], hourly["temperature_2m"], hourly["relative_humidity_2m"]):
        if tv is None:
            continue
        hh = int(ts[11:13])
        h_temp_sum[hh] += tv
        h_temp_cnt[hh] += 1
        if rv is not None:
            h_rh_sum[hh] += rv
            h_rh_cnt[hh] += 1
    if any(c == 0 for c in h_temp_cnt):
        raise RuntimeError(f"{region['name']}: 시간별 기온 결측 시간대가 있어 환기 적기를 계산할 수 없습니다.")
    profile = [round(h_temp_sum[h] / h_temp_cnt[h], 2) for h in range(24)]

    # 연속 3시간 창(0~2 ... 21~23) 중 평균기온이 가장 높은 구간
    best_start = max(range(22), key=lambda h: statistics.mean(profile[h:h + 3]))
    vent_start_h = best_start
    vent_end_h = best_start + 3  # 표시용 끝(시)
    cold_hour = min(range(24), key=lambda h: profile[h])

    # 월별 구간(집계 기간이 두 달에 걸치면 나눠서 보여 준다)
    by_month: dict[str, list[float]] = {}
    for t, d in zip(tmean, days):
        by_month.setdefault(d[:7], []).append(t)
    month_groups = []
    for key in sorted(by_month):
        ds = [d for d in days if d[:7] == key]
        month_groups.append({
            "key": key,
            "first_day": int(ds[0][8:10]),
            "last_day": int(ds[-1][8:10]),
            "days": len(ds),
            "mean": statistics.mean(by_month[key]),
        })

    out_ah = [absolute_humidity(t, r) for t, r in zip(tmean, rh)]
    out_dew = [dew_point(t, r) for t, r in zip(tmean, rh)]

    return {
        "name": region["name"],
        "hint": region.get("hint", ""),
        "lat": region["lat"], "lon": region["lon"],
        "grid_lat": raw.get("latitude"), "grid_lon": raw.get("longitude"),
        "elevation": raw.get("elevation"),
        "n_days": n,
        "missing_days": missing_days,
        "dates": days,
        "tmean_daily": tmean, "tmin_daily": tmin, "tmax_daily": tmax, "rh_daily": rh,
        "tmean": statistics.mean(tmean),
        "tmin_mean": statistics.mean(tmin),
        "tmax_mean": statistics.mean(tmax),
        "rh_mean": statistics.mean(rh),
        "rh_min": min(rh),
        "tmin_abs": tmin[coldest_i],
        "tmin_abs_date": days[coldest_i],
        "tmax_abs": max(tmax),
        "warmest_abs": max(tmean),
        "warmest_date": days[warmest_i],
        "dew45": td45, "dew50": td50, "dew55": td55,
        "surface_std_cold": surf_std[coldest_i],
        "surface_old_cold": surf_old[coldest_i],
        "surface_std_mean": surface_temp(statistics.mean(tmean), TDR_STD),
        "surface_old_mean": surface_temp(statistics.mean(tmean), TDR_OLD),
        "std_risk_days": len(std_risk_idx),
        "std_risk_dates": [days[i] for i in std_risk_idx],
        "std_risk_days_50": len(std_risk50_idx),
        "old_risk_days": len(old_risk_idx),
        "old_risk_dates": [days[i] for i in old_risk_idx],
        "old_risk_days_45": len(old_risk45_idx),
        "old_risk_days_55": len(old_risk55_idx),
        "rh_cap_std": rh_cap_std,
        "rh_cap_old": rh_cap_old,
        "vent_start_h": vent_start_h,
        "vent_end_h": vent_end_h,
        "vent_window": f"{vent_start_h:02d}~{vent_end_h:02d}시",
        "vent_profile": profile,
        "vent_mean_temp": statistics.mean(profile[vent_start_h:vent_start_h + 3]),
        "cold_hour": cold_hour,
        "cold_window": f"{(cold_hour - 1) % 24:02d}~{(cold_hour + 1) % 24:02d}시",
        "cold_hour_temp": profile[cold_hour],
        "out_ah": statistics.mean(out_ah),
        "out_dew": statistics.mean(out_dew),
        "month_groups": month_groups,
        "norm_dec": region["norm_dec"], "norm_jan": region["norm_jan"],
        "threshold_std": T_IN - (T_IN - td55) / TDR_STD,
        "threshold_old": T_IN - (T_IN - td50) / TDR_OLD,
    }


# ── SVG 인포그래픽 ──────────────────────────────────────────────────────────
def svg_risk_chart(stats_ranked: list[dict], ctx: dict) -> str:
    """지역별 결로 위험일수 가로 막대그래프 (표준 0.28 vs 노후 0.45)."""
    W, H = 760, 470
    row_top = 104
    row_h = 50
    bar_x = 104
    bar_max_w = 412
    max_val = max(max(s["std_risk_days"], s["old_risk_days"]) for s in stats_ranked)
    scale_max = max(5, int(math.ceil((max_val * 1.1) / 5.0) * 5))
    if max_val == 0:
        scale_max = 5

    parts = []
    parts.append(f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="경기 북부 6개 시군 결로 위험일수 가로 막대그래프: 표준 창호 TDR 0.28 기준과 노후 창호 TDR 0.45 가정 비교">')
    parts.append(f'<rect x="0" y="0" width="{W}" height="{H}" rx="14" fill="var(--ig-bg)"/>')
    parts.append(f'<text x="20" y="28" class="ig-title" font-size="16">{ctx["issue_label"]} · 경기 북부 6개 시군 결로 위험일수</text>')
    parts.append(f'<text x="20" y="47" class="ig-soft" font-size="11.5">집계 {ctx["start_dot"]}~{ctx["end_dot"]} ({ctx["days"]}일) · 일 최저기온 시각 추정 창 표면온도가 실내 이슬점 이하인 날 · 실내 21℃</text>')

    # Legend
    parts.append(f'<rect x="20" y="62" width="14" height="14" rx="3" fill="var(--ig-accent)"/>')
    parts.append(f'<text x="40" y="74" class="ig-label" font-size="11">표준 창호 TDR {TDR_STD:.2f} · 실내 55% (이슬점 {ft(ctx["td55"])})</text>')
    parts.append(f'<rect x="330" y="62" width="14" height="14" rx="3" fill="var(--ig-warm)"/>')
    parts.append(f'<text x="350" y="74" class="ig-label" font-size="11">노후 창호 TDR {TDR_OLD:.2f} 가정 · 실내 50% (이슬점 {ft(ctx["td50"])})</text>')

    # Grid lines & axis ticks
    for k in range(0, scale_max + 1, 2):
        x = bar_x + bar_max_w * k / scale_max
        parts.append(f'<line x1="{x:.1f}" y1="{row_top - 6}" x2="{x:.1f}" y2="{row_top + row_h * len(stats_ranked) - 8}" stroke="var(--ig-grid)" stroke-width="1" stroke-dasharray="3 4"/>')
        parts.append(f'<text x="{x:.1f}" y="{row_top + row_h * len(stats_ranked) + 10}" text-anchor="middle" class="ig-soft" font-size="10">{k}일</text>')

    for idx, s in enumerate(stats_ranked):
        y = row_top + idx * row_h
        parts.append(f'<text x="20" y="{y + 13}" class="ig-title" font-size="14">{s["name"]}</text>')
        parts.append(f'<text x="20" y="{y + 30}" class="ig-soft" font-size="10">최저 {ft(s["tmin_abs"])}</text>')
        # standard bar (teal)
        w_std = bar_max_w * s["std_risk_days"] / scale_max if scale_max else 0
        if s["std_risk_days"] > 0:
            parts.append(f'<rect x="{bar_x}" y="{y}" width="{max(w_std, 3):.1f}" height="13" rx="5" fill="var(--ig-accent)"/>')
        else:
            parts.append(f'<rect x="{bar_x}" y="{y}" width="3" height="13" rx="1.5" fill="var(--ig-accent)"/>')
        parts.append(f'<text x="{bar_x + max(w_std, 3) + 8:.1f}" y="{y + 11}" class="ig-label" font-size="11" fill="var(--ig-accent)">{s["std_risk_days"]}일</text>')
        # old scenario bar (warm)
        w_old = bar_max_w * s["old_risk_days"] / scale_max if scale_max else 0
        parts.append(f'<rect x="{bar_x}" y="{y + 17}" width="{max(w_old, 3):.1f}" height="13" rx="5" fill="var(--ig-warm)"/>')
        parts.append(f'<text x="{bar_x + max(w_old, 3) + 8:.1f}" y="{y + 28}" class="ig-label" font-size="11" fill="var(--ig-warm)">{s["old_risk_days"]}일</text>')

    ny = row_top + row_h * len(stats_ranked) + 32
    parts.append(f'<text x="20" y="{ny}" class="ig-soft" font-size="11">※ 표준 시나리오(0.28·55%)는 {ctx["std_phrase"]}. 일 최저기온이 약 {ft(ctx["threshold_std"])} 아래일 때 위험일로 셉니다.</text>')
    parts.append(f'<text x="20" y="{ny + 16}" class="ig-soft" font-size="11">※ 노후 시나리오(0.45·50%)는 일 최저기온이 약 {ft(ctx["threshold_old"])} 아래로 내려간 날을 셉니다. TDR은 가정이며 실제 창호·단열·바람에 따라 달라집니다.</text>')
    parts.append('</svg>')
    return "\n".join(parts)


def svg_rh_cap_chart(stats_ranked: list[dict], ctx: dict) -> str:
    """지역별 권장 습도 상한(실내 21℃·가장 추운 날 새벽 기준) 가로 막대그래프."""
    W, H = 760, 446
    row_top = 104
    row_h = 46
    bar_x = 104
    bar_max_w = 452
    vmin, vmax = 35.0, 60.0

    def xpos(v: float) -> float:
        return bar_x + bar_max_w * (v - vmin) / (vmax - vmin)

    parts = []
    parts.append(f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="경기 북부 6개 시군 권장 습도 상한 가로 막대그래프: 표준 창호 TDR 0.28과 노후 창호 TDR 0.45 가정">')
    parts.append(f'<rect x="0" y="0" width="{W}" height="{H}" rx="14" fill="var(--ig-bg)"/>')
    parts.append(f'<text x="20" y="28" class="ig-title" font-size="16">{ctx["issue_label"]} · 지역별 권장 습도 상한 (실내 21℃)</text>')
    parts.append(f'<text x="20" y="47" class="ig-soft" font-size="11.5">가장 추운 날 새벽의 추정 창 표면온도보다 이슬점이 2℃ 이상 낮게 유지되는 최대 상대습도 · 일반 목표 45~55%</text>')

    # target band 45~55
    bx1, bx2 = xpos(45.0), xpos(55.0)
    parts.append(f'<rect x="{bx1:.1f}" y="{row_top - 8}" width="{bx2 - bx1:.1f}" height="{row_h * len(stats_ranked)}" rx="6" fill="var(--ig-accent-soft)" opacity="0.55"/>')
    parts.append(f'<text x="{(bx1 + bx2) / 2:.1f}" y="{row_top - 14}" text-anchor="middle" class="ig-label" font-size="10.5" fill="var(--ig-accent)">일반 목표 45~55%</text>')

    for k in (35, 40, 45, 50, 55, 60):
        x = xpos(k)
        parts.append(f'<line x1="{x:.1f}" y1="{row_top - 8}" x2="{x:.1f}" y2="{row_top + row_h * len(stats_ranked)}" stroke="var(--ig-grid)" stroke-width="1" stroke-dasharray="3 4"/>')
        parts.append(f'<text x="{x:.1f}" y="{row_top + row_h * len(stats_ranked) + 14}" text-anchor="middle" class="ig-soft" font-size="10">{k}%</text>')

    # Legend
    parts.append(f'<rect x="20" y="62" width="14" height="14" rx="3" fill="var(--ig-accent)"/>')
    parts.append(f'<text x="40" y="74" class="ig-label" font-size="11">표준 창호 TDR {TDR_STD:.2f} 기준 권장 상한</text>')
    parts.append(f'<rect x="330" y="62" width="14" height="14" rx="3" fill="var(--ig-warm)"/>')
    parts.append(f'<text x="350" y="74" class="ig-label" font-size="11">노후 창호 TDR {TDR_OLD:.2f} 가정 기준</text>')

    for idx, s in enumerate(stats_ranked):
        y = row_top + idx * row_h
        parts.append(f'<text x="20" y="{y + 18}" class="ig-title" font-size="14">{s["name"]}</text>')
        # standard RH cap bar
        w_std = xpos(s["rh_cap_std"]) - bar_x
        parts.append(f'<rect x="{bar_x}" y="{y + 4}" width="{max(w_std, 3):.1f}" height="13" rx="5" fill="var(--ig-accent)"/>')
        parts.append(f'<text x="{bar_x + w_std + 8:.1f}" y="{y + 15}" class="ig-label" font-size="11" fill="var(--ig-accent)">{fp(s["rh_cap_std"])}</text>')
        # old scenario RH cap bar
        w_old = xpos(s["rh_cap_old"]) - bar_x
        parts.append(f'<rect x="{bar_x}" y="{y + 21}" width="{max(w_old, 3):.1f}" height="13" rx="5" fill="var(--ig-warm)"/>')
        parts.append(f'<text x="{bar_x + w_old + 8:.1f}" y="{y + 32}" class="ig-label" font-size="11" fill="var(--ig-warm)">{fp(s["rh_cap_old"])}</text>')

    ny = row_top + row_h * len(stats_ranked) + 34
    parts.append(f'<text x="20" y="{ny}" class="ig-soft" font-size="11">※ 안전 여유 없이 표면온도와 이슬점이 같아지는 상한은 표준 창호 {fp(ctx["rh_cap_nomargin_min"])}~{fp(ctx["rh_cap_nomargin_max"])}입니다.</text>')
    parts.append(f'<text x="20" y="{ny + 16}" class="ig-soft" font-size="11">※ 노후 창호 가정 상한이 40% 아래로 내려가는 날은 가습기를 멈추고, 환기·제습으로 습도를 낮추는 것이 안전합니다.</text>')
    parts.append('</svg>')
    return "\n".join(parts)


# ── 카드뉴스(CARDS) 갱신 ────────────────────────────────────────────────────
def format_card_entry(slug: str, card: dict) -> str:
    q = lambda s: json.dumps(str(s), ensure_ascii=False)
    metrics = ", ".join("(%s, %s)" % (q(v), q(l)) for v, l in card["metrics"])
    return "\n".join([
        '    %s: {' % q(slug),
        '        "accent": %s, "accent2": %s, "soft": %s,' % (q(card["accent"]), q(card["accent2"]), q(card["soft"])),
        '        "kicker": %s,' % q(card["kicker"]),
        '        "category": %s,' % q(card["category"]),
        '        "title": %s,' % q(card["title"]),
        '        "subtitle": %s,' % q(card["subtitle"]),
        '        "metrics": [%s],' % metrics,
        '    },',
    ])


def upsert_card(slug: str, card: dict, run_cards_script: bool = True) -> bool:
    text = CARDS_SCRIPT.read_text(encoding="utf-8")
    if ('"%s":' % slug) in text:
        print(f"[cards] CARDS에 '{slug}' 항목이 이미 있어 추가를 건너뜁니다.")
        added = False
    else:
        anchor = "\n}\n\n\ndef font("
        idx = text.find(anchor)
        if idx == -1:
            raise RuntimeError("make_summary_cards.py에서 CARDS 딕셔너리 종료 지점을 찾지 못했습니다.")
        entry = format_card_entry(slug, card)
        new_text = text[:idx] + "\n" + entry + text[idx:]
        CARDS_SCRIPT.write_text(new_text, encoding="utf-8")
        print(f"[cards] CARDS에 '{slug}' 항목 추가")
        added = True
    if run_cards_script:
        res = subprocess.run([sys.executable, str(CARDS_SCRIPT)], cwd=str(ROOT), capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError("make_summary_cards.py 실패: " + (res.stderr or res.stdout))
        print(res.stdout.strip())
    return added


# ── 글 작성 ──────────────────────────────────────────────────────────────────
def build_markdown(ctx: dict) -> str:
    rs = ctx["regions"]            # 의정부·양주·동두천·포천·철원·연천 순
    ranked = ctx["ranked"]         # 위험일 많은 순
    days = ctx["days"]
    start_d, end_d = ctx["start_dot"], ctx["end_dot"]
    coldest = ctx["coldest"]
    warmest = ctx["warmest"]
    old_max = ctx["old_max"]
    old_min = ctx["old_min"]
    rhcap_min = ctx["rhcap_min"]
    rhcap_max = ctx["rhcap_max"]

    # 제목 공식(3번 즉시 판별형): 질문형 훅 + (경기 북부 {M}월 기준).
    # '월간 경기 북부 6개 시군 결로·습도 실측 지수' 검색 키워드 문구는 summary(설명문)·본문·요약 카드에 유지한다.
    title = f"우리 집 창문 물방울, 환기 문제일까 단열 문제일까? (경기 북부 {ctx['month']}월 기준)"
    old_zero = old_max["old_risk_days"] == 0
    std_uniform = ctx["std_uniform"]
    std_all_zero = ctx["std_all_zero"]
    std_phrase = ctx["std_phrase"]
    rhcap_capped = abs(rhcap_min["rh_cap_std"] - RH_CAP_CEILING) < 1e-9
    if old_zero:
        old_summary = f"노후 창호(TDR {TDR_OLD:.2f} 가정)에서도 6개 시군 모두 0일이었습니다. "
        old_callout = f"**노후 창호(TDR {TDR_OLD:.2f} 가정)에서도 6개 시군 모두 0일**이었습니다. "
    else:
        old_summary = f"노후 창호(TDR {TDR_OLD:.2f} 가정)에서는 {josa(old_max['name'], '이', '가')} {old_max['old_risk_days']}일까지 늘었습니다. "
        old_callout = f"**노후 창호(TDR {TDR_OLD:.2f} 가정)에서는 {josa(old_max['name'], '이', '가')} {old_max['old_risk_days']}일**로 가장 많았고, "
    if rhcap_capped:
        rhcap_summary = f"실내 21℃ 기준 권장 습도 상한은 6개 시군 모두 일반 목표 상한 {fp(RH_CAP_CEILING)}로 계산됐습니다."
        rhcap_callout = f"실내 21℃ 기준 권장 습도 상한은 **6개 시군 모두 일반 목표 상한 {fp(RH_CAP_CEILING)}**입니다."
        rhcap_stat_note = f"6개 시군 모두 일반 목표 상한 {fp(RH_CAP_CEILING)} · 실내 21℃"
    else:
        rhcap_summary = f"실내 21℃ 기준 권장 습도 상한은 {fp(rhcap_min['rh_cap_std'])}~{fp(rhcap_max['rh_cap_std'])}입니다."
        rhcap_callout = f"실내 21℃ 기준 권장 습도 상한은 **{josa(rhcap_min['name'], '이', '가')} {fp(rhcap_min['rh_cap_std'])}**까지 낮아졌습니다."
        rhcap_stat_note = f"{rhcap_min['name']} · 실내 21℃ · 안전 여유 2℃"
    summary = (
        f"{KEYWORD_LINE}. "
        f"{start_d}~{end_d} {days}일간 경기 북부 6개 시군(의정부·양주·동두천·포천·철원·연천)의 실제 기온·습도 자료로 "
        f"이슬점, 추정 창 표면온도, 결로 위험일수, 권장 습도 상한, 환기 적기를 계산한 월간 리포트입니다. "
        f"표준 창호(TDR {TDR_STD:.2f}) 기준 결로 위험일은 {std_phrase}이었고, " +
        old_summary + rhcap_summary
    )
    tags = ["경기 북부", "결로", "습도", "이슬점", "월간 리포트", "의정부", "양주", "동두천", "포천", "철원", "연천"]

    L = []
    L.append("---")
    L.append(f'title: "{title}"')
    L.append(f"date: {ctx['publish_date']}")
    L.append('category: "침실 공기"')
    L.append("tags: [%s]" % ", ".join(f'"{t}"' for t in tags))
    L.append(f'summary: "{summary}"')
    L.append("featured: false")
    L.append('cover_no: "07"')
    L.append('cover_word: "결로·습도 지수"')
    L.append("order: 7")
    L.append("---")
    L.append("")

    # 한 줄 요약 callout
    L.append("> [!NOTE] 이번 호 결론")
    L.append(
        f"> {start_d}~{end_d} {days}일 동안 경기 북부 6개 시군의 **표준 창호(TDR {TDR_STD:.2f}) 기준 결로 위험일은 {std_phrase}**이었습니다. "
        + ("" if old_zero else ("그러나 " if std_all_zero else "한편 "))
        + old_callout
        + f"가장 추운 밤 {josa(coldest['name'], '의', '의')} 일 최저기온은 **{ft(coldest['tmin_abs'])}**였습니다. "
        + rhcap_callout
    )
    L.append("")

    # 제목의 질문(환기 문제 vs 단열 문제)에 이번 달 실측 기준으로 바로 답한다.
    L.append(
        f"**우리 집 창문 물방울은 왜 생길까요?** 결로는 실내 공기의 이슬점이 창 표면온도보다 높아질 때 생깁니다. "
        f"실내 21℃ 기준으로 습도 55%(목표 상한)의 이슬점은 {ft(ctx['td55'])}, 50%(목표 중앙)의 이슬점은 {ft(ctx['td50'])}입니다. "
        f"표준 창호(TDR {TDR_STD:.2f})는 습도 55% 기준 일 최저기온이 약 {ft(ctx['threshold_std'])} 아래로 내려갈 때, "
        f"노후 창호(TDR {TDR_OLD:.2f}) 가정은 습도 50% 기준 약 {ft(ctx['threshold_old'])} 아래로 내려갈 때 창 표면온도가 이슬점 아래로 내려갑니다. "
        f"같은 온도라도 실내 습도가 높거나 환기가 부족해도(환기 문제) 창틀에 물이 맺히고, 창호 단열이 약해 표면이 차가워도(단열 문제) 더 따뜻한 날부터 물방울이 생길 수 있습니다. "
        f"아침 창틀 물기를 닦고 침실 습도를 50% 안팎으로 낮춰 2~3일 지켜봤을 때 물방울이 줄면 습도·환기 쪽을, 습도를 낮춰도 추운 날 새벽에 계속 맺히면 창호 단열 쪽을 먼저 점검해 보세요."
    )
    L.append("")

    L.append(
        f"{ctx['year']}년 {ctx['month']}월호는 경기 북부 6개 시군의 최근 {days}일({start_d}~{end_d}) 실제 기상 자료를 같은 기준으로 계산한 "
        f"**{KEYWORD_LINE}** {ctx['issue_no_label']}입니다. 의정부·양주·동두천·포천·철원·연천의 대표 좌표에서 "
        f"일별 평균·최저기온과 상대습도, 시간별 기온을 조회해 **이슬점**, **추정 창 표면온도**, **결로 위험일수**, "
        f"**권장 습도 상한**, **환기 적기**를 지역별로 정리했습니다. 표와 그래프의 수치는 모두 실제 조회한 기상 자료에 "
        f"아래 산출식을 적용한 결과이고, 가정에 기댄 값은 본문과 캡션에 '가정'이라고 밝혔습니다."
    )
    L.append("")

    # stat-grid
    L.append('<div class="stat-grid">')
    L.append(f'<div class="stat"><span class="stat-label">가장 추운 밤</span><span class="stat-value">{ft(coldest["tmin_abs"])}</span><span class="stat-note">{coldest["name"]} 일 최저기온 · {md_date(coldest["tmin_abs_date"])}</span></div>')
    std_stat_note = (f"실내 21℃·55% · TDR {TDR_STD:.2f} · 6개 시군 모두" if std_uniform
                     else f"6개 시군 합계 · 지역별 {ctx['std_min']}~{ctx['std_max']}일 · 실내 21℃·55% · TDR {TDR_STD:.2f}")
    L.append(f'<div class="stat"><span class="stat-label">표준 창호 결로 위험일</span><span class="stat-value">{ctx["std_total"]}일</span><span class="stat-note">{std_stat_note}</span></div>')
    L.append(f'<div class="stat"><span class="stat-label">노후 창호 최다</span><span class="stat-value">{old_max["old_risk_days"]}일</span><span class="stat-note">{(f"6개 시군 모두 · 실내 21℃·50% · TDR {TDR_OLD:.2f} 가정" if old_zero else old_max["name"] + f" · 실내 21℃·50% · TDR {TDR_OLD:.2f} 가정")}</span></div>')
    L.append(f'<div class="stat"><span class="stat-label">권장 습도 상한</span><span class="stat-value">{fp(rhcap_min["rh_cap_std"])}</span><span class="stat-note">{rhcap_stat_note}</span></div>')
    L.append('</div>')
    L.append("")

    # 1. 한눈에
    L.append("## 1. 이번 달 한눈에 — 6개 시군 핵심 수치")
    L.append("")
    splits = ctx["month_splits"]
    if len(splits) >= 2:
        a, b = splits[0], splits[-1]
        delta = b["mean"] - a["mean"]
        split_sentence = (
            f"집계 기간은 {a['label']}({a['days']}일)과 {b['label']}({b['days']}일)로 나뉩니다. "
            f"6개 시군 평균기온은 {a['label']} {ft(a['mean'])}에서 {b['label']} {ft(b['mean'])}로 "
            f"{fm(abs(delta))}℃ {'높아졌습니다' if delta >= 0 else '낮아졌습니다'}."
        )
    else:
        g = splits[0]
        split_sentence = (
            f"집계 기간은 {g['label']}({g['days']}일)이며, 6개 시군 평균기온은 {ft(g['mean'])}입니다."
        )
    if ctx.get("norm_avg") is not None:
        nd = ctx["norm_avg"]
        norm_m = int(ctx["norm_month"].rstrip("월"))
        same = next((g for g in splits if int(g["key"][5:7]) == norm_m), None)
        ref = same["mean"] if same else statistics.mean(s["tmean"] for s in rs)
        ref_label = same["label"] if same else "집계 기간"
        gap = ref - nd
        if gap >= 1.0:
            norm_remark = f"{ref_label} 평균기온 {ft(ref)}는 {ctx['norm_month']} 평년 평균({ft(nd)})보다 {fm(gap)}℃ 높은 따뜻한 편이어서"
        elif gap <= -1.0:
            norm_remark = f"{ref_label} 평균기온 {ft(ref)}는 {ctx['norm_month']} 평년 평균({ft(nd)})보다 {fm(abs(gap))}℃ 낮은 추운 편이어서"
        else:
            norm_remark = f"{ref_label} 평균기온 {ft(ref)}는 {ctx['norm_month']} 평년 평균({ft(nd)})과 비슷한 편이어서"
        close_sentence = (
            f"{norm_remark}, 설계 기준 창호(TDR {TDR_STD:.2f})의 결로 위험일은 {std_phrase}이었습니다."
        )
    else:
        close_sentence = f"설계 기준 창호(TDR {TDR_STD:.2f})의 결로 위험일은 {std_phrase}이었습니다."
    L.append(
        f"이번 집계 기간은 {start_d}부터 {end_d}까지 {days}일입니다. {split_sentence} {close_sentence} "
        + ("노후 창호 가정(TDR {:.2f})에서도 결로 위험일은 6개 시군 모두 0일이었습니다. ".format(TDR_OLD) if old_zero else
           f"노후 창호 가정(TDR {TDR_OLD:.2f})에서는 추운 날 새벽을 중심으로 위험일이 나타났습니다. ")
        + f"가장 추운 날은 {coldest['name']}의 {compact_date(coldest['tmin_abs_date'])}로 일 최저기온 {ft(coldest['tmin_abs'])}였고, "
        f"평균기온이 가장 높은 곳은 {josa(warmest['name'], '으로', '로')} {ft(warmest['tmean'])}였습니다."
    )
    L.append("")
    L.append(f"**표 1. 6개 시군 기상 요약 (집계 기간 {days}일 실측)**")
    L.append("")
    has_norm = ctx.get("norm_col_label") is not None
    if has_norm:
        L.append(f"| 지역 | 평균기온 | 평균 최저기온 | 최한일 최저기온 | 평균 습도 | {ctx['norm_col_label']} |")
        L.append("| --- | --- | --- | --- | --- | --- |")
    else:
        L.append("| 지역 | 평균기온 | 평균 최저기온 | 최한일 최저기온 | 평균 습도 |")
        L.append("| --- | --- | --- | --- | --- |")
    for s in rs:
        row = (
            f"| {s['name']} | {ft(s['tmean'])} | {ft(s['tmin_mean'])} | {ft(s['tmin_abs'])} ({md_date(s['tmin_abs_date'])}) | "
            f"{fp(s['rh_mean'])} |"
        )
        if has_norm:
            row += f" {ft(s[ctx['norm_key']])} |"
        L.append(row)
    L.append("")
    L.append("**표 2. 지역별 결로·습도 지수 (실내 21℃ 기준)**")
    L.append("")
    L.append("| 지역 | 추정 창 표면온도 (최한일·TDR 0.28) | 권장 습도 상한 | 결로 위험일 (0.28·55%) | 노후 창호 위험일 (0.45·50%) | 환기 적기 |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for s in rs:
        L.append(
            f"| {s['name']} | {ft(s['surface_std_cold'])} | {fp(s['rh_cap_std'])} | {s['std_risk_days']}일 | "
            f"{s['old_risk_days']}일 | {s['vent_window']} |"
        )
    L.append("")
    norm_note = (
        f" {ctx['norm_col_label']}은 기상청 기후평년값(1991~2020)의 {ctx['norm_month']} 평균기온이며, 집계 기간이 {days}일이라 비교는 참고값입니다(연천은 인근 철원 관측지점 기준)."
        if has_norm else " 기상청 기후평년값(1991~2020)은 12월·1월 값만 수록해 이번 달 표에는 싣지 않았습니다."
    )
    L.append(
        '<p class="table-note">※ 기온·습도는 Open-Meteo Historical Weather API(ERA5 재분석)의 '
        f'{ctx["start"]}~{ctx["end"]} 일별 값입니다. 창 표면온도·권장 습도 상한·결로 위험일은 실내 21℃와 TDR 가정(0.28/0.45)으로 계산한 추정값입니다.'
        + norm_note + '</p>'
    )
    L.append("")

    # Figure 1: risk chart
    L.append('<figure class="infographic">')
    L.append(svg_risk_chart(ranked, ctx))
    L.append(
        f'<figcaption>{ctx["issue_label"]} 결로 위험일수입니다. 표준 창호(TDR {TDR_STD:.2f}·실내 55%)는 {std_phrase}이었고, '
        + (f'노후 창호 가정(TDR {TDR_OLD:.2f}·실내 50%)에서도 6개 시군 모두 0일이었습니다. ' if old_zero else
           f'노후 창호 가정(TDR {TDR_OLD:.2f}·실내 50%)에서는 {josa(old_max["name"], "이", "가")} {old_max["old_risk_days"]}일로 가장 많았습니다. ')
        + f'막대 옆 숫자는 결로 위험일수이며, 지역 이름 아래는 집계 기간 중 최한일 최저기온입니다.</figcaption>'
    )
    L.append('</figure>')
    L.append("")
    if old_zero:
        L.append(
            f"위 막대그래프처럼 이번 달은 표준·노후 시나리오 모두 6개 시군 결로 위험일이 {ctx['std_total']}일이었습니다. "
            f"일 최저기온이 약 {ft(ctx['threshold_old'])} 아래로 내려가는 날이 없었다는 뜻으로, 기온이 내려가는 다음 달에는 "
            f"노후 창호를 중심으로 위험일이 나타날 수 있습니다. 같은 추위라도 노후 창호의 단열 상태에 따라 실제 결로 위험이 크게 달라지므로, "
            f"창틀 물기와 습도계 숫자는 매일 확인하세요."
        )
    else:
        L.append(
            f"위 막대그래프를 보면 가장 추운 {josa(old_max['name'], '이', '가')} 노후 창호 가정에서 {old_max['old_risk_days']}일로 가장 많고, "
            f"{josa(old_min['name'], '이', '가')} {old_min['old_risk_days']}일로 가장 적었습니다. 최한일 최저기온은 "
            f"{old_max['name']} {ft(old_max['tmin_abs'])}, {old_min['name']} {ft(old_min['tmin_abs'])}로 {fm(abs(old_max['tmin_abs'] - old_min['tmin_abs']))}℃ 차이지만, "
            f"위험일은 일 최저기온이 약 {ft(ctx['threshold_old'])} 아래로 내려간 날의 수로 정해지기 때문에 날마다의 기온 분포에 따라 차이가 벌어집니다. "
            f"같은 추위라도 노후 창호의 단열 상태에 따라 실제 결로 위험이 크게 달라진다는 뜻입니다. "
            f"표준 창호 기준 위험일이 {std_phrase}이어도 방심하지 말아야 하는 이유는, 바깥이 -15℃ 안팎으로 내려가는 1월 한파에는 "
            f"설계 기준 창호도 위험 구간에 들어가기 때문입니다."
        )
    L.append("")

    # 2. 계산 방법
    L.append("## 2. 계산 방법 — 이슬점과 창 표면온도")
    L.append("")
    L.append(
        f"결로는 실내 공기의 **이슬점**이 창틀·창 유리 표면 온도보다 높아질 때 생깁니다. 이 리포트는 실내를 21℃로 두고 "
        f"습도 40%·45%·50%·55%·60%에서의 이슬점을 마그누스(Magnus) 공식으로 계산했습니다. 같은 21℃라도 습도가 45%에서 55%로 오르면 "
        f"이슬점은 {ft(ctx['dew45'])}에서 {ft(ctx['dew55'])}로 약 {fm(ctx['dew_gap'])}℃ 높아집니다."
    )
    L.append("")
    L.append("| 실내 21℃ 기준 상대습도 | 이슬점 | 의미 |")
    L.append("| --- | --- | --- |")
    for rh_v, label in [(40, "건조 구간"), (45, "목표 범위 하단"), (50, "목표 범위 중앙"), (55, "목표 범위 상단(권장 상한)"), (60, "결로·곰팡이 위험 구간")]:
        L.append(f"| {rh_v}% | {ft(dew_point(T_IN, rh_v))} | {label} |")
    L.append("")
    L.append(
        "창 표면온도는 국토교통부 「공동주택 결로 방지를 위한 설계기준」에서 쓰는 **온도차이비율(TDR)** 로 추정합니다. "
        "TDR은 (실내온도 − 표면온도) ÷ (실내온도 − 실외온도)이며, 작을수록 표면이 따뜻하다는 뜻입니다. 이 리포트는 다음 두 시나리오를 씁니다."
    )
    L.append("")
    L.append(
        f"- **표준 창호(TDR {TDR_STD:.2f})**: 설계기준의 중부2 지역(설정 실외온도 -15℃) 창틀·창짝 TDR 기준값(PVC 창, 알루미늄 창은 0.33)입니다. "
        f"경기 북부 6개 시군과 철원은 행정구역상 중부1 지역(설정 실외온도 -20℃)으로 창틀·창짝 기준이 0.25(알루미늄 0.30)로 더 엄격합니다. "
        f"TDR {TDR_STD:.2f}은 중부1 기준(0.25)보다 표면이 차가워지는 쪽으로 가정한 값이라, 설계기준을 지킨 중부1 창호보다 위험을 조금 크게 봅니다."
    )
    L.append(
        f"- **노후 창호(TDR {TDR_OLD:.2f})**: 설계기준을 충족하지 못하는 노후 창호·홑창·단열이 약한 외벽 모서리를 가정한 시나리오입니다."
    )
    L.append("")
    L.append(
        f"식은 **창 표면온도 = 21 − TDR × (21 − 바깥기온)** 입니다. 바깥기온은 그날 가장 추운 **일 최저기온**을 써서, "
        f"하루 중 결로가 가장 잘 생기는 새벽 시간대를 기준으로 삼았습니다. **결로 위험일**은 이렇게 계산한 표면온도가 실내 이슬점과 같거나 낮은 날로 셌습니다. "
        f"표준 창호는 습도 55%(목표 상한) 기준, 노후 창호는 50%(목표 중앙) 기준입니다. 이 가정에서 표준 창호(55%)의 위험 기준은 일 최저기온이 약 {ft(ctx['threshold_std'])}, "
        f"노후 창호(50%)는 약 {ft(ctx['threshold_old'])} 아래로 내려가는 날입니다. **권장 습도 상한**은 가장 추운 날의 추정 표면온도보다 이슬점이 "
        f"2℃ 이상 낮게 유지되는 최대 상대습도(21℃)이며, 일반 목표 상한 55%를 넘지 않게 잡았습니다."
    )
    L.append("")

    # Figure 2: RH cap chart
    L.append('<figure class="infographic">')
    L.append(svg_rh_cap_chart(ranked, ctx))
    L.append(
        f'<figcaption>실내 21℃에서 가장 추운 날 새벽의 추정 창 표면온도보다 이슬점을 2℃ 이상 낮게 유지하는 권장 습도 상한입니다. '
        f'표준 창호 기준으로는 {fp(rhcap_min["rh_cap_std"])}~{fp(rhcap_max["rh_cap_std"])}로 일반 목표 상한 55%보다 조금 낮고, '
        f'노후 창호 가정에서는 {fp(ctx["rh_cap_old_min"])}~{fp(ctx["rh_cap_old_max"])}까지 낮춰야 합니다.</figcaption>'
    )
    L.append('</figure>')
    L.append("")

    # 3. 지역별 맞춤 요약
    L.append("## 3. 지역별 맞춤 요약")
    L.append("")
    L.append(
        "가장 결로 위험이 큰 지역부터 순서대로 정리했습니다. 각 지역의 최한일 최저기온, 추정 창 표면온도, "
        "권장 습도 상한, 결로 위험일수, 환기 적기를 묶어 실천 포인트를 적었습니다."
    )
    L.append("")
    for rank, s in enumerate(ranked, start=1):
        L.append(
            f"### {rank}. {s['name']} — 최한일 {fth(s['tmin_abs'])}({md_date(s['tmin_abs_date'])}), "
            f"노후 창호 위험일 {s['old_risk_days']}일"
        )
        L.append("")
        cold_day = compact_date(s["tmin_abs_date"])
        L.append(
            f"{josa(s['name'], '은', '는')} 이번 {days}일 평균기온 {ft(s['tmean'])}, 평균 최저기온 {ft(s['tmin_mean'])}였고, "
            f"가장 추운 날은 {cold_day}로 일 최저기온이 {ft(s['tmin_abs'])}까지 내려갔습니다. "
            f"이날 새벽 추정 창 표면온도는 표준 창호(TDR {TDR_STD:.2f}) {ft(s['surface_std_cold'])}, "
            f"노후 창호(TDR {TDR_OLD:.2f}) {ft(s['surface_old_cold'])}입니다. "
            f"최한일 최저기온 기준으로 6개 시군 중 {('가장 추운' if ctx['cold_rank'][s['name']] == 1 else str(ctx['cold_rank'][s['name']]) + '번째로 추운')} 지역입니다."
        )
        L.append("")
        L.append(
            f"- **결로 위험일**: 표준 창호(21℃·55%) {s['std_risk_days']}일, 노후 창호 가정(21℃·50%) {s['old_risk_days']}일 "
            f"(노후 45% 기준 {s['old_risk_days_45']}일)"
        )
        std_margin = s['surface_std_cold'] - ctx['td55']
        margin_txt = (f"{fm(std_margin)}℃" if std_margin >= 0
                      else f"{fm(std_margin)}℃(최한일 새벽 표면온도가 이슬점보다 {fm(abs(std_margin))}℃ 낮음)")
        L.append(
            f"- **권장 습도 상한**: 표준 창호 {fp(s['rh_cap_std'])}, 노후 창호 가정 {fp(s['rh_cap_old'])} · "
            f"**결로 안전 여유**(최한일·표준·55%) {margin_txt}"
        )
        L.append(
            f"- **환기·취약 시간**: 환기 적기 {s['vent_window']}(평균 {ft(s['vent_mean_temp'])}), "
            f"가장 추운 시각 {s['cold_window']}(평균 {ft(s['cold_hour_temp'])}) · 외기 절대습도 {fm(s['out_ah'])} g/m³"
        )
        L.append("")
        L.append(region_advice(s))
        L.append("")

    # 4. 환기 타이밍
    L.append("## 4. 환기 타이밍 — 언제, 얼마나")
    L.append("")
    L.append(
        f"{days}일 시간별 기온을 시간대별로 평균 내면, 6개 시군 모두 **{ctx['vent_window_common']}**가 가장 따뜻하고 "
        f"**{ctx['cold_window_common']}**가 가장 춥습니다. 실내 21℃·50% 공기의 절대습도는 약 {fm(ctx['ah_in'])} g/m³인데, "
        f"이번 달 외기 평균 절대습도는 {fm(ctx['ah_min'])}~{fm(ctx['ah_max'])} g/m³로 실내의 절반 안팎입니다. "
        f"바깥 공기가 건조하므로 낮에 맞통풍하면 실내에 갇힌 수분을 빼낼 수 있습니다."
    )
    L.append("")
    L.append("| 지역 | 환기 적기(3시간) | 그 시간 평균기온 | 결로 취약 시각 | 최저 시각 평균기온 | 외기 절대습도 |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for s in rs:
        L.append(
            f"| {s['name']} | {s['vent_window']} | {ft(s['vent_mean_temp'])} | {s['cold_window']} | "
            f"{ft(s['cold_hour_temp'])} | {fm(s['out_ah'])} g/m³ |"
        )
    L.append("")
    L.append(
        f"환기는 하루 2~3회, 한 번에 5~10분 맞통풍이 기준입니다. 한파 날에는 3~5분으로 줄여 자주 열고, 환기 직후 난방으로 20~22℃를 회복하세요. "
        f"아침에 일어나면 창틀 물기를 마른 행주로 바로 닦고, 커튼·가구는 벽에서 10cm 이상 띄웁니다. "
        f"시간대별 기온 그래프는 시간별 실측 기온을 {days}일 평균한 값이며, 실제 가장 따뜻한 시간은 날씨에 따라 1~2시간 달라질 수 있습니다."
    )
    L.append("")

    # 5. 중간 전환 블록 (실측 수치 연동 · 과장/단정·가격/코웨이 언급 없음)
    L.append(f"## 5. {MID_BLOCK_HEADING}")
    L.append("")
    rhcap_phrase = (f"6개 시군 모두 {fp(RH_CAP_CEILING)}" if rhcap_capped
                    else f"{fp(rhcap_min['rh_cap_std'])}~{fp(rhcap_max['rh_cap_std'])}")
    below_ceiling = [s for s in rs if s["rh_cap_std"] < RH_CAP_CEILING - 1e-9]
    if old_zero:
        mid_old_sentence = f"노후 창호(TDR {TDR_OLD:.2f}) 가정에서도 6개 시군 모두 0일이었습니다. "
    else:
        mid_old_sentence = (
            f"노후 창호(TDR {TDR_OLD:.2f}) 가정에서는 {josa(old_max['name'], '이', '가')} {old_max['old_risk_days']}일로 가장 많았고, "
            f"{josa(old_min['name'], '이', '가')} {old_min['old_risk_days']}일이었습니다. "
        )
    if rhcap_capped:
        mid_rh_sentence = f"실내 21℃ 기준 권장 습도 상한은 6개 시군 모두 일반 목표 상한 {fp(RH_CAP_CEILING)}로 계산됐습니다. "
    elif below_ceiling:
        mid_rh_sentence = (
            f"실내 21℃ 기준 권장 습도 상한은 {rhcap_phrase}로, "
            + (f"6개 시군 모두가 " if len(below_ceiling) == len(rs) else f"6개 시군 중 {len(below_ceiling)}곳이 ")
            + f"일반 목표 상한 {fp(RH_CAP_CEILING)}보다 낮게 계산됐습니다. "
        )
    else:
        mid_rh_sentence = f"실내 21℃ 기준 권장 습도 상한은 {rhcap_phrase}였습니다. "
    L.append(
        f"이번 달 {start_d}~{end_d} {days}일 실측에서 표준 창호(TDR {TDR_STD:.2f}) 기준 결로 위험일은 {std_phrase}이었습니다. "
        + mid_old_sentence + mid_rh_sentence +
        f"가장 추운 밤 {josa(coldest['name'], '의', '의')} 일 최저기온은 {ft(coldest['tmin_abs'])}였습니다. "
        f"환기와 습도 관리만으로 창틀 물기가 잦아들지 않는다면, 수분이 매트리스 안쪽까지 내려갔는지 아래 3가지 신호를 먼저 확인해 보세요."
    )
    L.append("")
    L.append(
        f"1. **창틀 물방울이 반복되고, 침실 습도가 권장 상한을 넘습니다** — 아침마다 창틀·창 유리에 물방울(겨울에는 성에)이 맺히고, "
        f"침대 머리맡 온습도계가 이번 달 권장 상한({rhcap_phrase})을 넘는 날이 이어지는 경우입니다. "
        f"창틀에 맺힌 물기는 커튼·벽지·침대 가장자리로 흘러내리기 쉬우니, 먼저 침실 습도를 50% 안팎으로 낮추고 창틀 물기는 아침에 바로 닦아 보세요."
    )
    L.append(
        "2. **매트리스가 바닥·벽에 밀착돼 프레임 아래 통풍이 되지 않습니다** — 매트리스가 바닥에 직접 닿아 있거나 벽·헤드보드에 붙어 있고, "
        "프레임 하단의 통기구·메쉬가 먼지로 막혀 있거나 가구와 벽 사이(5~10cm)에 공기가 지나갈 틈이 없는 상태입니다. "
        "자는 동안 몸에서 나온 수분이 빠져나가지 못하고 매트리스 밑면에 오래 머물 수 있으니, 매트리스를 세워 밑면 상태를 확인하고 프레임 아래 통풍 길을 만들어 주세요."
    )
    L.append(
        "3. **사용 8~10년이 지났거나, 같은 자리가 3cm 이상 꺼져 있습니다** — 매트리스를 8~10년 넘게 썼거나, 자주 자는 자리가 3cm 이상 꺼져 있거나, "
        "눌렀다 놓았을 때 천천히 돌아오거나, 밑면·프레임에 눅눅한 자국·냄새가 보이면 교체·점검 시기를 확인해 볼 신호입니다. "
        "소재와 사용 환경에 따라 달라 한 가지 신호만으로 단정하지 말고, 여러 신호가 겹치는지 함께 보세요."
    )
    L.append("")
    L.append(
        "세 가지 중 하나라도 해당하면 [매트리스·프레임 교체 시기 1분 체크](../replace-check/index.html)로 교체·점검 신호를 먼저 확인해 보세요. "
        "이 리포트의 수치는 일반적인 침실 환경 관리 참고값이며, 매트리스·프레임의 실제 상태는 제품과 사용 환경에 따라 다를 수 있습니다."
    )
    L.append("")

    # 6. 체크리스트
    L.append("## 6. 이번 달 우리 집 체크리스트")
    L.append("")
    L.append(
        f"1. [ ] **온습도계를 침대 머리맡 1m 높이에 둡니다.** 목표는 20~22℃, 45~55%. "
        + (f"이번 달 권장 상한은 6개 시군 모두 일반 목표 상한 {fp(RH_CAP_CEILING)}로 계산됐으니, 추운 날 새벽에는 50% 안팎으로 맞춥니다." if rhcap_capped else
           f"이번 달 권장 상한은 {fp(rhcap_min['rh_cap_std'])}~{fp(rhcap_max['rh_cap_std'])}였으니, 추운 날 새벽에는 50% 안팎으로 맞춥니다.")
    )
    L.append(
        f"2. [ ] **기상 앱에서 그날 일 최저기온을 확인합니다.** 일 최저기온이 {ft(ctx['threshold_old'])} 아래면 노후 창호 가정에서 "
        f"결로가 생길 수 있는 날, {ft(ctx['threshold_std'])} 아래면 표준 창호 기준 위험일입니다."
    )
    L.append("3. [ ] **아침 창틀·창 유리 물기는 마른 행주로 닦습니다.** 물기를 그대로 두면 창틀 곰팡이와 벽지 변색으로 이어집니다.")
    L.append(f"4. [ ] **환기는 {ctx['vent_window_common']}에 5~10분, 하루 2~3회.** 한파 날은 3~5분으로 짧게 자주 엽니다.")
    L.append("5. [ ] **가습기는 55%를 넘기지 않고, 제습기는 50~55%에서 멈추게 둡니다.** 습도계 숫자를 보고 켜고 끄세요.")
    L.append("")

    L.append("<!--AD_SLOT:in_article-->")
    L.append("")

    # 7. 함께 보면 좋은 도구와 글
    L.append("## 7. 함께 보면 좋은 도구와 글")
    L.append("")
    L.append(
        "우리 집 침실의 결로·곰팡이 위험도가 궁금하면 [30초 침실 결로·곰팡이 위험도 자가진단](../diagnosis/index.html)을, "
        "실내 온도·습도 숫자로 목표 습도와 환기 횟수를 계산하려면 [겨울 침실 적정 습도·환기 계산기](../humidity-calc/index.html)를 이용해 보세요. "
        "지역별 결로 대책은 [의정부 아파트 겨울 결로·곰팡이](uijeongbu-apartment-winter-condensation.html), "
        "[양주 전원주택·빌라 1층 침대 습기](yangju-house-first-floor-bed-moisture.html), "
        "[포천·동두천 아이 방 결로·곰팡이](pocheon-dongducheon-kids-room-condensation.html)에, "
        "아이 방 공기의 다섯 가지 기준은 [아이 방 습도·온도·TVOC·미세먼지 관리법](bedroom-humidity-air-quality.html)에 정리해 두었습니다."
    )
    L.append("")
    if ctx.get("prev_issue"):
        p = ctx["prev_issue"]
        L.append(f"지난 호: [{p['title']}]({p['href']}) — {p['date']} 발행.")
        L.append("")

    # 8. FAQ
    L.append("## 8. 자주 묻는 질문")
    L.append("")
    L.append('<div class="faq">')
    if std_all_zero:
        L.append(
            "<details><summary>표준 창호(TDR 0.28) 기준 결로 위험일이 0일이면 창틀 물기는 안 생기나요?</summary>"
            f"<p>설계 기준 창호(TDR {TDR_STD:.2f})라면 이번 {days}일의 가장 추운 밤({ft(coldest['tmin_abs'])})에도 추정 표면온도 "
            f"{ft(coldest['surface_std_cold'])}가 이슬점 {ft(ctx['td55'])}(21℃·55%)보다 낮지 않아 위험일은 0일이었습니다. "
            f"다만 바깥이 {ft(ctx['threshold_std'])} 아래로 내려가는 한파에는 표면온도가 이슬점 아래로 떨어지고, "
            + ("노후 창호·홑창·외벽 모서리는 기온이 더 내려가는 날에도 먼저 위험해집니다. " if old_zero else
               "노후 창호·홑창·외벽 모서리는 이번 달에도 위험일이 있었습니다. ")
            + "창틀 물기는 매일 확인하는 것이 안전합니다.</p></details>"
        )
    else:
        L.append(
            "<details><summary>표준 창호(TDR 0.28) 기준 결로 위험일은 며칠인가요?</summary>"
            f"<p>이번 {days}일 중 일 최저기온이 약 {ft(ctx['threshold_std'])} 아래로 내려간 날이 설계 기준 창호(TDR {TDR_STD:.2f})의 결로 위험일입니다. "
            f"이번 달은 {std_phrase}이었고, 가장 추운 밤 {josa(coldest['name'], '의', '의')} 일 최저기온 {ft(coldest['tmin_abs'])}에는 "
            f"추정 표면온도 {ft(coldest['surface_std_cold'])}가 이슬점 {ft(ctx['td55'])}(21℃·55%) 이하로 내려갔습니다. "
            f"바깥이 {ft(ctx['threshold_std'])} 아래로 내려가는 한파에는 설계 기준 창호도 위험 구간에 들어가므로, "
            "추운 날 새벽에는 습도를 50% 안팎으로 낮추고 창틀 물기를 매일 확인하는 것이 안전합니다.</p></details>"
        )
    if old_zero:
        faq2_answer = (
            f"<p>설계기준을 충족하지 못하는 노후 창호·홑창·단열이 약한 외벽 모서리를 가정한 시나리오입니다. 이번 달은 실내 21℃·50%에서도 "
            f"6개 시군 모두 결로 위험일이 0일이었지만, 일 최저기온이 약 {ft(ctx['threshold_old'])} 아래로 내려가는 날부터 노후 창호 가정에서는 "
            f"위험이 시작됩니다. 우리 집 창호가 오래됐다면 추운 날을 기준으로 습도를 관리하세요.</p></details>"
        )
    else:
        faq2_answer = (
            f"<p>설계기준을 충족하지 못하는 노후 창호·홑창·단열이 약한 외벽 모서리를 가정한 시나리오입니다. 같은 실내 21℃·50%라도 "
            f"노후 창호 가정에서는 {josa(old_max['name'], '이', '가')} {old_max['old_risk_days']}일, "
            f"{josa(old_min['name'], '이', '가')} {old_min['old_risk_days']}일의 결로 위험일이 있었습니다. "
            f"실제 위험은 창호 종류와 단열 상태에 따라 달라지므로, 우리 집 창호가 오래됐다면 노후 시나리오를 기준으로 습도를 관리하세요.</p></details>"
        )
    L.append(
        f"<details><summary>노후 창호(TDR {TDR_OLD:.2f}) 기준은 왜 따로 보나요?</summary>" + faq2_answer
    )
    if rhcap_capped:
        faq3_q = "<details><summary>권장 습도 상한이 6개 시군 모두 55%인데 45~55% 목표와 어떻게 다른가요?</summary>"
        faq3_a = (
            "<p>45~55%는 일반적인 쾌적·위생 관리 범위이고, 권장 습도 상한은 가장 추운 날 새벽의 창 표면온도에서 이슬점을 2℃ 낮게 유지하는 최대 습도입니다. "
            "이번 달은 6개 시군 모두 일반 상한 55%로 계산됐습니다. 평소에는 45~50%, 추운 날 새벽에는 50% 안팎을 권합니다.</p></details>"
        )
    else:
        faq3_q = f"<details><summary>권장 습도 상한이 {fp(rhcap_min['rh_cap_std'])}~{fp(rhcap_max['rh_cap_std'])}라는데 45~55% 목표와 어떻게 다른가요?</summary>"
        faq3_a = (
            "<p>45~55%는 일반적인 쾌적·위생 관리 범위이고, 권장 습도 상한은 가장 추운 날 새벽의 창 표면온도에서 이슬점을 2℃ 낮게 유지하는 최대 습도입니다. "
            f"이번 달 6개 시군의 표준 창호 기준 상한은 {fp(rhcap_min['rh_cap_std'])}~{fp(rhcap_max['rh_cap_std'])}로 일반 상한 55%보다 조금 낮았습니다. "
            "평소에는 45~50%, 추운 날 새벽에는 50% 안팎을 권합니다.</p></details>"
        )
    L.append(faq3_q + faq3_a)
    L.append(
        "<details><summary>환기는 언제 하는 게 좋나요?</summary>"
        f"<p>이번 {days}일 시간별 기온을 보면 6개 시군 모두 {ctx['vent_window_common']}가 가장 따뜻하고 {ctx['cold_window_common']}가 가장 추웠습니다. "
        f"낮 {ctx['vent_window_common']}에 하루 2~3회, 5~10분 맞통풍이 좋고 한파 날에는 3~5분으로 줄여 자주 엽니다. "
        f"환기 직후에는 난방으로 20~22℃를 회복하세요.</p></details>"
    )
    L.append(
        "<details><summary>이 데이터는 어디서 왔고 다음 호는 언제 나오나요?</summary>"
        f"<p>Open-Meteo Historical Weather API(ERA5 재분석)에서 6개 시군 대표 좌표의 {ctx['start']}~{ctx['end']} 일별·시간별 기온과 상대습도를 조회해 계산했습니다. "
        f"창 표면온도와 권장 습도 상한은 실내 21℃와 TDR 가정에 따른 추정값입니다. 이 리포트는 매월 1일 발행하며 전월 실측 자료를 집계합니다.</p></details>"
    )
    L.append('</div>')
    L.append("")

    # 9. 데이터 출처와 산출 기준
    L.append("## 9. 데이터 출처와 산출 기준")
    L.append("")
    L.append(
        f"- **기상 실측 자료**: Open-Meteo Historical Weather API(ERA5 재분석 격자, archive-api.open-meteo.com) — "
        f"조회 기간 {ctx['start']}~{ctx['end']}({days}일), 일별 평균·최저·최고기온·평균 상대습도, 시간별 기온·상대습도. "
        f"조회 시각 {ctx['fetched_at']} KST."
    )
    L.append(
        "- **대표 좌표(Open-Meteo Geocoding API 확인)**: " + " · ".join(
            f"{s['name']} {s['lat']}, {s['lon']} → 격자 {s['grid_lat']}, {s['grid_lon']} (해발 {s['elevation']:.0f}m)"
            for s in rs
        )
    )
    L.append(
        "- **기후평년값**: 기상청 기후평년값(1991~2020) — 12월 평균기온 " + ", ".join(
            f"{s['name']} {ft(s['norm_dec'])}" for s in rs
        ) + " (연천은 인근 철원 관측지점 95 기준). 1월 평균기온은 " + ", ".join(
            f"{s['name']} {ft(s['norm_jan'])}" for s in rs
        ) + "."
    )
    L.append(
        "- **설계기준**: 국토교통부 「공동주택 결로 방지를 위한 설계기준」(국토교통부고시 제2026-332호) — 중부1(-20℃) 창틀·창짝 TDR 0.25(알루미늄 0.30), "
        "중부2(-15℃) 0.28(알루미늄 0.33). 이 리포트는 0.28(중부2 기준)을 표준 가정으로, 0.45를 노후 창호 가정으로 사용했습니다."
    )
    L.append(
        "- **산출식**: 이슬점 Magnus-Tetens(Td = 243.12·α ÷ (17.62 − α), α = ln(RH/100) + 17.62·T ÷ (243.12 + T)); "
        "창 표면온도 T_s = 21 − TDR × (21 − 일 최저기온); 절대습도 e = RH/100 × 6.112 × exp(17.62·T ÷ (243.12 + T))."
    )
    L.append(
        "- **한계**: ERA5 재분석은 약 11km 격자 자료로 실제 관측소·우리 집 앞 기온과 1~2℃ 차이가 날 수 있습니다. "
        "창 표면온도는 TDR 가정에 따른 추정값이며 창호 종류·단열·바람·커튼·난방 방식에 따라 달라집니다. "
        "이 글은 일반적인 환경 관리 정보이며 의학적 진단이나 치료를 대신하지 않습니다."
    )
    L.append("")
    L.append("> [!NOTE] 꼭 기억하세요")
    L.append(
        f"> 이 리포트의 수치는 집계 기간({start_d}~{end_d})의 실제 기상 자료와 명시된 가정으로 계산한 참고값입니다. "
        f"우리 집 창틀에 물기가 보이면 습도계로 45~55%를 확인하고, 아침에 물기를 닦고, {ctx['vent_window_common']}에 짧게 환기하세요. "
        f"곰팡이나 피부·호흡기 증상이 계속되면 의료진과 상담하세요."
    )
    L.append("")

    # ── 하단 CTA: 자가진단 페이지(진단 A안) → 구글폼 4칸 직결 · UTM 고정 ──
    L.append(
        '<section class="cta-banner" aria-label="우리 집 매트리스·침실 30초 무료 점검">'
        '<div class="cta-inner">'
        '<div class="cta-copy">'
        '<span class="cta-eyebrow">무료 자가진단 · 30초</span>'
        '<h2>우리 집 창문 물방울, 침실 안쪽까지 번졌는지 30초로 확인하세요</h2>'
        '<p>아침마다 창틀 물기가 반복된다면 습도·환기뿐 아니라 매트리스 하단 통풍까지 함께 무너져 있는 경우가 있습니다. '
        '6문항 결로·곰팡이 위험도 자가진단으로 우리 집 위험 등급과 맞춤 실천 팁 3가지를 확인한 뒤, 필요할 때만 무료 점검으로 이어지세요.</p>'
        '<p class="cta-note">응답은 서버로 전송·저장되지 않고, 결과는 지금 보고 있는 브라우저에서만 계산됩니다.</p>'
        '</div>'
        '<div class="cta-action">'
        f'<a class="btn btn-cta" href="{DIAGNOSIS_CTA_URL}" target="_blank" rel="noopener">{DIAGNOSIS_CTA_LABEL} {ARROW_SVG}</a>'
        '<span class="cta-sub">새 창에서 진단 페이지가 열립니다</span>'
        '</div>'
        '</div></section>'
    )
    L.append("")
    return "\n".join(L)


def region_advice(s: dict) -> str:
    """지역별 데이터 기반 실천 조언 한 단락."""
    name = s["name"]
    hint = s["hint"]
    if s["old_risk_days"] >= 7:
        lead = (
            f"노후 창호·홑창·단열이 약한 집이라면 실내 50%만 넘어도 창틀에 물방울이 맺힐 수 있는 날이 이번 달에 {s['old_risk_days']}일 있었습니다. "
            f"새벽에는 45% 안팎으로 낮추고 아침에 바로 닦아 주세요."
        )
    elif s["old_risk_days"] >= 5:
        lead = "추운 날 새벽에는 습도를 50% 아래로 낮추고, 창틀 물기를 확인하세요."
    else:
        lead = "습도가 55%를 넘는 날에는 창틀 물기를 확인하세요."
    return f"{lead} {hint}"


# ── main ────────────────────────────────────────────────────────────────────
def previous_month_range(issue_yyyymm: str) -> tuple[str, str]:
    y, m = int(issue_yyyymm[:4]), int(issue_yyyymm[5:7])
    end_of_prev = date(y, m, 1) - timedelta(days=1)
    start_of_prev = end_of_prev.replace(day=1)
    return start_of_prev.isoformat(), end_of_prev.isoformat()


def main() -> int:
    ap = argparse.ArgumentParser(description="경기 북부 6개 시군 월간 결로·습도 지수 리포트 생성")
    ap.add_argument("--issue", default=datetime.now(KST).strftime("%Y-%m"),
                    help="호수 연월 YYYY-MM (기본: 이번 달)")
    ap.add_argument("--publish-date", default=datetime.now(KST).strftime("%Y-%m-%d"),
                    help="글 발행일 YYYY-MM-DD (기본: 오늘, 슬러그 접두어)")
    ap.add_argument("--start", default=None, help="집계 시작일 YYYY-MM-DD (기본: 호수의 전월 1일)")
    ap.add_argument("--end", default=None, help="집계 종료일 YYYY-MM-DD (기본: 호수의 전월 말일)")
    ap.add_argument("--slug", default=None,
                    help="글 슬러그 (기본: northern-gyeonggi-condensation-index-YYYYMM)")
    ap.add_argument("--force", action="store_true", help="같은 슬러그 글 파일이 있어도 덮어쓴다")
    ap.add_argument("--no-cards", action="store_true", help="CARDS 추가·카드 PNG 생성을 생략")
    ap.add_argument("--no-build", action="store_true", help="build.py를 실행하지 않는다")
    ap.add_argument("--json-out", default=None, help="계산 결과 JSON 저장 경로(기본: data/climate/{issue}-report.json)")
    ap.add_argument("--refresh-data", action="store_true",
                    help="이미 받아 둔 원시 응답 캐시(data/climate/raw)를 무시하고 다시 조회한다")
    args = ap.parse_args()

    issue = args.issue
    if len(issue) != 7 or issue[4] != "-":
        raise SystemExit("--issue 는 YYYY-MM 형식이어야 합니다.")
    year, month = int(issue[:4]), int(issue[5:7])
    issue_yyyymm = f"{year:04d}{month:02d}"

    if args.start and args.end:
        start, end = args.start, args.end
    elif not args.start and not args.end:
        start, end = previous_month_range(issue)
    else:
        raise SystemExit("--start 와 --end 는 함께 지정하세요.")

    publish_date = args.publish_date
    if len(publish_date) != 10:
        raise SystemExit("--publish-date 는 YYYY-MM-DD 형식이어야 합니다.")

    post_slug = f"northern-gyeonggi-condensation-index-{issue_yyyymm}"
    post_path = POSTS_DIR / f"{publish_date}-{post_slug}.md"
    if post_path.exists() and not args.force:
        raise SystemExit(f"이미 글 파일이 있습니다: {post_path} (덮어쓰려면 --force)")

    print(f"[fetch] Open-Meteo archive {start} ~ {end} · 6개 시군")
    fetched_at = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    raw_dir = DATA_DIR / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    stats = []
    raw_fetched_at = None
    for ri, region in enumerate(REGIONS):
        cache_path = raw_dir / f"{issue_yyyymm}-{region['key']}.json"
        if cache_path.exists() and not args.refresh_data:
            raw = json.loads(cache_path.read_text(encoding="utf-8"))
            source = "cache"
        else:
            if ri > 0:
                time.sleep(1.2)
            raw = fetch_region(region, start, end)
            raw["_fetched_at_kst"] = fetched_at
            raw["_request"] = {"start": start, "end": end, "lat": region["lat"], "lon": region["lon"]}
            cache_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
            source = "api"
        if raw.get("_fetched_at_kst") and raw_fetched_at is None:
            raw_fetched_at = raw["_fetched_at_kst"]
        stats.append(compute_stats(region, raw, start, end))
        print(f"  - {region['name']}: done ({source}; grid {raw.get('latitude')}, {raw.get('longitude')}, {raw.get('elevation')}m)")
    if raw_fetched_at:
        fetched_at = raw_fetched_at  # 캐시를 쓴 경우에도 실제 조회 시각을 쓴다

    n_days = stats[0]["n_days"]
    if any(s["n_days"] != n_days for s in stats):
        raise RuntimeError("지역별 유효 일수가 달라 중단합니다.")

    # 정렬: 노후 창호 위험일수 내림차순 → 최한일 최저기온 오름차순 → 이름
    ranked = sorted(stats, key=lambda s: (-s["old_risk_days"], s["tmin_abs"], s["name"]))
    cold_order = sorted(stats, key=lambda s: s["tmin_abs"])
    cold_rank = {s["name"]: i + 1 for i, s in enumerate(cold_order)}

    td55 = dew_point(T_IN, RH_HIGH)
    td50 = dew_point(T_IN, RH_MID)
    td45 = dew_point(T_IN, RH_LOW)
    coldest = min(stats, key=lambda s: s["tmin_abs"])
    warmest = max(stats, key=lambda s: s["tmean"])
    old_max = ranked[0]
    old_min = ranked[-1]
    rhcap_min = min(stats, key=lambda s: s["rh_cap_std"])
    rhcap_max = max(stats, key=lambda s: s["rh_cap_std"])

    # 무여유(안전 여유 0℃) 상한: 참고용
    nomargin = [rh_for_dew_point(T_IN, s["surface_std_cold"]) for s in stats]

    # 직전 호(있다면) 링크
    prev_issue = None
    prev_candidates = sorted(
        p for p in POSTS_DIR.glob("*-northern-gyeonggi-condensation-index-*.md") if p != post_path
    )
    if prev_candidates:
        prev_path = prev_candidates[-1]
        prev_text = prev_path.read_text(encoding="utf-8")
        prev_title = prev_path.stem
        for line in prev_text.splitlines():
            if line.startswith("title:"):
                prev_title = line.split(":", 1)[1].strip().strip('"')
                break
        prev_issue = {
            "title": prev_title,
            "href": prev_path.stem.replace(f"{prev_path.stem[:10]}-", "") + ".html",
            "date": prev_path.stem[:10],
        }

    # 월별 구간 평균(전 지역 평균)
    month_keys = sorted({g["key"] for s in stats for g in s["month_groups"]})
    month_splits = []
    for key in month_keys:
        gs = [g for s in stats for g in s["month_groups"] if g["key"] == key]
        first = min(g["first_day"] for g in gs)
        last = max(g["last_day"] for g in gs)
        days_g = max(g["days"] for g in gs)
        mi = int(key[5:7])
        label = f"{mi}월 전체" if (first == 1 and days_g >= 28) else f"{mi}월 {first}~{last}일"
        month_splits.append({
            "key": key, "label": label, "days": days_g, "first": first, "last": last,
            "mean": statistics.mean(g["mean"] for g in gs),
        })

    # 평년 비교: 집계 기간이 속한 달(종료일 기준)이 12월·1월일 때만
    data_month = int(end[5:7])
    if data_month == 12:
        norm_key, norm_col_label = "norm_dec", "12월 평년"
    elif data_month == 1:
        norm_key, norm_col_label = "norm_jan", "1월 평년"
    else:
        norm_key, norm_col_label = None, None
    norm_avg = statistics.mean(s[norm_key] for s in stats) if norm_key else None

    vent_counts: dict[str, int] = {}
    cold_counts: dict[str, int] = {}
    for s in stats:
        vent_counts[s["vent_window"]] = vent_counts.get(s["vent_window"], 0) + 1
        cold_counts[s["cold_window"]] = cold_counts.get(s["cold_window"], 0) + 1
    vent_common = max(vent_counts, key=lambda k: (vent_counts[k], k))
    cold_common = max(cold_counts, key=lambda k: (cold_counts[k], k))

    std_days = [s["std_risk_days"] for s in stats]
    std_total = sum(std_days)
    std_min, std_max = min(std_days), max(std_days)
    std_uniform = len(set(std_days)) == 1
    std_all_zero = std_total == 0
    std_phrase = (f"6개 시군 모두 {std_total}일" if std_uniform
                  else f"6개 시군 합계 {std_total}일(지역별 {std_min}~{std_max}일)")

    ctx = {
        "issue": issue, "issue_yyyymm": issue_yyyymm,
        "issue_label": f"{year}년 {month}월호",
        "issue_no_label": "창간호" if not prev_issue else ("%d번째 호" % (len(prev_candidates) + 1)),
        "year": year, "month": month,
        "publish_date": publish_date,
        "start": start, "end": end, "days": n_days,
        "start_dot": dot_date(start), "end_dot": dot_date(end),
        "fetched_at": fetched_at,
        "regions": stats, "ranked": ranked,
        "cold_rank": cold_rank,
        "coldest": coldest, "warmest": warmest,
        "old_max": old_max, "old_min": old_min,
        "rhcap_min": rhcap_min, "rhcap_max": rhcap_max,
        "rh_cap_old_min": min(s["rh_cap_old"] for s in stats),
        "rh_cap_old_max": max(s["rh_cap_old"] for s in stats),
        "rh_cap_nomargin_min": min(nomargin),
        "rh_cap_nomargin_max": max(nomargin),
        "std_total": std_total, "std_min": std_min, "std_max": std_max,
        "std_uniform": std_uniform, "std_all_zero": std_all_zero, "std_phrase": std_phrase,
        "td45": td45, "td50": td50, "td55": td55,
        "dew45": td45, "dew50": td50, "dew55": td55,
        "dew_gap": td55 - td45,
        "threshold_std": T_IN - (T_IN - td55) / TDR_STD,
        "threshold_old": T_IN - (T_IN - td50) / TDR_OLD,
        "ah_in": absolute_humidity(T_IN, RH_MID),
        "ah_min": min(s["out_ah"] for s in stats),
        "ah_max": max(s["out_ah"] for s in stats),
        "month_splits": month_splits,
        "norm_col_label": norm_col_label,
        "norm_key": norm_key,
        "norm_month": f"{data_month}월",
        "norm_avg": norm_avg,
        "vent_window_common": vent_common,
        "cold_window_common": cold_common,
        "prev_issue": prev_issue,
    }

    md = build_markdown(ctx)
    post_path.write_text(md, encoding="utf-8")
    print(f"[post] {post_path.relative_to(ROOT)} ({len(md)} bytes)")

    # 카드뉴스
    issue_seq = len([p for p in POSTS_DIR.glob("*-northern-gyeonggi-condensation-index-*.md") if p != post_path]) + 1
    card = {
        "accent": "#35688a", "accent2": "#4b82a8", "soft": "#d9e6f2",
        "kicker": f"MONTHLY {issue_seq:02d} · {KEYWORD_LINE}",
        "category": "침실 공기",
        "title": "우리 집 창문 물방울,\n환기 문제일까 단열 문제일까?",
        "subtitle": f"경기 북부 {month}월 기준 · 의정부·양주·동두천·포천·철원·연천 실측 {n_days}일",
        "metrics": [
            ((f"{ctx['std_total']}일", f"표준 창호(TDR {TDR_STD:.2f}) 위험일") if ctx["std_uniform"]
             else (f"{ctx['std_total']}일", f"표준 창호 위험일 합계 · 지역별 {ctx['std_min']}~{ctx['std_max']}일")),
            (f"{old_max['old_risk_days']}일", f"노후 창호 최다 · {old_max['name']}"),
            (fp(rhcap_min["rh_cap_std"]), f"{rhcap_min['name']} 권장 습도 상한"),
        ],
    }
    if not args.no_cards:
        upsert_card(post_slug, card, run_cards_script=True)

    # JSON 저장
    json_out = Path(args.json_out) if args.json_out else DATA_DIR / f"{issue_yyyymm}-report.json"
    json_out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "issue": issue,
        "publish_date": publish_date,
        "period": {"start": start, "end": end, "days": n_days},
        "fetched_at_kst": fetched_at,
        "source": {
            "api": API_URL,
            "dataset": "Open-Meteo Historical Weather API (ERA5 reanalysis)",
            "timezone": "Asia/Seoul",
            "geocoding": "Open-Meteo Geocoding API (2026-12-19 확인)",
            "normals": "기상청 기후평년값 1991~2020",
            "design_standard": "국토교통부 공동주택 결로 방지를 위한 설계기준(국토교통부고시 제2026-332호)",
        },
        "assumptions": {
            "t_indoor_c": T_IN, "tdr_std": TDR_STD, "tdr_old": TDR_OLD,
            "rh_low": RH_LOW, "rh_mid": RH_MID, "rh_high": RH_HIGH,
            "safety_margin_c": SAFETY_MARGIN, "rh_cap_ceiling": RH_CAP_CEILING,
            "dew_point_c": {"45%": td45, "50%": td50, "55%": td55},
            "threshold_tmin_c": {"std_55": ctx["threshold_std"], "old_50": ctx["threshold_old"]},
        },
        "regions": stats,
        "ranking": [s["name"] for s in ranked],
        "post": {
            "slug": post_slug,
            "path": str(post_path.relative_to(ROOT)),
            "url": f"{SITE_URL}/posts/{post_slug}.html",
            "card_png": f"{SITE_URL}/assets/cards/{post_slug}.png",
        },
        "card": card,
    }
    json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[json] {json_out.relative_to(ROOT) if json_out.is_relative_to(ROOT) else json_out}")

    if not args.no_build:
        res = subprocess.run([sys.executable, str(BUILD_SCRIPT)], cwd=str(ROOT), capture_output=True, text=True)
        print(res.stdout.strip())
        if res.returncode != 0:
            raise RuntimeError("build.py 실패: " + (res.stderr or ""))

    print("[done] post:", f"{SITE_URL}/posts/{post_slug}.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
