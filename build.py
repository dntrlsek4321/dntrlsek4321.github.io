#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
박상면의 수면·공간환경 연구소 — static site generator (Python standard library only)

사용법:
    python3 build.py            # posts/*.md 를 읽어 정적 사이트 전체를 다시 생성
    python3 build.py --check    # 빌드 후 결과 파일 목록과 요약만 출력(+ 외부 핵심 링크 302 도착지 검증 WARN)
    python3 build.py --check --strict-links   # 제휴·외부 링크 오염·404/410·리다이렉트 루프 시 실패(exit 1)
                                # --no-link-check 로 네트워크 검사만 생략

자동화 흐름:
    1) posts/ 폴더에 새 마크다운 글을 추가 (front matter: title, date, category, tags, summary ...)
    2) python3 build.py
    3) git add -A && git commit -m "..." && git push   (또는 ./publish.sh "메시지")

코드 잠금(1.2): build.py 와 scripts/blog_push_git_data.py 는 `/tmp/blog_build_push.lock` 에 fcntl.flock
배타 락을 잡고 직렬화한다(병렬 빌드·push 충돌 차단 · 락 대기 타임아웃 120초, 환경변수 BLOG_BUILD_PUSH_LOCK).
"""

from __future__ import annotations

import html
import json
import math
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POSTS_DIR = ROOT / "posts"
TEMPLATES_DIR = ROOT / "templates"
ASSETS_DIR = ROOT / "assets"

CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
SITE = CONFIG["site"]
CTA = CONFIG.get("cta", {})
NEWSLETTER = CONFIG.get("newsletter", {})
ADS = CONFIG.get("ads", {})
ABOUT = CONFIG.get("about", {})
FOOTER = CONFIG.get("footer", {})

SITE_URL = SITE["url"].rstrip("/")
SITE_TITLE = SITE["title"]
AUTHOR = SITE["author"]
KST = timezone(timedelta(hours=9))
BUILD_YEAR = 2026

# 리드 마그넷(자가진단) 페이지 — build.py가 templates/diagnosis.html로 생성
DIAGNOSIS_URL = SITE_URL + "/diagnosis/"
DIAGNOSIS_UPDATED = "2026-12-19"
HUMIDITY_URL = SITE_URL + "/humidity-calc/"
REPLACE_URL = SITE_URL + "/replace-check/"
MOVEIN_URL = SITE_URL + "/movein-bed-checklist/"
SIZE_URL = SITE_URL + "/humidifier-dehumidifier-size/"
PILLOW_URL = SITE_URL + "/pillow-height/"
KIT_URL = SITE_URL + "/condensation-kit/"
AIR_URL = SITE_URL + "/north-gyeonggi-air/"
EMBED_URL = SITE_URL + "/embed/"
AIR_REGION_SLUGS = (
    "yangju", "uijeongbu", "cheorwon", "pocheon", "dongducheon", "yeoncheon", "namyangju",
    "guri", "paju", "goyang", "gapyeong", "gimpo", "hanam", "hwacheon", "nowon", "dobong",
    "gangbuk", "seongbuk", "eunpyeong", "jungnang",
)
TOOLS_UPDATED = "2026-12-19"
MOVEIN_UPDATED = "2026-12-25"
SIZE_UPDATED = "2026-12-25"
PILLOW_UPDATED = "2026-12-27"
KIT_UPDATED = "2026-12-27"
AIR_UPDATED = "2026-12-28"
EMBED_UPDATED = "2026-12-28"
CHECKLIST_KR_REL = "assets/downloads/sleepspacelab_checklist_kr.pdf"
CHECKLIST_KR_UPDATED = "2026-12-27"
POLICY_UPDATED = "2026-12-27"
TOOL_COUNT = 7
# 현장 방문 점검 가능 지역(경기북부·서울북부) — 구조화 데이터 areaServed
SERVICE_AREA = ["의정부", "양주", "포천", "동두천", "연천", "철원", "노원", "도봉", "강북", "성북", "은평", "중랑"]
PDF_DOWNLOAD_ATTR = "주간-침실-환경-14체크-3분-점검표.pdf"

# 카테고리별 커버(표지) 색상 — 새 카테고리를 추가하면 여기에 색을 지정하세요.
CATEGORY_STYLE = {
    "침대 구조": {"slug": "frame", "a": "#1f5b4f", "b": "#10332c", "glow": "rgba(120, 200, 170, .30)", "label": "FRAME & AIR"},
    "침실 공기": {"slug": "air", "a": "#35688a", "b": "#17364d", "glow": "rgba(140, 190, 230, .28)", "label": "AIR QUALITY"},
    "전자파·배치": {"slug": "emf", "a": "#8a5a2b", "b": "#422811", "glow": "rgba(240, 190, 120, .28)", "label": "EMF & LAYOUT"},
    "우리동네 입주 노트": {"slug": "movein", "a": "#7a5a2c", "b": "#3a2810", "glow": "rgba(235, 200, 130, .28)", "label": "MOVE-IN NOTES"},
}
DEFAULT_CATEGORY_STYLE = {"slug": "note", "a": "#4a5a52", "b": "#222e29", "glow": "rgba(200, 200, 180, .22)", "label": "NOTE"}

# ---------------------------------------------------------------------------
# Small SVG icons
# ---------------------------------------------------------------------------
ICON_ARROW = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
ICON_CAL = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4M16 3v4M3 10h18"/></svg>'
ICON_CLOCK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>'
ICON_PIN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s7-6.1 7-11a7 7 0 1 0-14 0c0 4.9 7 11 7 11z"/><circle cx="12" cy="10" r="2.5"/></svg>'
ICON_MOON = '<svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/></svg>'
ICON_SUN = '<svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
ICON_MENU = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>'
ICON_LINK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 14a4 4 0 0 0 5.7 0l3.2-3.2a4 4 0 0 0-5.7-5.7L12 6.2"/><path d="M14 10a4 4 0 0 0-5.7 0l-3.2 3.2a4 4 0 0 0 5.7 5.7l1.2-1.2"/></svg>'
ICON_SHARE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/></svg>'
ICON_BRAND = '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M15.4 3.6A8.7 8.7 0 1 0 20.3 14.6 6.8 6.8 0 0 1 15.4 3.6z" fill="currentColor"/><path d="M3.6 20.4h16.8" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>'
ICON_TOPIC_FRAME = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 18V7M21 18V7M3 15h18M5 15v-3h14v3"/><circle cx="12" cy="11" r="1.2" fill="currentColor" stroke="none"/><path d="M5 18v2M19 18v2M12 18v2"/></svg>'
ICON_TOPIC_AIR = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3s5.5 6.2 5.5 10.2A5.5 5.5 0 0 1 12 18.7a5.5 5.5 0 0 1-5.5-5.5C6.5 9.2 12 3 12 3z"/><path d="M9.5 13.5a2.5 2.5 0 0 0 2.5 2.5"/><path d="M4 21h16"/></svg>'
ICON_TOPIC_EMF = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 12h.01"/><path d="M8.5 8.5a5 5 0 0 0 0 7M15.5 8.5a5 5 0 0 1 0 7M5.5 5.5a9.2 9.2 0 0 0 0 13M18.5 5.5a9.2 9.2 0 0 1 0 13"/></svg>'
ICON_TOPIC_MOVEIN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10.5V20h13v-9.5"/><path d="M9.5 20v-5.5h5V20"/></svg>'

TOPIC_ICONS = {"침대 구조": ICON_TOPIC_FRAME, "침실 공기": ICON_TOPIC_AIR, "전자파·배치": ICON_TOPIC_EMF, "우리동네 입주 노트": ICON_TOPIC_MOVEIN}
TOPIC_DESCRIPTIONS = {
    "침대 구조": "매트리스 꺼짐·소음·경도·교체 시기, 프레임 하중·수평과 통기성, 구조별 지지력과 통풍까지.",
    "침실 공기": "침실 습도 45~55%, 온도 20~22℃, TVOC·초미세먼지·집먼지진드기 관리의 숫자.",
    "전자파·배치": "전자파 인체보호기준 대비 측정값, 돌침대와 라돈, 전자기기를 베개에서 얼마나 멀리 둘까.",
    "우리동네 입주 노트": "양주·의정부·포천·동두천·연천·철원 분양~입주 1년 아파트의 안방·침실 생활 체크 노트.",
}


def esc(value) -> str:
    return html.escape(str(value), quote=True)


# ---------------------------------------------------------------------------
# Front matter & markdown
# ---------------------------------------------------------------------------
def parse_scalar(raw: str):
    value = raw.strip()
    if not value:
        return ""
    if value.startswith("[") and value.endswith("]"):
        try:
            return json.loads(value)
        except Exception:
            inner = value[1:-1]
            return [part.strip().strip("'\"") for part in inner.split(",") if part.strip()]
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    if value.startswith('"') and value.endswith('"'):
        try:
            return json.loads(value)
        except Exception:
            return value[1:-1]
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1]
    return value


def parse_post_source(text: str):
    meta = {}
    body = text
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, flags=re.S)
    if match:
        fm = match.group(1)
        body = text[match.end():]
        for line in fm.splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            meta[key.strip()] = parse_scalar(value)
    return meta, body


def slugify_ko(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[*`=]", "", text).strip().lower()
    text = re.sub(r"[^\w\s가-힣-]", "", text)
    text = re.sub(r"\s+", "-", text)
    text = re.sub(r"-+", "-", text).strip("-")
    return text or "section"


def inline_md(text: str) -> str:
    code_tokens = []

    def stash_code(m):
        code_tokens.append("<code>" + html.escape(m.group(1)) + "</code>")
        return "\x00%d\x00" % (len(code_tokens) - 1)

    text = re.sub(r"`([^`]+)`", stash_code, text)
    text = html.escape(text, quote=False)

    def image_repl(m):
        alt, url = m.group(1).strip(), m.group(2)
        if not alt:
            stem = re.sub(r"\.[a-zA-Z0-9]+$", "", url.rsplit("/", 1)[-1])
            alt = re.sub(r"[-_]+", " ", stem).strip() or "본문 이미지"
        alt_attr = alt.replace('"', "&quot;")
        return '<img src="%s" alt="%s" loading="lazy" decoding="async">' % (url, alt_attr)

    def link_repl(m):
        label, url = m.group(1), m.group(2)
        if url.startswith("http://") or url.startswith("https://"):
            attrs = ' target="_blank" rel="noopener"'
        else:
            attrs = ""
        return '<a href="%s"%s>%s</a>' % (url, attrs, label)

    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", image_repl, text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link_repl, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"==(.+?)==", r"<mark>\1</mark>", text)

    def restore(m):
        return code_tokens[int(m.group(1))]

    text = re.sub(r"\x00(\d+)\x00", restore, text)
    return text


def plain_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[*`=>#|-]", " ", text)
    return text


def is_table_start(lines, i):
    if "|" not in lines[i]:
        return False
    if i + 1 >= len(lines):
        return False
    nxt = lines[i + 1].strip()
    return bool(re.match(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$", nxt))


def split_table_row(line: str):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [cell.strip() for cell in line.split("|")]


def render_markdown(md: str):
    lines = md.replace("\r\n", "\n").split("\n")
    out = []
    toc = []
    used_ids = {}

    def unique_id(text):
        base = slugify_ko(text)
        base = re.sub(r"[^0-9a-z가-힣-]", "", base) or "section"
        count = used_ids.get(base, 0)
        used_ids[base] = count + 1
        return base if count == 0 else "%s-%d" % (base, count + 1)

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Raw HTML block (infographic <figure>, <div class="faq">, <!--AD_SLOT:...-->)
        if stripped.startswith("<"):
            block = [line]
            i += 1
            while i < n and lines[i].strip() != "":
                block.append(lines[i])
                i += 1
            out.append("\n".join(block))
            continue

        # Fenced code
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            cls = ' class="language-%s"' % esc(lang) if lang else ""
            out.append("<pre><code%s>%s</code></pre>" % (cls, html.escape("\n".join(code_lines))))
            continue

        # Heading
        m = re.match(r"^(#{2,4})\s+(.*)$", stripped)
        if m:
            level = len(m.group(1))
            raw = m.group(2).strip()
            label = plain_text(raw).strip()
            hid = unique_id(label)
            if level <= 3:
                toc.append({"level": level, "id": hid, "label": label})
            out.append('<h%d id="%s">%s</h%d>' % (level, esc(hid), inline_md(raw), level))
            i += 1
            continue

        # Horizontal rule
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            out.append("<hr>")
            i += 1
            continue

        # Table
        if is_table_start(lines, i):
            header = split_table_row(lines[i])
            i += 2
            rows = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(split_table_row(lines[i]))
                i += 1
            html_rows = []
            for row in rows:
                cells = "".join("<td>%s</td>" % inline_md(c) for c in row)
                html_rows.append("<tr>%s</tr>" % cells)
            thead = "".join("<th scope=\"col\">%s</th>" % inline_md(c) for c in header)
            out.append(
                '<div class="table-wrap"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>'
                % (thead, "".join(html_rows))
            )
            continue

        # Blockquote / alert callout
        if stripped.startswith(">"):
            quote_lines = []
            while i < n and lines[i].strip().startswith(">"):
                content = re.sub(r"^\s*>\s?", "", lines[i])
                quote_lines.append(content)
                i += 1
            alert = re.match(r"^\[!(NOTE|TIP|WARN|CHECK)\]\s*(.*)$", quote_lines[0].strip())
            if alert:
                kind = alert.group(1)
                title = alert.group(2).strip()
                rest = quote_lines[1:]
                paragraphs, current = [], []
                for q in rest:
                    if q.strip() == "":
                        if current:
                            paragraphs.append(" ".join(current))
                            current = []
                    else:
                        current.append(q.strip())
                if current:
                    paragraphs.append(" ".join(current))
                cls = {"NOTE": "callout", "TIP": "callout callout--tip", "WARN": "callout callout--warn", "CHECK": "callout callout--check"}[kind]
                inner = "".join("<p>%s</p>" % inline_md(p) for p in paragraphs)
                title_html = "<strong>%s</strong>" % inline_md(title) if title else ""
                out.append('<div class="%s">%s%s</div>' % (cls, title_html, inner))
            else:
                joined = " ".join(q.strip() for q in quote_lines if q.strip())
                out.append("<blockquote><p>%s</p></blockquote>" % inline_md(joined))
            continue

        # Lists
        ul_match = re.match(r"^\s{0,2}[-*+]\s+(.*)$", line)
        ol_match = re.match(r"^\s{0,2}\d+[.)]\s+(.*)$", line)
        if ul_match or ol_match:
            ordered = bool(ol_match)
            items = []
            while i < n:
                cur = lines[i]
                um = re.match(r"^\s{0,2}[-*+]\s+(.*)$", cur)
                om = re.match(r"^\s{0,2}\d+[.)]\s+(.*)$", cur)
                m2 = om if ordered else um
                if m2:
                    items.append(m2.group(1).strip())
                    i += 1
                elif cur.startswith("  ") and cur.strip() and items:
                    items[-1] += " " + cur.strip()
                    i += 1
                else:
                    break
            checklist = any(re.match(r"^\[[ xX]\]\s*", it) for it in items)
            lis = []
            for it in items:
                it = re.sub(r"^\[[ xX]\]\s*", "", it)
                lis.append("<li>%s</li>" % inline_md(it))
            if ordered:
                cls = ' class="checklist"' if checklist else ""
                out.append("<ol%s>%s</ol>" % (cls, "".join(lis)))
            else:
                cls = ' class="checklist"' if checklist else ""
                out.append("<ul%s>%s</ul>" % (cls, "".join(lis)))
            continue

        # Paragraph
        para = [stripped]
        i += 1
        while i < n:
            nxt = lines[i]
            ns = nxt.strip()
            if not ns:
                break
            if (ns.startswith("<") or ns.startswith("```") or ns.startswith(">")
                    or re.match(r"^#{2,4}\s+", ns) or re.match(r"^[-*+]\s+", nxt)
                    or re.match(r"^\d+[.)]\s+", nxt) or is_table_start(lines, i)
                    or re.match(r"^(-{3,}|\*{3,}|_{3,})$", ns)):
                break
            para.append(ns)
            i += 1
        out.append("<p>%s</p>" % inline_md(" ".join(para)))

    return "\n".join(out), toc


# ---------------------------------------------------------------------------
# Posts
# ---------------------------------------------------------------------------
def load_posts():
    posts = []
    for path in sorted(POSTS_DIR.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = parse_post_source(raw)
        stem = path.stem
        default_slug = re.sub(r"^\d{4}-\d{2}-\d{2}[-_]", "", stem)
        slug = str(meta.get("slug") or default_slug)
        date_raw = str(meta.get("date") or re.search(r"\d{4}-\d{2}-\d{2}", stem).group(0) if re.search(r"\d{4}-\d{2}-\d{2}", stem) else "2026-01-01")
        date_match = re.search(r"(\d{4})-(\d{2})-(\d{2})", date_raw)
        if date_match:
            dt = datetime(int(date_match.group(1)), int(date_match.group(2)), int(date_match.group(3)), tzinfo=KST)
        else:
            dt = datetime(2026, 1, 1, tzinfo=KST)
        tags = meta.get("tags") or []
        if isinstance(tags, str):
            tags = [t.strip() for t in re.split(r"[,/]", tags) if t.strip()]
        html_body, toc = render_markdown(body)
        # 쿠팡 파트너스 대가성 문구·제휴 소품 박스는 본문 글자 수(읽기 시간·wordCount)에서 제외
        body_for_count = re.sub(r'<p class="affiliate-disclosure">.*?</p>', ' ', body, flags=re.S)
        body_for_count = re.sub(r'<aside class="affiliate-box".*?</aside>\s*', ' ', body_for_count, flags=re.S)
        text_only = plain_text(body_for_count)
        chars = len(re.sub(r"\s+", "", text_only))
        reading_time = max(1, math.ceil(chars / 450))
        category = str(meta.get("category") or "수면 노트")
        style = CATEGORY_STYLE.get(category, DEFAULT_CATEGORY_STYLE)
        post = {
            "source": raw,
            "meta": meta,
            "title": str(meta.get("title") or stem),
            "date": dt,
            "date_iso": dt.strftime("%Y-%m-%d"),
            "date_human": "%d년 %d월 %d일" % (dt.year, dt.month, dt.day),
            "date_rfc822": format_datetime(dt.replace(hour=9, minute=0)),
            "category": category,
            "color": style,
            "tags": tags,
            "summary": str(meta.get("summary") or ""),
            "featured": bool(meta.get("featured")),
            "cover_no": str(meta.get("cover_no") or "01"),
            "cover_word": str(meta.get("cover_word") or category),
            "slug": slug,
            "html": html_body,
            "toc": toc,
            "chars": chars,
            "reading_time": reading_time,
            "file": "posts/%s.html" % slug,
            "url": "%s/posts/%s.html" % (SITE_URL, slug),
            "path": path,
        }
        posts.append(post)
    def _order_key(p):
        try:
            return int(p["meta"].get("order", 0))
        except Exception:
            return 0

    posts.sort(key=lambda p: (p["date"], _order_key(p)), reverse=True)
    return posts


# ---------------------------------------------------------------------------
# Shared chrome
# ---------------------------------------------------------------------------
def render_template(name: str) -> str:
    return (TEMPLATES_DIR / name).read_text(encoding="utf-8")


def fill_template(template: str, mapping: dict) -> str:
    def repl(m):
        key = m.group(1)
        return str(mapping.get(key, ""))

    return re.sub(r"\{\{(\w+)\}\}", repl, template)


def adsense_head() -> str:
    client = (ADS.get("adsense_client_id") or "").strip()
    if not ADS.get("enabled") or not client:
        return ""
    return (
        '<meta name="google-adsense-account" content="%s">\n'
        '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=%s" crossorigin="anonymous"></script>'
        % (esc(client), esc(client))
    )


def ad_slot(position: str) -> str:
    client = (ADS.get("adsense_client_id") or "").strip()
    if not ADS.get("enabled") or not client:
        return ""
    slot = (ADS.get("slots") or {}).get(position, "")
    return (
        '<div class="ad-slot" data-ad-position="%s"><span class="ad-slot-label">광고</span>'
        '<ins class="adsbygoogle" style="display:block" data-ad-client="%s" data-ad-slot="%s" '
        'data-ad-format="auto" data-full-width-responsive="true"></ins>'
        '<script>(adsbygoogle = window.adsbygoogle || []).push({});</script></div>'
        % (esc(position), esc(client), esc(slot))
    )


def header_html(root: str = "", active: str = "") -> str:
    links = []
    for item in SITE.get("nav", []):
        href = item["href"]
        cur = ' aria-current="page"' if href == active else ""
        links.append('<a href="%s%s"%s>%s</a>' % (root, esc(href), cur, esc(item["label"])))
    return (
        '<header class="site-header" id="siteHeader">'
        '<div class="container header-inner">'
        '<a class="brand" href="%sindex.html" aria-label="%s 홈">'
        '<span class="brand-mark">%s</span>'
        '<span class="brand-text"><strong>%s</strong><small>%s</small></span>'
        '</a>'
        '<nav class="site-nav" aria-label="주요 메뉴">%s</nav>'
        '<div class="header-actions">'
        '<button class="icon-btn theme-toggle" id="themeToggle" type="button" aria-label="다크/라이트 모드 전환">%s%s</button>'
        '<button class="icon-btn menu-btn" id="menuToggle" type="button" aria-label="메뉴 열기" aria-expanded="false">%s</button>'
        '</div></div></header>'
        % (root, esc(SITE_TITLE), ICON_BRAND, esc(SITE_TITLE), esc(SITE["tagline"]), "".join(links), ICON_MOON, ICON_SUN, ICON_MENU)
    )


def footer_html(root: str = "") -> str:
    year = BUILD_YEAR
    email = (SITE.get("email") or "").strip()
    cta_label = CTA.get("button_label", "무료 정밀진단 문의")
    cta_enabled = CTA.get("enabled", True)
    if cta_enabled:
        if CTA.get("url"):
            cta_link = '<a href="%s" target="_blank" rel="noopener">%s</a>' % (esc(CTA["url"]), esc(cta_label))
        else:
            cta_link = '<button type="button" class="linklike" data-cta-open="cta">%s</button>' % esc(cta_label)
    else:
        cta_link = ""
    cta_links = ("<li>%s</li>" % cta_link) if cta_link else ""
    cta_links += '<li><a href="%s%s" target="_blank" rel="noopener" download="%s">%s</a></li>' % (
        root, CHECKLIST_KR_REL, PDF_DOWNLOAD_ATTR, esc(CTA.get("pdf_button_label", "무료 3분 점검표 PDF")))
    if email:
        partner_link = '<a href="mailto:%s">광고·제휴 문의</a>' % esc(email)
    else:
        partner_link = '<button type="button" class="linklike" data-cta-open="partner">광고·제휴 문의</button>'
    policy_links = (
        '<li><a href="%scontact/index.html">문의하기</a></li>'
        '<li><a href="%sprivacy/index.html">개인정보처리방침</a></li>'
        '<li><a href="%sterms/index.html">이용약관</a></li>'
        % (root, root, root)
    )
    return (
        '<footer class="site-footer">'
        '<div class="container footer-grid">'
        '<div class="footer-brand">'
        '<a class="brand" href="%sindex.html"><span class="brand-mark">%s</span>'
        '<span class="brand-text"><strong>%s</strong><small>%s</small></span></a>'
        '<p>%s</p>'
        '<p>%s</p>'
        '</div>'
        '<div class="footer-col"><h3>연구소</h3><ul>'
        '<li><a href="%sindex.html">홈</a></li>'
        '<li><a href="%sindex.html#posts">인사이트</a></li>'
        '<li><a href="%sindex.html#topics">주제별 글</a></li>'
        '<li><a href="%spillow-height/index.html">베개 높이 찾기 (3문항)</a></li>'
        '<li><a href="%scondensation-kit/index.html">결로 방지용품 재단표 계산기</a></li>'
        '<li><a href="%snorth-gyeonggi-air/index.html">경기북부·서울북부 20개 지역 오늘 밤 환기·결로 지수</a></li>'
        '<li><a href="%smovein-bed-checklist/index.html">이사·입주 D-day 침대 체크리스트</a></li>'
        '<li><a href="%shumidifier-dehumidifier-size/index.html">방 크기별 가습기·제습기 용량 계산기</a></li>'
        '<li><a href="%sdiagnosis/index.html">30초 결로·곰팡이 자가진단</a></li>'
        '<li><a href="%shumidity-calc/index.html">겨울 침실 습도·환기 계산기</a></li>'
        '<li><a href="%sreplace-check/index.html">매트리스·프레임 교체 시기 체크</a></li>'
        '<li><a href="%s%s" target="_blank" rel="noopener" download="주간-침실-환경-14체크-3분-점검표.pdf">주간 침실 환경 14체크 · 3분 점검표 PDF</a></li>'
        '<li><a href="%sabout.html">연구소 소개</a></li>'
        '</ul></div>'
        '<div class="footer-col"><h3>구독 · 문의</h3><ul>'
        '<li><a href="%srss.xml">RSS 구독</a></li>'
        '<li><a href="%sfeed.json">JSON Feed</a></li>'
        '<li><a href="%ssitemap.xml">사이트맵</a></li>'
        '%s'
        '<li>%s</li>'
        '%s'
        '</ul></div>'
        '</div>'
        '<div class="container footer-bottom">'
        '<p>%s</p>'
        '<p class="copyright">© %d %s. All rights reserved.</p>'
        '</div></footer>'
        % (
            root, ICON_BRAND, esc(SITE_TITLE), esc(SITE["tagline"]), esc(SITE["description"]),
            esc(SITE.get("region", "")),
            root, root, root, root, root, root, root, root, root,
            root, root, root, CHECKLIST_KR_REL, root, root, root, root,
            cta_links,
            partner_link,
            policy_links,
            esc(FOOTER.get("disclaimer", "")), year, esc(FOOTER.get("copyright", SITE_TITLE)),
        )
    )


def cta_dialog_html() -> str:
    """CTA·광고 제휴 안내 다이얼로그. 실제로 열 버튼(data-cta-open)이 있을 때만 출력한다."""
    email = (SITE.get("email") or "").strip()
    cta_url = (CTA.get("url") or "").strip()
    need_cta = bool(CTA.get("enabled", True) and not cta_url)
    need_partner = not email
    if not need_cta and not need_partner:
        return ""
    panels = []
    if need_cta:
        pending = CTA.get("pending_message", "신청 페이지를 준비하고 있습니다.")
        hint = (CTA.get("pending_hint") or "").strip()
        panels.append(
            '<div data-dialog-panel="cta">'
            '<span class="eyebrow">준비 중</span>'
            '<h2>%s</h2>'
            '<p>%s</p>'
            '<p class="small">%s</p>'
            '%s'
            '</div>'
            % (
                esc(CTA.get("title", "")), esc(pending), esc(CTA.get("note", "")),
                ('<p class="dialog-hint">%s</p>' % esc(hint)) if hint else "",
            )
        )
    if need_partner:
        panels.append(
            '<div data-dialog-panel="partner">'
            '<span class="eyebrow">광고 · 제휴</span>'
            '<h2>광고·제휴 문의</h2>'
            '<p>문의 이메일을 준비하고 있습니다. 곧 이메일 또는 문의 폼이 연결됩니다.</p>'
            '</div>'
        )
    return (
        '<dialog id="ctaDialog" class="cta-dialog">'
        '<div class="cta-dialog-inner">'
        '<button type="button" class="dialog-close" data-dialog-close aria-label="닫기">×</button>'
        '%s'
        '<div class="dialog-actions"><button type="button" class="btn btn-ghost btn-sm" data-dialog-close>확인</button></div>'
        '</div></dialog>'
        % "".join(panels)
    )


def cta_assure_html() -> str:
    """무료 방문 점검 CTA 공통 — 신청 전 안심 체크 2가지와 우선 방문 지역 안내."""
    items = [a for a in (CTA.get("assurances") or []) if isinstance(a, dict)]
    if not items:
        return ""
    lis = "".join(
        '<li><strong>%s</strong><span>%s</span></li>' % (esc(a.get("title", "")), esc(a.get("text", "")))
        for a in items
    )
    region = (CTA.get("priority_region") or "").strip()
    region_html = (
        '<p class="cta-region"><strong>%s</strong><span>%s</span></p>'
        % (esc(CTA.get("priority_region_label", "방문 가능 지역")), esc(region))
    ) if region else ""
    remote = (CTA.get("remote_text") or "").strip()
    if remote:
        region_html += (
            '<p class="cta-region cta-region--remote"><strong>%s</strong><span>%s</span></p>'
            % (esc(CTA.get("remote_label", "비대면 상담")), esc(remote))
        )
    return (
        '<div class="cta-assure-wrap">'
        '<p class="cta-assure-title">%s</p>'
        '<ul class="cta-assure">%s</ul>'
        '%s'
        '</div>'
        % (esc(CTA.get("assurances_title", "신청 전 안심 체크 2가지")), lis, region_html)
    )


def visit_note_html(cls: str = "cta-visit-note") -> str:
    """무료 현장 방문 점검 버튼 바로 밑 1줄 고정 안내(경기북부·서울북부 / 그 외 지역 PDF)."""
    note = (CTA.get("visit_note") or "").strip()
    if not note:
        return ""
    return '<p class="%s">%s</p>' % (esc(cls), esc(note))


def cta_pdf_button_html(root: str = "", cls: str = "btn btn-cta-pdf") -> str:
    """무료 3분 점검표 PDF 버튼 — 무료 방문 점검 신청 옆에 나란히 두는 전국 공통 선택지."""
    label = (CTA.get("pdf_button_label") or "무료 3분 점검표 PDF").strip()
    return (
        '<a class="%s" href="%s%s" target="_blank" rel="noopener" download="%s">%s</a>'
        % (cls, root, CHECKLIST_KR_REL, PDF_DOWNLOAD_ATTR, esc(label))
    )


def cta_visit_button_html(root: str = "", cls: str = "btn btn-cta") -> str:
    """무료(현장) 방문 점검 신청 버튼 — 구글폼(또는 준비 중 다이얼로그)."""
    label = esc(CTA.get("button_label", "무료 방문 점검 신청하기 (30초)"))
    if CTA.get("url"):
        return '<a class="%s" href="%s" target="_blank" rel="noopener">%s %s</a>' % (cls, esc(CTA["url"]), label, ICON_ARROW)
    return '<button type="button" class="%s" data-cta-open="cta">%s %s</button>' % (cls, label, ICON_ARROW)


def cta_action_html(root: str = "") -> str:
    """선택형 2버튼(무료 방문 점검 + 무료 3분 점검표 PDF) + 버튼 바로 밑 1줄 고정 안내."""
    return (
        '<div class="cta-action">'
        '<div class="cta-action-row">%s%s</div>'
        '%s'
        '</div>'
        % (cta_visit_button_html(root), cta_pdf_button_html(root), visit_note_html())
    )


def cta_banner_html(root: str = "", show_precheck: bool = True) -> str:
    if not CTA.get("enabled", True):
        return ""
    precheck = (
        '<p class="cta-precheck"><a href="%sreplace-check/index.html">매트리스·프레임 교체 시기 1분 체크로 교체 신호 먼저 확인하기 %s</a></p>'
        % (root, ICON_ARROW)
    ) if show_precheck else ""
    return (
        '<section class="cta-banner" aria-label="%s">'
        '<div class="cta-inner">'
        '<div class="cta-copy">'
        '<span class="cta-eyebrow">%s</span>'
        '<h2>%s</h2>'
        '<p>%s</p>'
        '%s'
        '%s'
        '<p class="cta-note">%s</p>'
        '</div>'
        '%s'
        '</div></section>'
        % (
            esc(CTA.get("eyebrow", "무료 침대·침실 방문 점검")), esc(CTA.get("eyebrow", "")), esc(CTA.get("title", "")),
            esc(CTA.get("body", "")), precheck, cta_assure_html(), esc(CTA.get("note", "")), cta_action_html(root),
        )
    )


# ── 도구 결과 → /contact/ 원탭 브리지 카드 (2027-01-01 · 1.2 전환율) ─────────────
# 상위 조회 도구 3종(입주 체크리스트 · 30초 자가진단 · 가습기·제습기 용량 계산기)의
# 결과 영역 끝에서 상담·환경 점검 문의(/contact/)로 잇는 1버튼 카드.
# UTM: utm_source=tool · utm_medium=bridge · utm_campaign=<도구 슬러그> (GA4에서 도구별 유입 분리)
# 레드라인(2-4): 금액·조건·혜택·개인정보·브랜드 명칭 0% (문구는 사이트 기존 톤만 사용).
CONTACT_BRIDGE_CAMPAIGNS = ("movein_checklist", "diagnosis", "humidity_size")


def contact_bridge_html(campaign: str, root: str = "../", inset: bool = False) -> str:
    """도구 결과 아래 /contact/ 원탭 브리지 카드. campaign: movein_checklist | diagnosis | humidity_size
    inset=True 는 결과 카드(--surface) 안에 들어갈 때 — 한 톤 어두운 --surface-2로 구분한다."""
    if campaign not in CONTACT_BRIDGE_CAMPAIGNS:
        raise ValueError("unknown contact bridge campaign: %s" % campaign)
    href = "%scontact/?utm_source=tool&amp;utm_medium=bridge&amp;utm_campaign=%s" % (root, esc(campaign))
    return (
        '<aside class="contact-bridge%s" aria-label="방문 환경 점검 문의">'
        '<div class="contact-bridge-copy">'
        '<span class="contact-bridge-eyebrow">상담 · 환경 점검 문의</span>'
        '<p class="contact-bridge-title">우리 집 환경에 맞는 배치·관리 방향이 궁금하신가요?</p>'
        '<p class="contact-bridge-desc">경기 북부(양주·의정부·포천·동두천) 방문 환경 점검 및 공간 진단 문의 — 부담 없이 현황만 남겨 주세요.</p>'
        '</div>'
        '<a class="contact-bridge-btn" href="%s">방문 환경 점검 문의하기 %s</a>'
        '</aside>'
        % (" contact-bridge--inset" if inset else "", href, ICON_ARROW)
    )


# ── 이메일 소식 가입 폼 (10.2 · Loops 3통 시퀀스 · 2026-12-29) ──────────────────
# 구글폼(무료 방문 점검 신청)과 별개로, "아직 방문은 부담스러운 독자"용 이메일 주소만 받는 가벼운 폼.
# Loops Simple form endpoint(cmy7hg1z639x20kx5zpm04w8i)로 POST → Double opt-in 확인 메일 → 3통 시퀀스.
# 끄기: config.json "newsletter": {"enabled": false} → 재빌드. (Loops 워크플로 Start 전에는 배포하지 않는다)
NEWSLETTER_SCRIPT = """<script>
(function () {
  var forms = document.querySelectorAll("[data-newsletter-form]");
  if (!forms || !forms.length) { return; }
  function setStatus(card, message, isError) {
    var el = card.querySelector("[data-newsletter-status]");
    if (!el) { return; }
    el.textContent = message || "";
    el.hidden = false;
    el.className = "newsletter-status " + (isError ? "is-error" : "is-success");
  }
  for (var i = 0; i < forms.length; i++) {
    (function (form) {
      var card = form.parentNode;
      var input = form.querySelector("input[name=email]");
      var button = form.querySelector("button[type=submit]");
      var source = form.querySelector("input[name=source]");
      var group = form.querySelector("input[name=userGroup]");
      var originalLabel = button ? button.textContent : "";
      var sending = false;
      form.addEventListener("submit", function (ev) {
        ev.preventDefault();
        if (sending || !input || !button) { return; }
        var email = input.value.trim();
        if (!email) { input.focus(); return; }
        var now = Date.now();
        var last = 0;
        try { last = Number(window.localStorage.getItem("loops-form-timestamp") || 0); } catch (e) { last = 0; }
        if (last && last + 60000 > now) {
          setStatus(card, form.getAttribute("data-rate-limit"), true);
          return;
        }
        var body = "email=" + encodeURIComponent(email)
          + "&source=" + encodeURIComponent(source ? source.value : "")
          + "&userGroup=" + encodeURIComponent(group ? group.value : "");
        sending = true;
        button.disabled = true;
        button.textContent = form.getAttribute("data-submitting") || originalLabel;
        try { window.localStorage.setItem("loops-form-timestamp", String(now)); } catch (e) {}
        fetch(form.getAttribute("action"), {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: body
        }).then(function (res) {
          return res.json().then(function (data) {
            return { ok: res.ok, status: res.status, data: data };
          }, function () {
            return { ok: res.ok, status: res.status, data: null };
          });
        }).then(function (r) {
          if (r.ok && r.data && r.data.success) {
            form.style.display = "none";
            setStatus(card, form.getAttribute("data-success"), false);
            return;
          }
          try { window.localStorage.removeItem("loops-form-timestamp"); } catch (e) {}
          setStatus(card, r.status === 429 ? form.getAttribute("data-rate-limit") : form.getAttribute("data-error"), true);
        }).catch(function () {
          try { window.localStorage.removeItem("loops-form-timestamp"); } catch (e) {}
          setStatus(card, form.getAttribute("data-error"), true);
        }).then(function () {
          sending = false;
          button.disabled = false;
          button.textContent = originalLabel;
        });
      });
    })(forms[i]);
  }
})();
</script>"""


def newsletter_signup_html(root: str = "") -> str:
    """블로그 독자용 이메일 소식 가입 폼(10.2) — 아직 방문은 부담스러운 독자를 위한 가벼운 경로."""
    if not NEWSLETTER.get("enabled", False):
        return ""
    action = (NEWSLETTER.get("form_action") or "").strip()
    if not action:
        return ""
    privacy_href = root + "privacy/index.html"
    return (
        '<section class="newsletter-signup" id="newsletter" aria-labelledby="newsletterTitle">'
        '<div class="newsletter-card">'
        '<span class="newsletter-eyebrow">%s</span>'
        '<h2 id="newsletterTitle">%s</h2>'
        '<p class="newsletter-body">%s</p>'
        '<form class="newsletter-form" method="post" action="%s" data-newsletter-form'
        ' data-success="%s" data-error="%s" data-rate-limit="%s" data-submitting="%s">'
        '<label class="sr-only" for="newsletterEmail">%s</label>'
        '<input class="newsletter-input" id="newsletterEmail" type="email" name="email" placeholder="%s" autocomplete="email" required>'
        '<input type="hidden" name="source" value="%s">'
        '<input type="hidden" name="userGroup" value="%s">'
        '<button class="btn btn-primary newsletter-submit" type="submit">%s</button>'
        '</form>'
        '<p class="newsletter-consent">%s <a href="%s">개인정보 처리방침</a></p>'
        '<p class="newsletter-status" role="status" aria-live="polite" data-newsletter-status hidden></p>'
        '</div></section>'
        % (
            esc(NEWSLETTER.get("eyebrow", "이메일 소식")),
            esc(NEWSLETTER.get("title", "")),
            esc(NEWSLETTER.get("body", "")),
            esc(action),
            esc(NEWSLETTER.get("success_message", "")),
            esc(NEWSLETTER.get("error_message", "잠시 후 다시 시도해 주세요.")),
            esc(NEWSLETTER.get("rate_limit_message", "1분 뒤에 다시 시도해 주세요.")),
            esc(NEWSLETTER.get("submitting_label", "신청 중…")),
            esc(NEWSLETTER.get("input_label", "이메일 주소")),
            esc(NEWSLETTER.get("placeholder", "이메일 주소")),
            esc(NEWSLETTER.get("source", "sleepspacelab.kr-blog")),
            esc(NEWSLETTER.get("user_group", "블로그 이메일 소식")),
            esc(NEWSLETTER.get("button_label", "이메일로 받아보기")),
            esc(NEWSLETTER.get("consent", "")),
            esc(privacy_href),
        )
    ) + NEWSLETTER_SCRIPT


# ── 분석 스니펫: Microsoft Clarity + PostHog (지연 로드 · 2026-12-29) ──────────
# 공개 클라이언트 ID(Clarity 프로젝트 ID · PostHog 프로젝트 키 phc_)는 금고 환경변수에서 읽어
# HTML에만 치환한다(소스·로그·보고에 원문 기록 0). 비밀 API 키는 쓰지 않는다.
# 롤백: 아래 상수를 false로 바꾸고 재빌드 → 외부 호출 0.
ANALYTICS_ENABLED = True
CLARITY_ENABLED = True
POSTHOG_ENABLED = True

ANALYTICS_LATE_TEMPLATE = """<script>
(function(w,d){
var ANALYTICS_ENABLED=true;
var CLARITY_ENABLED=__CLARITY_ON__;
var POSTHOG_ENABLED=__POSTHOG_ON__;
var CLARITY_ID="__CLARITY_ID__";
var POSTHOG_KEY="__POSTHOG_KEY__";
if(!ANALYTICS_ENABLED){return;}
if((!CLARITY_ENABLED||!CLARITY_ID)&&(!POSTHOG_ENABLED||!POSTHOG_KEY)){return;}
var nav=w.navigator||{};
if(nav.webdriver){return;}
var conn=nav.connection||nav.mozConnection||nav.webkitConnection;
if(conn&&(conn.saveData||conn.effectiveType==="2g")){return;}
var fired=false;
function fire(){
if(fired){return;}
fired=true;
w.removeEventListener("pointerdown",fire,false);
w.removeEventListener("keydown",fire,false);
w.removeEventListener("touchstart",fire,false);
w.removeEventListener("scroll",fire,false);
w.removeEventListener("load",onLoad,false);
if(CLARITY_ENABLED&&CLARITY_ID){
(function(c,l,a,r,i,t,y){c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};
t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;
y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);
})(w,d,"clarity","script",CLARITY_ID);
}
if(POSTHOG_ENABLED&&POSTHOG_KEY){
!function(t,e){var o,n,p,r;e.__SV||(window.posthog=e,e._i=[],e.init=function(i,s,a){function g(t,e){var o=e.split(".");2==o.length&&(t=t[o[0]],e=o[1]),t[e]=function(){t.push([e].concat(Array.prototype.slice.call(arguments,0)))}}(p=t.createElement("script")).type="text/javascript",p.crossOrigin="anonymous",p.async=!0,p.src=s.api_host.replace(".i.posthog.com","-assets.i.posthog.com")+"/static/array.js",(r=t.getElementsByTagName("script")[0]).parentNode.insertBefore(p,r);var u=e;for(void 0!==a?u=e[a]=[]:a="posthog",u.people=u.people||[],u.toString=function(t){var e="posthog";return"posthog"!==a&&(e+="."+a),t||(e+=" (stub)"),e},u.people.toString=function(){return u.toString(1)+".people (stub)"},o="init capture register register_once register_for_session unregister unregister_for_session getFeatureFlag getFeatureFlagPayload isFeatureEnabled reloadFeatureFlags updateEarlyAccessFeatureEnrollment getEarlyAccessFeatures on onFeatureFlags onSessionId getSurveys getActiveMatchingSurveys renderSurvey canRenderSurvey getNextSurveyStep identify setPersonProperties group resetGroups setPersonPropertiesForFlags resetPersonPropertiesForFlags setGroupPropertiesForFlags resetGroupPropertiesForFlags reset get_distinct_id getGroups get_session_id get_session_replay_url alias set_config startSessionRecording stopSessionRecording sessionRecordingStarted captureException loadToolbar get_property getSessionProperty createPersonProfile opt_in_capturing opt_out_capturing has_opted_in_capturing has_opted_out_capturing clear_opt_in_out_capturing debug getPageViewId captureTraceFeedback captureTraceMetric".split(" "),n=0;n<o.length;n++)g(u,o[n]);e._i.push([i,s,a])},e.__SV=1)}(d,w.posthog||[]);
w.posthog.init(POSTHOG_KEY,{api_host:"https://us.i.posthog.com",defaults:"2026-08-30",autocapture:false,disable_session_recording:true,person_profiles:"never",respect_dnt:true,advanced_disable_flags:true});
}
}
function onLoad(){
if(fired){return;}
if(w.requestIdleCallback){w.requestIdleCallback(fire,{timeout:2500});}
w.setTimeout(fire,2000);
}
if(d.readyState==="complete"){onLoad();}
else{w.addEventListener("load",onLoad,false);}
w.addEventListener("pointerdown",fire,false);
w.addEventListener("keydown",fire,false);
w.addEventListener("touchstart",fire,false);
w.addEventListener("scroll",fire,false);
})(window,document);
</script>"""


def _analytics_client_ids():
    """공개 클라이언트 ID를 환경변수에서 읽는다(값 출력 0). env가 없는 빌드(다른 루틴)에서도
    스니펫이 사라지지 않게 이미 빌드된 index.html의 공개 값으로 폴백한다."""
    cid = (os.environ.get("CLARITY_PROJECT_ID") or "").strip()
    pk = (os.environ.get("POSTHOG_PROJECT_KEY") or "").strip()
    if not cid or not pk:
        try:
            prev = (ROOT / "index.html").read_text(encoding="utf-8")
        except Exception:
            prev = ""
        if not cid:
            m = re.search(r'var CLARITY_ID="([A-Za-z0-9]{6,20})"', prev)
            if m:
                cid = m.group(1)
        if not pk:
            m = re.search(r'var POSTHOG_KEY="(phc_[A-Za-z0-9]{20,60})"', prev)
            if m:
                pk = m.group(1)
    if not re.match(r'^[A-Za-z0-9]{6,20}$', cid or ""):
        cid = ""
    if not re.match(r'^phc_[A-Za-z0-9]{20,60}$', pk or ""):
        pk = ""
    return cid, pk


def analytics_late_html():
    if not ANALYTICS_ENABLED:
        return ""
    cid, pk = _analytics_client_ids()
    c_on = bool(CLARITY_ENABLED and cid)
    p_on = bool(POSTHOG_ENABLED and pk)
    if not c_on and not p_on:
        return ""
    return (ANALYTICS_LATE_TEMPLATE
            .replace("__CLARITY_ON__", "true" if c_on else "false")
            .replace("__POSTHOG_ON__", "true" if p_on else "false")
            .replace("__CLARITY_ID__", cid)
            .replace("__POSTHOG_KEY__", pk))


def page_shell(*, title, description, canonical, root, active, body, og_type="website", og_image=None, head_extra="", scripts="", body_class=""):
    og_image = og_image or (SITE_URL + "/assets/og-cover.png")
    mapping = {
        "lang": esc(SITE.get("lang", "ko")),
        "root": root,
        "title": esc(title),
        "description": esc(description),
        "canonical": esc(canonical),
        "theme_color": esc(SITE.get("theme_color", "#1f5b4f")),
        "author": esc(AUTHOR),
        "site_title": esc(SITE_TITLE),
        "locale": esc(SITE.get("locale", "ko_KR")),
        "og_type": esc(og_type),
        "og_title": esc(title),
        "og_description": esc(description),
        "og_image": esc(og_image),
        "head_extra": head_extra,
        "adsense_head": adsense_head(),
        "header": header_html(root, active),
        "footer": footer_html(root),
        "cta_dialog": cta_dialog_html(),
        "body": body,
        "scripts": scripts,
        "analytics_late": analytics_late_html(),
        "body_class": esc(body_class),
    }
    return fill_template(render_template("base.html"), mapping)


def jsonld_script(data: dict) -> str:
    return '<script type="application/ld+json">%s</script>' % json.dumps(data, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# SEO helpers — FAQ/구조화 데이터, 인포그래픽 접근성, 내부 링크
# ---------------------------------------------------------------------------
def strip_tags(value: str) -> str:
    text = re.sub(r"<[^>]+>", "", value)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def extract_faqs(html_body: str):
    """본문의 <div class="faq"><details><summary>Q</summary><p>A</p></details></div>를 추출한다."""
    faqs = []
    for block in re.findall(r'<div class="faq">(.*?)</div>', html_body, flags=re.S):
        for q_raw, a_raw in re.findall(
            r"<details>\s*<summary>(.*?)</summary>\s*<p>(.*?)</p>\s*</details>", block, flags=re.S
        ):
            q, a = strip_tags(q_raw), strip_tags(a_raw)
            if q and a:
                faqs.append({"q": q, "a": a})
    return faqs


def faq_jsonld(faqs, page_url: str):
    return {
        "@type": "FAQPage",
        "@id": page_url + "#faq",
        "isPartOf": {"@id": page_url},
        "mainEntity": [
            {
                "@type": "Question",
                "name": f["q"],
                "acceptedAnswer": {"@type": "Answer", "text": f["a"]},
            }
            for f in faqs
        ],
    }


def enhance_infographics(content: str) -> str:
    """인라인 SVG 인포그래픽에 role=img·aria-label·<title>을 보강한다."""
    def _fix(m):
        tag = m.group(0)
        label = re.search(r'aria-label="([^"]+)"', tag)
        attrs = tag
        if label and 'role="img"' not in attrs:
            attrs = attrs[:-1] + ' role="img">'
        if "<title>" in attrs or not label:
            return attrs
        return attrs + "<title>%s</title>" % label.group(1)

    def _figure(m):
        whole = m.group(0)
        if "<svg" not in whole:
            return whole
        return re.sub(r"<svg\b[^>]*>", _fix, whole)

    return re.sub(r'<figure class="infographic">.*?</figure>', _figure, content, flags=re.S)


def related_posts_for(post, posts, limit=3):
    """같은 카테고리·겹치는 태그를 우선해 관련 글을 고른다(최대 limit, 최소 2)."""
    def score(p):
        s = 0
        if p["category"] == post["category"]:
            s += 4
        s += len(set(p["tags"]) & set(post["tags"])) * 2
        return s

    others = [p for p in posts if p["slug"] != post["slug"]]
    others.sort(key=score, reverse=True)
    return others[:limit]


def related_posts_html(post, posts, root: str = "") -> str:
    related_posts = related_posts_for(post, posts, 3)
    if not related_posts:
        return ""
    return (
        '<section class="related" aria-labelledby="relatedHeading"><h2 id="relatedHeading">이어서 읽을 인사이트</h2>'
        '<div class="card-grid">%s</div></section>'
        % "".join(post_card_html(p, root) for p in related_posts)
    )


def lead_magnet_html(post, root: str = "../") -> str:
    """글의 CTA 배너 바로 위에서 매트리스·프레임 교체 시기 체크와 30초 자가진단으로 자연스럽게 잇는다."""
    src = post["slug"]
    return (
        '<aside class="lead-magnet" aria-label="매트리스·프레임 교체 시기 1분 체크 · 30초 침실 결로·곰팡이 자가진단">'
        '<div class="lead-magnet-copy">'
        '<span class="lead-magnet-eyebrow">무료 자가점검 · 1분</span>'
        '<h3>매트리스·프레임, 지금 바꿔야 할 때일까요?</h3>'
        '<p>6문항으로 0~100점 교체 신호와 먼저 손봐야 할 쪽(프레임·매트리스·습도 환경)을 확인한 뒤, 무료 현장 방문 점검으로 이어지세요. 30초 결로·곰팡이 자가진단도 함께 쓸 수 있습니다.</p>'
        '</div>'
        '<div class="lead-magnet-actions">'
        '<a class="btn btn-primary lead-magnet-btn" href="%sreplace-check/index.html?src=%s">매트리스·프레임 교체 시기 1분 체크 %s</a>'
        '<a class="btn btn-ghost btn-sm" href="%sdiagnosis/index.html?src=%s">30초 결로·곰팡이 자가진단</a>'
        '</div>'
        '</aside>'
        % (root, esc(src), ICON_ARROW, root, esc(src))
    )


def weekly_checklist_line_html(root: str = "../", label: str = "주간 침실 환경 14체크 · 3분 점검표 PDF") -> str:
    """국내판 무료 체크리스트 PDF(A4 2쪽 · 14체크 + 3분 점검표) 1줄 다운로드 링크."""
    return (
        '<p class="pdf-download-line pdf-download-line--weekly">'
        '<a href="%s%s" target="_blank" rel="noopener" download="주간-침실-환경-14체크-3분-점검표.pdf">'
        '%s — A4 2쪽 · 0원 · 회원가입 없음 · 연락처 입력 없음 · 바로 받기 %s</a></p>'
        % (root, CHECKLIST_KR_REL, esc(label), ICON_ARROW)
    )


def pdf_download_line_html(root: str = "../", label: str = "겨울철 침실 셀프 체크리스트 PDF") -> str:
    """0원·무가입·연락처 입력 없는 체크리스트 PDF 다운로드 링크 2종(기존 겨울철 + 신규 주간 14체크)."""
    return (
        '<div class="pdf-download-lines">'
        '<p class="pdf-download-line">'
        '<a href="%sassets/downloads/sleep-space-checklist.pdf" target="_blank" rel="noopener" download="수면·공간환경-셀프-체크리스트.pdf">'
        '%s — 0원 · 회원가입 없음 · 연락처 입력 없음 · 바로 받기 %s</a></p>'
        '%s'
        '</div>'
        % (root, esc(label), ICON_ARROW, weekly_checklist_line_html(root))
    )


def summary_card_html(post, root: str = "../") -> str:
    """글 하단에 1080×1080 요약 카드뉴스 PNG와 저장 안내를 넣는다."""
    slug = post["slug"]
    title = post["title"]
    src = "%sassets/cards/%s.png" % (root, slug)
    alt = "%s — 핵심 수치 요약 카드뉴스 (1080×1080)" % title
    return (
        '<aside class="summary-card" aria-label="요약 카드뉴스 PNG 저장">'
        '<div class="summary-card-copy">'
        '<span class="summary-card-eyebrow">SUMMARY CARD · 저장·공유용</span>'
        '<h3>이 글을 한 장으로 — 요약 카드뉴스</h3>'
        '<p>제목과 핵심 수치 3줄, 연구소 주소를 담은 1080×1080 정사각형 카드뉴스입니다. 휴대폰에서는 이미지를 길게 눌러 저장하거나, 아래 버튼으로 PNG 파일을 내려받아 가족·지인에게 공유해 보세요.</p>'
        '<a class="btn btn-ghost btn-sm" href="%s" download="%s-summary.png">카드뉴스 PNG 저장하기 %s</a>'
        '</div>'
        '<a class="summary-card-img" href="%s" target="_blank" rel="noopener" aria-label="%s 새 창에서 크게 보기">'
        '<img src="%s" alt="%s" width="1080" height="1080" loading="lazy" decoding="async">'
        '</a>'
        '</aside>'
        % (src, esc(slug), ICON_ARROW, src, esc(alt), src, esc(alt))
    )


def tools_section_html(root: str = "") -> str:
    """홈(#tools)에서 무료 도구 4종(체크리스트·용량 계산기·습도 계산기·교체 체크)으로 잇는 섹션."""
    html = (
        '<section class="section" id="tools"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">FREE TOOLS</span><h2>숫자로 바로 확인하는 무료 도구</h2>'
        '<p>자는 자세로 베개 높이를 찾거나, 방 평수·창문 유형으로 결로 방지용품 재단표를 만들거나, 이사 날짜·방 면적·습도만 넣어 단계별 침대 체크리스트·가습기·제습기 용량·목표 습도·교체 시기를 바로 알려드립니다. 설치·회원가입 없이 휴대폰에서 무료로 사용하세요.</p></div></div>'
        '<div class="tool-promo-grid">'
        '<a class="tool-promo-card" href="{{ROOT}}pillow-height/index.html">'
        '<span class="tool-promo-eyebrow">QUIZ · 도구 6탄</span>'
        '<h3>베개 높이 찾기 (3문항)</h3>'
        '<p>자는 자세·어깨 넓이·매트리스 경도만 고르면 시작 높이 범위(cm)와 수건 1겹으로 1주 만에 맞추는 순서, 부모님·가족께 보낼 요약 카드를 만들어 드립니다.</p>'
        '<div class="tool-promo-tags"><span>3문항</span><span>시작 높이 cm</span><span>선물용 카드</span></div>'
        '<span class="read-more">높이 찾기 {{ARROW}}</span></a>'
        '<a class="tool-promo-card" href="{{ROOT}}condensation-kit/index.html">'
        '<span class="tool-promo-eyebrow">CALCULATOR · 계산기 7탄</span>'
        '<h3>결로 방지용품 재단표 계산기</h3>'
        '<p>방 평수·창문 유형·창 개수만 고르면 창문별 예상 가로×세로와 뽁뽁이·결로 방지 시트·문풍지 필요량, 세트 체크리스트를 한 번에 만들어 드립니다.</p>'
        '<div class="tool-promo-tags"><span>창문별 재단표</span><span>뽁뽁이·문풍지</span><span>체크리스트 복사</span></div>'
        '<span class="read-more">재단표 만들기 {{ARROW}}</span></a>'
        '<a class="tool-promo-card" href="{{ROOT}}movein-bed-checklist/index.html">'
        '<span class="tool-promo-eyebrow">CHECKLIST · 저장형 4탄</span>'
        '<h3>이사·입주 D-day 침대 체크리스트</h3>'
        '<p>이사 날짜를 넣으면 D-7·D-1·입주 후 2주 단계별 점검 항목 15개(프레임 볼트·수평, 갈빗대, 매트리스 습기, 벽 간격 5cm+, 환기·습도)를 보여드리고, 체크 상태를 브라우저에 자동 저장합니다.</p>'
        '<div class="tool-promo-tags"><span>15개 항목</span><span>자동 저장</span><span>인쇄·PDF</span></div>'
        '<span class="read-more">체크리스트 열기 {{ARROW}}</span></a>'
        '<a class="tool-promo-card" href="{{ROOT}}humidifier-dehumidifier-size/index.html">'
        '<span class="tool-promo-eyebrow">CALCULATOR · 계산기 5탄</span>'
        '<h3>방 크기별 가습기·제습기 용량 계산기</h3>'
        '<p>방 면적(평·㎡)·천장 높이·현재와 목표 습도를 넣으면 하루 필요 가습·제습량, 권장 제품 용량(mL/h·L/일)과 하루 가동시간을 바로 계산합니다.</p>'
        '<div class="tool-promo-tags"><span>평 ↔ ㎡</span><span>mL/h · L/일</span><span>가동시간</span></div>'
        '<span class="read-more">용량 계산하기 {{ARROW}}</span></a>'
        '<a class="tool-promo-card" href="{{ROOT}}humidity-calc/index.html">'
        '<span class="tool-promo-eyebrow">CALCULATOR · 계산기 2탄</span>'
        '<h3>겨울 침실 적정 습도·환기 계산기</h3>'
        '<p>실내 온도·현재 습도·바깥 기온·창 결로 여부를 넣으면 결로 방지 기준에 맞는 목표 습도 범위와 하루 권장 환기 횟수·시간, 맞춤 팁 3가지를 보여드립니다.</p>'
        '<div class="tool-promo-tags"><span>이슬점 근사 공식</span><span>45~55% 목표</span><span>환기 횟수</span></div>'
        '<span class="read-more">계산기 열기 {{ARROW}}</span></a>'
        '<a class="tool-promo-card" href="{{ROOT}}replace-check/index.html">'
        '<span class="tool-promo-eyebrow">CHECKLIST · 계산기 3탄</span>'
        '<h3>매트리스·프레임 교체 시기 1분 체크</h3>'
        '<p>사용 기간, 꺼짐·허리 불편, 프레임 삐걱·수평, 곰팡이·냄새, 세탁 주기 등 6문항으로 0~100점 교체 신호를 확인하고 먼저 손봐야 할 쪽을 알려드립니다.</p>'
        '<div class="tool-promo-tags"><span>0~100점</span><span>프레임 vs 매트리스</span><span>3단계 등급</span></div>'
        '<span class="read-more">1분 체크하기 {{ARROW}}</span></a>'
        '</div>'
        '<p class="tools-air-line"><span class="tools-air-tag">오늘 밤 · 매일 20:00 갱신</span>'
        '<a href="{{ROOT}}north-gyeonggi-air/index.html">경기북부·서울북부 20개 지역 침실 환기·결로 지수 보기 {{ARROW}}</a></p>'
        '<div class="tools-pdf-cta">'
        '<div class="tools-pdf-cta-copy"><span class="tool-promo-eyebrow">FREE PDF · 인쇄용</span>'
        '<h3>주간 침실 환경 14체크 · 3분 점검표 PDF</h3>'
        '<p>온도·습도·빛·소음·매트리스 위생·수명 14체크와 습도·환기·수면 리듬 3분 점검표·주간 기록표를 A4 2쪽으로 정리했습니다. 인쇄해 주 1회 같은 요일에 기록해 보세요.</p></div>'
        '{{WEEKLY_PDF_LINE}}'
        '</div>'
        '</div></section>'
    )
    return (html.replace("{{ROOT}}", root).replace("{{ARROW}}", ICON_ARROW)
                .replace("{{WEEKLY_PDF_LINE}}", weekly_checklist_line_html(root)))


# ---------------------------------------------------------------------------
# 30초 침실 결로·곰팡이 위험도 자가진단
# ---------------------------------------------------------------------------
DIAGNOSIS_QUESTIONS = [
    {
        "short": "결로·성에",
        "title": "겨울철 아침, 창문이나 벽에 결로(물방울)나 성에가 생기나요?",
        "help": "겨울 난방을 켜기 시작한 뒤부터를 떠올려 보세요.",
        "options": [
            {"label": "거의 없다", "desc": "창문이 맑고 벽지에 물기가 없다", "score": 0},
            {"label": "가끔 생긴다", "desc": "추운 날이나 환기한 다음 날에만 가끔", "score": 1},
            {"label": "거의 매일 생긴다", "desc": "창틀에 물이 고이거나 벽지가 젖어 있다", "score": 2},
        ],
        "tips": {
            1: {"title": "아침에 창틀 물기를 30초 안에 닦아내세요",
                "body": "물방울이 고인 채 두면 창틀 실리콘과 벽지 가장자리부터 곰팡이가 시작됩니다. 마른 행주로 즉시 닦고, 취침 30~60분 전과 기상 직후 창문을 5분씩 맞통풍하세요. 창틀 배수구가 막혀 있지 않은지도 확인해 주세요."},
            2: {"title": "결로 원인부터 끊기 — 습도와 온도 차 줄이기",
                "body": "매일 물이 고인다면 실내 습도가 높거나 환기가 부족한 상태입니다. 온습도계로 습도를 45~55%로 낮추고, 창문을 덮는 커튼·가구는 창에서 10cm 이상 띄우세요. 난방 온도를 20~22℃로 낮추면 외부와의 온도 차가 줄어 결로가 눈에 띄게 줄어듭니다."},
        },
    },
    {
        "short": "겨울 습도",
        "title": "겨울 침실의 상대습도는 어느 정도인가요?",
        "help": "머리맡 온습도계가 없다면 피부·목 상태나 빨래·이불의 눅눅함으로 대략 떠올려 보세요.",
        "options": [
            {"label": "45~55% 정도", "desc": "온습도계 기준, 코와 목이 편안하다", "score": 0},
            {"label": "40~45% 또는 55~60% / 잘 모르겠다", "desc": "조금 건조하거나 약간 눅눅한 편", "score": 1},
            {"label": "40% 미만 또는 60% 이상", "desc": "아침마다 목이 마르거나, 이불·벽지가 눅눅하다", "score": 2},
        ],
        "tips": {
            1: {"title": "머리맡 온습도계로 45~55% 목표 맞추기",
                "body": "온습도계를 침대 머리맡(바닥에서 1m 안팎)에 두고 매일 같은 시간에 읽어 보세요. 가습기는 물을 매일 갈고 주 1~2회 세척하며, 제습기는 습도 55%에서 멈추도록 설정하면 45~55% 구간을 유지하기 쉽습니다."},
            2: {"title": "60% 이상은 낮추고, 40% 미만은 촉촉하게",
                "body": "습도가 60%를 넘으면 곰팡이·집먼지진드기가 살기 좋아집니다. 제습기·에어컨을 켜서 먼저 55% 아래로 낮추고, 실내 빨래·젖은 타월은 치우세요. 반대로 40% 아래면 미스트가 벽이나 베개에 직접 닿지 않게 가습기를 두고, 물통을 매일 비워 세균 번식을 막으세요."},
        },
    },
    {
        "short": "환기 빈도",
        "title": "침실 창문을 하루에 얼마나 자주 여나요?",
        "help": "겨울철에도 짧게 자주 여는 것이 핵심입니다.",
        "options": [
            {"label": "하루 2회 이상", "desc": "아침·저녁 5분 이상 맞통풍한다", "score": 0},
            {"label": "하루 1회", "desc": "주로 아침에만 잠깐 연다", "score": 1},
            {"label": "거의 환기하지 않는다", "desc": "추워서·미세먼지 때문에 창문을 닫고 지낸다", "score": 2},
        ],
        "tips": {
            1: {"title": "환기를 하루 2번, 5분씩으로 늘려 보세요",
                "body": "취침 30~60분 전과 기상 직후에 창문을 5분씩 맞통풍하면 밤새 갇힌 수분과 이산화탄소가 빠집니다. 하루 종일 조금씩 열어 두는 것보다 짧고 자주 여는 편이 냉기 손실도 적고 결로 예방에 효과적입니다."},
            2: {"title": "하루 2~3회, 5분 맞통풍을 루틴으로",
                "body": "일어나자마자 이불을 걷고 창문을 5분 여는 습관부터 시작하세요. 미세먼지가 나쁜 날에는 2~3분만 짧게 환기한 뒤 공기청정기를 함께 돌리면 됩니다. 환기를 전혀 하지 않으면 밤새 땀과 호흡으로 침실 습도가 올라가 결로·곰팡이 조건이 만들어집니다."},
        },
    },
    {
        "short": "하단 통풍",
        "title": "매트리스·침대 프레임 아래의 통풍 상태는 어떤가요?",
        "help": "매트리스를 들어 올렸을 때 밑면과 프레임에 공기가 지나갈 틈이 있는지 살펴보세요.",
        "options": [
            {"label": "공기가 잘 통한다", "desc": "갈빗대·타공·다리 공간이 있어 아래가 비어 있다", "score": 0},
            {"label": "약간만 통한다", "desc": "통기구가 일부 있거나 저상형에 틈이 조금 있다", "score": 1},
            {"label": "거의 막혀 있다", "desc": "판재가 바닥에 밀착되거나 매트리스 밑이 눅눅하다", "score": 2},
        ],
        "tips": {
            1: {"title": "매트리스 아래에 공기 길을 만들어 주세요",
                "body": "1~2주에 한 번 매트리스를 세워 하단에 공기가 통하게 하고, 갈빗대 간격(폼·라텍스 매트리스는 5~7cm 이하 권장)과 중앙 지지대가 제자리에 있는지 확인하세요. 통기구는 막히지 않게 먼지를 닦아 주는 것만으로도 효과가 유지됩니다."},
            2: {"title": "밀폐된 침대 하단, 습기 자국부터 확인하세요",
                "body": "매트리스를 들어 밑면과 프레임에 눅눅한 자국·냄새가 있는지 보세요. 있다면 먼저 환기·제습으로 말리고, 통기구나 메쉬 구조의 프레임·받침대(또는 통MDF 타공판)로 공기가 지나갈 길을 만들어 주세요. 밀폐형 플랫폼은 스프링·폼 매트리스와 특히 궁합이 나쁩니다."},
        },
    },
    {
        "short": "벽면 곰팡이·냄새",
        "title": "벽면·창틀·벽지 뒤에 곰팡이나 눅눅한 냄새가 있나요?",
        "help": "창틀 한 줄, 벽지 가장자리, 옷장 안쪽, 베개 뒤까지 살펴보세요.",
        "options": [
            {"label": "없다", "desc": "창틀·벽지·옷장 안쪽 모두 깨끗하다", "score": 0},
            {"label": "경미하게 있다", "desc": "창틀 한 줄이나 벽지 가장자리에 검은 점이 보인다", "score": 1},
            {"label": "눈에 띄게 있거나 냄새가 난다", "desc": "벽지 뒤·베개 뒤 곰팡이, 멈추지 않는 쉰 냄새", "score": 2},
        ],
        "tips": {
            1: {"title": "보이는 곰팡이는 닦고, 습도를 60% 아래로",
                "body": "중성세제나 전용 곰팡이 제거제를 소량 적신 천으로 닦은 뒤 완전히 말리세요. 창틀과 벽지 가장자리의 습도가 60%를 넘지 않게 하고, 가구를 벽에서 5~10cm 띄워 공기가 돌게 하면 재발을 줄일 수 있습니다."},
            2: {"title": "곰팡이 원인 차단이 먼저입니다",
                "body": "습도 55% 이하 유지, 가구를 벽에서 5~10cm 띄우기, 벽지 뒤·베개 뒤까지 맞통풍시키는 것이 우선입니다. 곰팡이를 문지르거나 마른걸레로 털지 말고, 넓게 퍼졌다면 원인 진단과 전문 제거·벽지 보수를 함께 검토하세요. 피부·호흡기 증상이 계속되면 의료진과 상담하세요."},
        },
    },
    {
        "short": "매트리스·침구 눅눅함",
        "title": "아침에 이불·베개·매트리스가 눅눅하거나 밑면에 습기 자국이 있나요?",
        "help": "자는 동안 몸은 하룻밤 수백 mL의 수분을 내보냅니다.",
        "options": [
            {"label": "없다", "desc": "이불과 베개가 늘 보송하다", "score": 0},
            {"label": "가끔 그렇다", "desc": "장마철이나 비 오는 날에만 눅눅하다", "score": 1},
            {"label": "자주 그렇다", "desc": "거의 매일 눅눅하고, 냄새가 나거나 자국이 있다", "score": 2},
        ],
        "tips": {
            1: {"title": "침구는 55℃ 이상 세탁, 이불은 걷어서 통풍",
                "body": "침구류를 주 1회 55℃ 이상의 뜨거운 물로 세탁하고 완전히 말리세요. 기상 후 이불을 개지 말고 30분 이상 공기 쐬기와 함께 창문을 열어 습기를 빼 주면 눅눈함과 집먼지진드기가 줄어듭니다."},
            2: {"title": "매트리스 하단과 밑면부터 말려 주세요",
                "body": "매트리스를 세우거나 들어 하단과 밑면을 환기하고 제습기로 습도를 55% 아래로 낮추세요. 침구는 55℃ 이상 세탁, 진드기 차단 커버 사용을 함께 하세요. 습기 자국이 넓거나 곰팡이 냄새가 배어 있으면 매트리스 점검·교체 시기를 검토할 때입니다."},
        },
    },
]

DIAGNOSIS_FILLER_TIPS = [
    {"title": "아침 환기 5분, 이불 걷어 공기 쐬기",
     "body": "기상 직후 이불을 걷고 창문을 5분 열면 밤새 갇힌 수분과 이산화탄소가 빠집니다. 짧고 자주 환기가 결로·곰팡이 예방의 기본입니다."},
    {"title": "온습도계로 45~55% 유지하기",
     "body": "머리맡 온습도계를 두고 45~55%를 목표로 관리하세요. 겨울 난방철과 장마철에 값이 흔들리므로 계절이 바뀔 때 특히 자주 확인해 주세요."},
    {"title": "침구 55℃ 이상 세탁, 매트리스 하단도 통풍",
     "body": "침구류는 주 1회 55℃ 이상으로 세탁·건조하고, 매트리스를 1~2주에 한 번 세워 아래쪽에 공기가 통하게 해 주세요."},
    {"title": "가구와 벽 사이 5~10cm 띄우기",
     "body": "침대 헤드보드와 옷장을 벽에서 5~10cm 띄우면 공기가 돌아 벽면 결로와 곰팡이를 줄이는 데 도움이 됩니다."},
]

DIAGNOSIS_GRADES = [
    {"key": "safe", "min": 0, "max": 2, "label": "안심",
     "title": "지금의 결로·곰팡이 관리가 잘 되고 있어요",
     "cta": "매트리스 수명·점검 시기 확인하기",
     "desc": "위험 신호가 거의 없어요. 지금 습관을 유지하면서 겨울 난방을 시작할 때와 장마철에만 온습도계로 한 번 더 확인해 주세요."},
    {"key": "caution", "min": 3, "max": 6, "label": "주의",
     "title": "한두 가지 습관만 바꾸면 충분히 돌아설 수 있어요",
     "cta": "우리 집 교체·관리 필요 여부 점검받기",
     "desc": "결로·곰팡이가 생기기 쉬운 조건이 일부 보여요. 아래 맞춤 팁 3가지를 2주만 실천해 보세요."},
    {"key": "danger", "min": 7, "max": 12, "label": "위험",
     "title": "결로·곰팡이가 이미 진행 중일 수 있어요",
     "cta": "침실 환경·매트리스 무료 현장 점검 신청",
     "desc": "습도·환기·하단 통풍이 동시에 무너진 상태예요. 원인을 하나씩 차단하고, 번진 범위가 넓다면 현장 점검이 필요합니다."},
]

DIAGNOSIS_FAQS = [
    {"q": "이 자가진단 결과는 의학적 진단인가요?",
     "a": "아닙니다. 이 자가진단은 결로·곰팡이·습도·환기·침대 하단 통풍 같은 침실 환경 요인을 6개 문항으로 점검하는 일반 정보 도구이며, 의학적 진단이나 치료를 대신하지 않습니다. 피부·호흡기 증상이 계속되면 의료진과 상담하세요."},
    {"q": "점수가 높게 나오면 가장 먼저 무엇을 해야 하나요?",
     "a": "습도 측정과 환기입니다. 온습도계로 침실 습도를 확인해 60% 이상이면 55% 아래로 낮추고, 하루 2회 5분 맞통풍을 시작하세요. 매트리스를 들어 하단에 습기 자국이나 냄새가 있는지도 함께 확인해 주세요."},
    {"q": "진단하면서 입력한 응답은 어디에 저장되나요?",
     "a": "응답과 결과는 어느 서버로도 전송되거나 저장되지 않습니다. 모든 계산은 지금 보고 있는 브라우저 안에서만 이루어지며, 브라우저를 닫으면 사라집니다."},
    {"q": "방문 점검 지역이 아니어도 무료 수면·공간 정밀진단을 신청할 수 있나요?",
     "a": "방문 점검은 경기북부(의정부·양주·동두천·포천·연천·철원)와 서울북부(노원·도봉·강북·성북·은평·중랑)에서 가능합니다. 그 외 지역은 비대면 상담으로 전국 어디서나 신청할 수 있습니다. 신청서에 지역을 적어 주시면 방문 가능 여부를 확인해 안내드립니다."},
    {"q": "침대 프레임 아래 통풍이 결로·곰팡이와 어떤 관련이 있나요?",
     "a": "자는 동안 몸은 하룻밤 수백 mL의 수분을 내보내고 상당량이 매트리스로 스며듭니다. 프레임 아래가 막혀 있으면 수분이 빠져나가지 못해 매트리스 내부 습도가 올라가고, 곰팡이·집먼지진드기가 좋아하는 조건이 됩니다."},
]


def diag_quiz_html() -> str:
    parts = []
    for qi, q in enumerate(DIAGNOSIS_QUESTIONS):
        options = []
        for oi, opt in enumerate(q["options"]):
            oid = "dq-%d-%d" % (qi, oi)
            options.append(
                '<label class="dq-option" for="%s" data-score="%d">'
                '<input type="radio" id="%s" name="q%d" value="%d" data-q="%d">'
                '<span class="dq-option-mark" aria-hidden="true"></span>'
                '<span class="dq-option-text"><strong>%s</strong><small>%s</small></span>'
                '</label>'
                % (oid, opt["score"], oid, qi, opt["score"], qi, esc(opt["label"]), esc(opt["desc"]))
            )
        parts.append(
            '<fieldset class="dq%s" data-q="%d"%s>'
            '<legend><span class="dq-no">Q%d</span>%s</legend>'
            '<p class="dq-help">%s</p>'
            '<div class="dq-options" role="radiogroup" aria-label="Q%d 선택지">%s</div>'
            '</fieldset>'
            % (
                " is-active" if qi == 0 else "", qi,
                "" if qi == 0 else " hidden",
                qi + 1, esc(q["title"]), esc(q["help"]), qi + 1, "".join(options),
            )
        )
    return "\n".join(parts)


def diag_data_json() -> str:
    data = {
        "questions": [
            {
                "short": q["short"],
                "options": [o["label"] for o in q["options"]],
                "tips": {str(k): v for k, v in q["tips"].items()},
            }
            for q in DIAGNOSIS_QUESTIONS
        ],
        "grades": DIAGNOSIS_GRADES,
        "fillerTips": DIAGNOSIS_FILLER_TIPS,
        "ctaUrl": CTA.get("url", ""),
    }
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def diag_faq_html() -> str:
    return '<div class="faq">%s</div>' % "".join(
        '<details><summary>%s</summary><p>%s</p></details>' % (esc(f["q"]), esc(f["a"]))
        for f in DIAGNOSIS_FAQS
    )


def diag_promo_html(root: str = "") -> str:
    """홈 상단에서 자가진단 페이지로 잇는 배너."""
    return (
        '<section class="diag-promo" aria-labelledby="diagPromoTitle"><div class="container diag-promo-inner">'
        '<div class="diag-promo-copy">'
        '<span class="eyebrow">FREE SELF CHECK · 30초</span>'
        '<h2 id="diagPromoTitle">겨울 침실 결로·곰팡이, 30초면 위험도를 알 수 있어요</h2>'
        '<p>결로·습도·환기·하단 통풍 등 6개 질문에 답하면 <strong>안심·주의·위험</strong> 등급과 맞춤 실천 팁 3가지를 바로 보여드립니다. 설치·회원가입 없이 휴대폰에서 무료로 확인하세요.</p>'
        '</div>'
        '<div class="diag-promo-action">'
        '<a class="btn btn-gold" href="%sdiagnosis/index.html">30초 자가진단 시작하기 %s</a>'
        '<span class="diag-promo-sub">6문항 · 약 30초 · 응답 저장 없음</span>'
        '</div>'
        '</div></section>' % (root, ICON_ARROW)
    )


# ---------------------------------------------------------------------------
# Cards & snippets
# ---------------------------------------------------------------------------
def cover_style(post):
    c = post["color"]
    return "--pc-a:%s; --pc-b:%s; --fc-a:%s; --fc-b:%s; --fc-glow:%s;" % (c["a"], c["b"], c["a"], c["b"], c["glow"])


def post_tags_html(post, root="", as_links=True, cls="chip"):
    chips = []
    cat = post["category"]
    if as_links:
        chips.append('<a class="%s chip--accent" href="%sindex.html?tag=%s#posts">%s</a>' % (cls, root, esc(quote_tag(cat)), esc(cat)))
        for tag in post["tags"]:
            chips.append('<a class="%s" href="%sindex.html?tag=%s#posts"># %s</a>' % (cls, root, esc(quote_tag(tag)), esc(tag)))
    else:
        chips.append('<span class="%s chip--accent">%s</span>' % (cls, esc(cat)))
        for tag in post["tags"]:
            chips.append('<span class="%s"># %s</span>' % (cls, esc(tag)))
    return "".join(chips)


def quote_tag(tag: str) -> str:
    from urllib.parse import quote
    return quote(tag)


def post_card_html(post, root=""):
    c = post["color"]
    tags_attr = "|".join([post["category"]] + post["tags"])
    return (
        '<a class="post-card" href="%s%s" data-tags="%s">'
        '<div class="post-card-visual" style="%s">'
        '<span class="cover-no">INSIGHT %s</span>'
        '<span class="cover-word"><small>%s</small>%s</span>'
        '</div>'
        '<div class="post-card-body">'
        '<div class="post-meta"><span>%s</span><span class="dot"></span><span>%s</span><span class="dot"></span><span>%d분 읽기</span></div>'
        '<h3>%s</h3>'
        '<p>%s</p>'
        '<div class="post-meta"><span>%s</span></div>'
        '</div></a>'
        % (
            root, esc(post["file"]), esc(tags_attr), cover_style(post),
            esc(post["cover_no"]), esc(c["label"]), esc(post["cover_word"]).replace("·", "·<br>"),
            esc(post["category"]), esc(post["date_iso"]), post["reading_time"], esc(post["title"]), esc(post["summary"]),
            " · ".join("# " + t for t in post["tags"][:2]),
        )
    )


def featured_card_html(post, root=""):
    c = post["color"]
    tags_attr = "|".join([post["category"]] + post["tags"])
    return (
        '<a class="featured-card" id="featuredCard" href="%s%s" data-tags="%s">'
        '<div class="featured-visual" style="%s">'
        '<span class="cover-no">FEATURED · INSIGHT %s</span>'
        '<span class="cover-word"><small>%s</small>%s</span>'
        '</div>'
        '<div class="featured-body">'
        '<div class="post-meta"><span class="chip chip--accent">%s</span><span>%s</span><span class="dot"></span><span>%d분 읽기</span></div>'
        '<h3>%s</h3>'
        '<p>%s</p>'
        '<div class="post-meta"><span>%s</span><span class="dot"></span><span>%s</span></div>'
        '<span class="read-more">전문 읽기 %s</span>'
        '</div></a>'
        % (
            root, esc(post["file"]), esc(tags_attr), cover_style(post),
            esc(post["cover_no"]), esc(c["label"]), esc(post["cover_word"]).replace("·", "·<br>"),
            esc(post["category"]), esc(post["date_human"]), post["reading_time"], esc(post["title"]), esc(post["summary"]),
            esc(AUTHOR), esc(SITE.get("region", "")), ICON_ARROW,
        )
    )


# ---------------------------------------------------------------------------
# Page builders
# ---------------------------------------------------------------------------
def build_index(posts):
    featured = next((p for p in posts if p["featured"]), posts[0] if posts else None)
    rest = [p for p in posts if p is not featured]

    cta_url = (CTA.get("url") or "").strip()
    if cta_url:
        hero_cta = '<a class="btn btn-ghost" href="%s" target="_blank" rel="noopener">무료 방문 점검 신청</a>' % esc(cta_url)
    else:
        hero_cta = '<button type="button" class="btn btn-ghost" data-cta-open="cta">무료 방문 점검 문의</button>'
    hero_pdf = cta_pdf_button_html("", "btn btn-ghost")

    hero = (
        '<section class="hero">'
        '<div class="container hero-inner">'
        '<div class="hero-copy">'
        '<span class="eyebrow">전국 공통 · 침실 결로·습도·매트리스 환경</span>'
        '<h1>잠은 매트리스·프레임과<br><em>공간</em>에서 결정됩니다</h1>'
        '<p class="lead">%s</p>'
        '<div class="hero-actions">'
        '<a class="btn btn-gold" href="replace-check/index.html">매트리스·프레임 교체 시기 1분 체크</a>'
        '<a class="btn btn-primary" href="#posts">최신 인사이트 읽기 %s</a>'
        '</div>'
        '<div class="hero-cta-row">%s%s</div>'
        '%s'
        '<div class="hero-meta">'
        '<span>%s %s</span><span>%s %s</span><span>%s %s</span>'
        '</div>'
        '</div>'
        '<aside class="hero-card" aria-label="침실 환경 핵심 기준">'
        '<div class="hero-card-inner">'
        '<div class="hero-card-title"><span>침실 환경 핵심 기준</span><span>LAB NOTES</span></div>'
        '<div class="metric"><span class="metric-label">프레임 수평</span><span class="metric-value">±0.5°</span><span class="metric-desc">2m 침대 끝단 높이 차 약 1.7cm 이내</span></div>'
        '<div class="metric"><span class="metric-label">침실 습도</span><span class="metric-value">45~55%%</span><span class="metric-desc">집먼지진드기·곰팡이 경계선</span></div>'
        '<div class="metric"><span class="metric-label">침실 온도</span><span class="metric-value">20~22℃</span><span class="metric-desc">심부체온이 내려가는 잠들기 환경</span></div>'
        '<div class="metric"><span class="metric-label">전자기기 거리</span><span class="metric-value">30cm+</span><span class="metric-desc">생활가전 전자파 약 1/10로 감소</span></div>'
        '</div></aside>'
        '</div></section>'
        % (
            esc(SITE["description"]), ICON_ARROW, hero_cta, hero_pdf, visit_note_html("visit-note"),
            ICON_PIN, esc(SITE.get("region", "")), ICON_CAL, "%s 기준" % BUILD_YEAR, ICON_CLOCK, "글 %d편 · 무료 도구 %d종 · 무료 방문 점검" % (len(posts), TOOL_COUNT),
        )
    )

    category_counts = {}
    for p in posts:
        category_counts[p["category"]] = category_counts.get(p["category"], 0) + 1

    chips = ['<button type="button" class="chip" data-filter="all" aria-pressed="true">전체</button>']
    for cat in CATEGORY_STYLE:
        if category_counts.get(cat):
            chips.append('<button type="button" class="chip" data-filter="%s" aria-pressed="false">%s</button>' % (esc(cat), esc(cat)))
    all_tags = []
    for p in posts:
        for t in p["tags"]:
            if t not in all_tags:
                all_tags.append(t)
    for t in all_tags[:9]:
        chips.append('<button type="button" class="chip" data-filter="%s" aria-pressed="false"># %s</button>' % (esc(t), esc(t)))

    cards = "".join(post_card_html(p, "") for p in rest)

    topic_cards = []
    for cat, style in CATEGORY_STYLE.items():
        count = category_counts.get(cat, 0)
        if count == 0:
            continue
        topic_cards.append(
            '<a class="topic-card" href="index.html?tag=%s#posts">'
            '<span class="topic-icon">%s</span>'
            '<h3>%s</h3><p>%s</p>'
            '<span class="topic-more">글 %d편 보기 %s</span></a>'
            % (esc(quote_tag(cat)), TOPIC_ICONS.get(cat, ICON_TOPIC_FRAME), esc(cat), esc(TOPIC_DESCRIPTIONS.get(cat, "")), count, ICON_ARROW)
        )

    principles = "".join(
        '<div class="principle"><strong>%s</strong><span>%s</span></div>' % (esc(p["title"]), esc(p["body"]))
        for p in ABOUT.get("principles", [])
    )

    body = (
        hero +
        diag_promo_html("") +
        tools_section_html("") +
        '<section class="section" id="posts"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">INSIGHTS</span><h2>최신 수면·공간 인사이트</h2>'
        '<p>매트리스 꺼짐·소음·경도·프레임 하중·교체 시기부터, 아이 방의 습도와 공기질, 침실 전자파 배치까지 — 측정 기준과 함께 정리했습니다.</p></div></div>'
        '%s'
        '<div class="filter-bar" id="tagFilter" role="group" aria-label="주제·태그로 글 거르기">%s</div>'
        '<div class="card-grid%s" id="postGrid">%s</div>'
        '<p class="empty-note" id="emptyNote">선택한 주제의 글이 아직 없습니다. 다른 주제를 눌러 보세요.</p>'
        '</div></section>'
        '<section class="section section--alt" id="topics"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">TOPICS</span><h2>주제별로 찾아보기</h2>'
        '<p>수면 환경의 중심인 매트리스·프레임(침대 구조)과 침실 공기, 전자파와 배치.</p></div></div>'
        '<div class="topic-grid">%s</div>'
        '</div></section>'
        '<section class="section" id="about"><div class="container about-preview">'
        '<div><span class="eyebrow">ABOUT THE LAB</span><h2>%s</h2><p>%s</p><p>%s</p>'
        '<a class="read-more" href="about.html">연구소 소개 자세히 보기 %s</a></div>'
        '<div class="principle-list">%s</div>'
        '</div></section>'
        '<section class="section section--alt"><div class="container container--narrow">%s</div></section>'
        '%s'
        % (
            featured_card_html(featured) if featured else "",
            "".join(chips), " card-grid--two" if len(rest) <= 2 else "", cards, "".join(topic_cards),
            esc(ABOUT.get("title", "")), esc(ABOUT.get("lead", "")), esc((ABOUT.get("paragraphs") or [""])[0]),
            ICON_ARROW, principles, cta_banner_html(),
            ('<section class="section"><div class="container container--narrow">%s</div></section>' % newsletter_signup_html("")) if newsletter_signup_html("") else "",
        )
    )

    person_ld = {
        "@type": "Person",
        "@id": SITE_URL + "/#person",
        "name": AUTHOR,
        "url": SITE_URL + "/about.html",
        "jobTitle": "홈케어·침대(매트리스·프레임)·수면환경 전문가",
        "description": SITE.get("author_role", ""),
        "knowsAbout": ["수면 환경", "침실 습도", "결로·곰팡이", "매트리스 교체 시기", "매트리스 꺼짐·소음", "매트리스 경도", "침대 프레임 수평·하중", "침대 통기성", "실내 공기질", "침실 전자파", "공간 환경 진단"],
        "areaServed": [{"@type": "Place", "name": n} for n in SERVICE_AREA],
    }
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": SITE_URL + "/#website",
                "name": SITE_TITLE,
                "alternateName": SITE.get("short_title", ""),
                "description": SITE["description"],
                "url": SITE_URL + "/",
                "inLanguage": "ko",
                "publisher": {"@id": SITE_URL + "/#person"},
            },
            person_ld,
            {
                "@type": "Blog",
                "@id": SITE_URL + "/#blog",
                "name": SITE_TITLE,
                "description": SITE["description"],
                "url": SITE_URL + "/",
                "inLanguage": "ko",
                "author": {"@id": SITE_URL + "/#person"},
                "publisher": {"@id": SITE_URL + "/#person"},
                "blogPost": [
                    {
                        "@type": "BlogPosting",
                        "@id": p["url"] + "#article",
                        "headline": p["title"],
                        "url": p["url"],
                        "datePublished": p["date_iso"] + "T09:00:00+09:00",
                        "author": {"@id": SITE_URL + "/#person"},
                    }
                    for p in posts
                ],
            },
        ],
    }

    html_doc = page_shell(
        title="%s — %s" % (SITE_TITLE, SITE["tagline"]),
        description=SITE["description"],
        canonical=SITE_URL + "/",
        root="",
        active="index.html",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="%s">\n' % esc(SITE_TITLE + " — " + SITE["tagline"])
            + jsonld_script(jsonld)
        ),
        body_class="page-home",
    )
    (ROOT / "index.html").write_text(html_doc, encoding="utf-8")
    return featured, rest


# ---------------------------------------------------------------------------
# 1.2 전환율 — '2줄 핵심 답'(.quick-answer) 바로 아래 무료 도구 1클릭 pill
#   주제별 자동 매칭(입주·이사 → 침대 구조·매트리스·프레임 → 결로·습도·곰팡이·공기)
#   정적 HTML(CLS 0 · 인라인 JS 없음) — 본문·quick-answer·대가성 문구 순서는 그대로.
# ---------------------------------------------------------------------------
QUICK_TOOL_CTAS = {
    "replace": {"href": "replace-check/index.html", "label": "1분 교체 시기 체크"},
    "movein": {"href": "movein-bed-checklist/index.html", "label": "입주 D-day 침대 체크리스트"},
    "diagnosis": {"href": "diagnosis/index.html", "label": "30초 결로·곰팡이 자가진단"},
}


def quick_tool_cta_key(post):
    """글 주제 → 무료 도구 키. 우선순위: 입주·이사 → 침대 구조·매트리스·프레임 → 결로·습도·곰팡이·공기."""
    meta = post.get("meta") or {}
    category = post.get("category") or ""
    text = " ".join([post.get("title") or "", " ".join(post.get("tags") or []), post.get("slug") or ""])
    if (category == "우리동네 입주 노트" or meta.get("movein_stage") or meta.get("movein_complex")
            or "입주" in text or "이사" in text or "movein" in text.lower()):
        return "movein"
    if category == "침대 구조" or any(k in text for k in ("매트리스", "프레임", "갈빗대", "지지대", "침대 구조")):
        return "replace"
    if category == "침실 공기" or any(k in text for k in ("결로", "습도", "곰팡이", "공기", "환기", "가습", "제습", "이슬점")):
        return "diagnosis"
    return None


def quick_tool_cta_html(post, root="../"):
    key = quick_tool_cta_key(post)
    if not key:
        return ""
    cta = QUICK_TOOL_CTAS[key]
    href = "%s%s?src=%s-qa" % (root, cta["href"], esc(post["slug"]))
    return (
        '<div class="qa-tool-cta">'
        '<a class="qa-tool-pill" href="%s" data-tool-cta="%s">'
        '<span class="qa-tool-kicker">무료 도구</span>'
        '<span class="qa-tool-label">%s <span class="qa-tool-arrow" aria-hidden="true">→</span></span>'
        '</a></div>'
        % (href, esc(key), esc(cta["label"]))
    )


def insert_quick_tool_cta(content, post, root="../"):
    """첫 .quick-answer 박스 닫힘 태그 바로 뒤에 주제별 무료 도구 pill을 넣는다(매칭 없으면 원문 그대로)."""
    cta = quick_tool_cta_html(post, root)
    if not cta:
        return content
    m = re.search(r'<div class="quick-answer"[^>]*>.*?</div>', content, flags=re.S)
    if not m:
        return content
    return content[:m.end()] + "\n" + cta + content[m.end():]


def build_post(post, posts):
    root = "../"
    prev_post = None
    next_post = None
    try:
        idx = posts.index(post)
    except ValueError:
        idx = -1
    if idx > 0:
        prev_post = posts[idx - 1]  # newer
    if 0 <= idx < len(posts) - 1:
        next_post = posts[idx + 1]  # older

    content = enhance_infographics(post["html"])
    content = insert_quick_tool_cta(content, post, root)
    content = content.replace("<!--AD_SLOT:in_article-->", ad_slot("in_article")).replace("<!--AD_SLOT:below_post-->", "")
    content = content.replace("<!--AD_SLOT:below_post-->", "")
    faqs = extract_faqs(post["html"])

    toc_items = []
    for item in post["toc"]:
        cls = "toc-h3" if item["level"] == 3 else "toc-h2"
        toc_items.append('<li class="%s"><a href="#%s">%s</a></li>' % (cls, esc(item["id"]), esc(item["label"])))
    toc_list = '<ul class="toc-list">%s</ul>' % "".join(toc_items)

    toc_aside = (
        '<nav aria-label="이 글의 목차"><p class="toc-title">목차</p>%s</nav>' % toc_list
    ) if toc_items else ""
    toc_mobile = (
        '<details class="toc-mobile"><summary>이 글의 목차 보기 (%d)</summary>%s</details>'
        % (len(toc_items), toc_list)
    ) if toc_items else ""

    header = (
        '<header class="post-header">'
        '<div class="chips">%s</div>'
        '<h1 class="post-title">%s</h1>'
        '<p class="post-summary">%s</p>'
        '<div class="post-meta">'
        '<span>%s %s</span><span class="dot"></span>'
        '<span>%s</span><span class="dot"></span>'
        '<span>%s %d분 읽기</span>'
        '</div>'
        '</header>'
        % (
            post_tags_html(post, root, as_links=True),
            esc(post["title"]), esc(post["summary"]),
            ICON_CAL, esc(post["date_human"]), esc(AUTHOR), ICON_CLOCK, post["reading_time"],
        )
    )

    share_row = (
        '<div class="share-row">'
        '<button type="button" class="btn btn-ghost btn-sm" data-copy-link>%s 링크 복사</button>'
        '<button type="button" class="btn btn-ghost btn-sm" data-share>%s 공유하기</button>'
        '</div>' % (ICON_LINK, ICON_SHARE)
    )

    author_box = (
        '<aside class="author-box">'
        '<div class="author-avatar" aria-hidden="true">%s</div>'
        '<div><h3>%s</h3><p>%s</p><p><a href="%sabout.html">연구소 소개 →</a></p></div>'
        '</aside>'
        % (esc(AUTHOR[0]), esc(AUTHOR), esc(SITE.get("author_role", "")), root)
    )

    pn_items = []
    if prev_post:
        pn_items.append('<a class="prev" href="%s.html"><span>← 최신 글</span><strong>%s</strong></a>' % (esc(prev_post["slug"]), esc(prev_post["title"])))
    if next_post:
        pn_items.append('<a class="next" href="%s.html"><span>이전 글 →</span><strong>%s</strong></a>' % (esc(next_post["slug"]), esc(next_post["title"])))
    prev_next = '<nav class="prev-next" aria-label="이전·다음 글">%s</nav>' % "".join(pn_items) if pn_items else ""

    related = related_posts_html(post, posts, root)
    lead_magnet = lead_magnet_html(post, root)
    summary_card = summary_card_html(post, root)
    pdf_line = pdf_download_line_html(root)

    breadcrumb = (
        '<nav aria-label="breadcrumb"><ol class="breadcrumb">'
        '<li><a href="%sindex.html">홈</a></li>'
        '<li><a href="%sindex.html?tag=%s#posts">%s</a></li>'
        '<li aria-current="page">%s</li>'
        '</ol></nav>'
        % (root, root, esc(quote_tag(post["category"])), esc(post["category"]), esc(post["title"]))
    )

    body = (
        '<div class="reading-progress" id="readingProgress" aria-hidden="true"></div>'
        '<div class="article-wrap"><div class="container">'
        '%s'
        '<div class="post-layout">'
        '<div class="post-main">'
        '<article>'
        '%s%s'
        '<div class="prose" data-article-body>%s</div>'
        '<div class="post-end"><div class="tag-list">%s</div>%s</div>'
        '</article>'
        '%s%s%s%s%s%s%s%s%s'
        '</div>'
        '<aside class="toc-aside">%s</aside>'
        '</div></div></div>'
        % (
            breadcrumb, header, toc_mobile, content,
            post_tags_html(post, root, as_links=True),
            share_row,
            summary_card,
            lead_magnet,
            pdf_line,
            cta_banner_html(root),
            newsletter_signup_html(root),
            ad_slot("below_post"),
            author_box,
            prev_next,
            related,
            toc_aside,
        )
    )

    graph = [
        {
            "@type": ["BlogPosting", "Article"],
            "@id": post["url"] + "#article",
            "mainEntityOfPage": {"@type": "WebPage", "@id": post["url"]},
            "headline": post["title"],
            "description": post["summary"],
            "datePublished": post["date_iso"] + "T09:00:00+09:00",
            "dateModified": post["date_iso"] + "T09:00:00+09:00",
            "inLanguage": "ko",
            "articleSection": post["category"],
            "keywords": ", ".join(post["tags"]),
            "wordCount": post["chars"],
            "author": {"@type": "Person", "@id": SITE_URL + "/#person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
            "publisher": {"@type": "Organization", "name": SITE_TITLE, "logo": {"@type": "ImageObject", "url": SITE_URL + "/assets/favicon.svg"}},
            "image": [
                {"@type": "ImageObject", "url": SITE_URL + "/assets/cards/%s.png" % post["slug"], "width": 1080, "height": 1080},
                {"@type": "ImageObject", "url": SITE_URL + "/assets/og-cover.png", "width": 1200, "height": 630},
            ],
            "isPartOf": {"@id": SITE_URL + "/#website"},
            "about": [{"@type": "Thing", "name": t} for t in [post["category"]] + post["tags"]],
        },
        {
            "@type": "BreadcrumbList",
            "@id": post["url"] + "#breadcrumb",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE_URL + "/"},
                {"@type": "ListItem", "position": 2, "name": post["category"], "item": SITE_URL + "/#posts"},
                {"@type": "ListItem", "position": 3, "name": post["title"], "item": post["url"]},
            ],
        },
    ]
    if faqs:
        graph.append(faq_jsonld(faqs, post["url"]))
    jsonld = {"@context": "https://schema.org", "@graph": graph}

    html_doc = page_shell(
        title="%s | %s" % (post["title"], SITE_TITLE),
        description=post["summary"],
        canonical=post["url"],
        root=root,
        active="index.html#posts",
        body=body,
        og_type="article",
        head_extra=(
            '<meta property="article:published_time" content="%sT09:00:00+09:00">\n'
            '<meta property="article:section" content="%s">\n%s'
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="%s">\n'
            % (post["date_iso"], esc(post["category"]),
               "".join('<meta property="article:tag" content="%s">\n' % esc(t) for t in post["tags"]),
               esc(post["title"]))
            + jsonld_script(jsonld)
        ),
        body_class="page-post",
    )
    (ROOT / "posts" / ("%s.html" % post["slug"])).write_text(html_doc, encoding="utf-8")


def build_about(posts):
    paragraphs = "".join("<p>%s</p>" % esc(p) for p in ABOUT.get("paragraphs", []))
    principles = "".join(
        '<div class="principle"><strong>%s</strong><span>%s</span></div>' % (esc(p["title"]), esc(p["body"]))
        for p in ABOUT.get("principles", [])
    )
    body = (
        '<section class="page-hero"><div class="container container--narrow">'
        '<span class="eyebrow">%s</span><h1>%s</h1><p class="lead">%s</p>'
        '</div></section>'
        '<section class="about-body"><div class="container container--narrow">'
        '<div class="prose">%s</div>'
        '<div class="principle-list" style="margin-top:26px">%s</div>'
        '<div class="author-box" style="margin-top:26px"><div class="author-avatar" aria-hidden="true">%s</div>'
        '<div><h3>%s</h3><p>%s</p><p>%s</p></div></div>'
        '</div></section>'
        '<section class="section section--alt" style="padding-top:0;border-top:none"><div class="container container--narrow">%s%s</div></section>'
        % (
            esc(ABOUT.get("eyebrow", "ABOUT")), esc(ABOUT.get("title", "")), esc(ABOUT.get("lead", "")),
            paragraphs, principles, esc(AUTHOR[0]), esc(AUTHOR), esc(SITE.get("author_role", "")), esc(SITE.get("region", "")),
            cta_banner_html(), newsletter_signup_html(""),
        )
    )
    person_ld = {
        "@type": "Person",
        "@id": SITE_URL + "/#person",
        "name": AUTHOR,
        "url": SITE_URL + "/about.html",
        "jobTitle": "홈케어·침대(매트리스·프레임)·수면환경 전문가",
        "description": SITE.get("author_role", ""),
        "knowsAbout": ["수면 환경", "침실 습도", "결로·곰팡이", "매트리스 교체 시기", "매트리스 꺼짐·소음", "매트리스 경도", "침대 프레임 수평·하중", "침대 통기성", "실내 공기질", "침실 전자파", "공간 환경 진단"],
        "areaServed": [{"@type": "Place", "name": n} for n in SERVICE_AREA],
    }
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "AboutPage",
                "@id": SITE_URL + "/about.html#page",
                "name": "연구소 소개 — " + SITE_TITLE,
                "url": SITE_URL + "/about.html",
                "inLanguage": "ko",
                "isPartOf": {"@id": SITE_URL + "/#website"},
                "mainEntity": {"@id": SITE_URL + "/#person"},
                "about": {"@id": SITE_URL + "/#person"},
            },
            person_ld,
            {
                "@type": "WebSite",
                "@id": SITE_URL + "/#website",
                "name": SITE_TITLE,
                "url": SITE_URL + "/",
                "description": SITE["description"],
                "inLanguage": "ko",
                "publisher": {"@id": SITE_URL + "/#person"},
            },
        ],
    }
    html_doc = page_shell(
        title="연구소 소개 | %s" % SITE_TITLE,
        description=ABOUT.get("lead", SITE["description"]),
        canonical=SITE_URL + "/about.html",
        root="",
        active="about.html",
        body=body,
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="%s">\n' % esc("연구소 소개 — " + SITE_TITLE)
            + jsonld_script(jsonld)
        ),
        body_class="page-about",
    )
    (ROOT / "about.html").write_text(html_doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# 정책 페이지 3종 (/privacy/ · /terms/ · /contact/) — 애드센스 승인 필수 요건
# ---------------------------------------------------------------------------
PRIVACY_PROSE = """
<h2 id="p1">1. 총칙</h2>
<p>본 개인정보처리방침(이하 "방침")은 박상면의 수면·공간환경 연구소(이하 "연구소")가 운영하는 sleepspacelab.kr(이하 "사이트")와 사이트에서 제공하는 콘텐츠·무료 도구(이하 "서비스")를 이용하는 분들의 개인정보를 어떤 목적으로 수집하고, 어떻게 보관·파기하는지 안내합니다.</p>
<p>사이트에는 별도의 회원가입·로그인 기능이 없으며, 연구소는 서비스 제공에 필요한 최소한의 개인정보만 수집합니다.</p>

<h2 id="p2">2. 수집하는 개인정보 항목과 수집 방법</h2>
<h3>① 무료 방문 점검·상담 신청</h3>
<p>사이트의 신청 버튼으로 연결되는 Google Forms 신청서를 통해 아래 정보를 수집합니다.</p>
<ul>
<li><strong>필수 항목</strong>: 동네 / 아파트명, 현재 가장 관심 있는 항목, 연락받을 번호(문자·통화 가능), 개인정보 수집·이용 동의 여부</li>
<li><strong>선택 항목</strong>: 사용 중인 매트리스 대략 연수</li>
<li><strong>자동 수집 항목</strong>: 응답 제출 시각, 응답 접수 번호</li>
</ul>
<h3>② 이메일 소식 구독</h3>
<p>사이트의 이메일 소식 신청 폼에 이메일 주소를 입력해 주시면 아래 정보를 수집합니다.</p>
<ul>
<li><strong>필수 항목</strong>: 이메일 주소</li>
<li><strong>자동 수집 항목</strong>: 신청 시각, 확인(수신 동의) 시각, 메일 오픈·클릭 기록</li>
<li><strong>수집 방법</strong>: 사이트 이메일 소식 신청 폼(Loops 폼 엔드포인트)</li>
<li><strong>이용 목적</strong>: 신청 확인 메일과 침실 환경 정보·무료 도구 안내 메일(최대 3통 시리즈 포함) 발송</li>
<li><strong>보유 기간</strong>: 수신거부 또는 삭제 요청 시까지</li>
</ul>
<h3>③ 이메일 문의</h3>
<p>문의하기 페이지의 이메일로 직접 문의하시는 경우, 이메일 주소와 문의 본문에 적어 주신 내용을 수집합니다.</p>
<h3>④ 서비스 이용 과정에서 자동으로 수집되는 정보</h3>
<p>접속 IP 주소(익명 처리), 브라우저·기기 정보, 방문 페이지, 체류 시간, 유입 경로 등 이용 통계를 Google Analytics 4, Microsoft Clarity, PostHog를 통해 수집합니다. Microsoft Clarity는 쿠키를 사용하지 않으며 입력칸과 민감 영역은 가려서 기록됩니다.</p>
<h3>⑤ 무료 도구의 입력값</h3>
<p>습도·환기 계산기, 자가진단, 교체 시기 체크, 체크리스트, 베개 높이 찾기, 결로 방지용품 재단표 계산기 등 무료 도구에 입력하는 값은 이용자의 브라우저에서만 계산·저장(브라우저 저장소)되며, 연구소의 서버로 전송되거나 저장되지 않습니다.</p>

<h2 id="p3">3. 개인정보의 수집·이용 목적</h2>
<ul>
<li>무료 방문 점검 신청 접수, 일정 조율, 상담 회신 및 상담 기록 관리</li>
<li>이메일 소식 신청 확인 및 침실 환경 정보·무료 도구 안내 메일 발송</li>
<li>문의 응대 및 요청 사항 처리</li>
<li>사이트 이용 통계 분석과 콘텐츠·무료 도구 개선</li>
<li>광고를 게재하는 경우 광고 표시·측정 및 부정 이용 방지</li>
</ul>
<p>연구소는 수집한 정보를 위 목적 외로 이용하지 않으며, 개인정보를 제3자에게 판매하지 않습니다.</p>

<h2 id="p4">4. 개인정보의 보유 및 이용 기간</h2>
<p>수집·이용 목적이 달성되면 지체 없이 파기하는 것을 원칙으로 하며, 항목별 보관 기간은 아래와 같습니다.</p>
<ul>
<li><strong>무료 방문 점검·상담 신청 정보</strong>: 접수일로부터 6개월 동안 보관 후 파기합니다. 상담·점검 종료 후에는 그보다 먼저 파기할 수 있으며, 정보주체가 삭제를 요청하면 지체 없이 파기합니다.</li>
<li><strong>이메일 소식 구독 정보</strong>(이메일 주소·신청 및 확인 기록·오픈·클릭 기록): 수신거부 또는 삭제를 요청하실 때까지 보관하며, 요청 시 지체 없이 파기합니다.</li>
<li><strong>이메일 문의</strong>: 응대 완료 후 지체 없이 파기합니다(늦어도 1년 이내).</li>
<li><strong>이용 통계 데이터</strong>: Google Analytics 4·Microsoft Clarity·PostHog의 데이터 보존 기간 설정에 따라 보관 후 자동 삭제됩니다.</li>
<li>관계 법령에 따라 보관이 필요한 경우에는 해당 기간 동안 보관합니다.</li>
</ul>

<h2 id="p5">5. 개인정보의 파기 절차 및 방법</h2>
<p>보관 기간이 지나거나 목적이 달성된 개인정보는 내부 절차에 따라 지체 없이 파기합니다. 전자적 파일은 복구할 수 없는 방법으로 삭제하고, 종이 문서가 있는 경우 분쇄합니다. 상담 관리 시트에 저장된 기록은 해당 행을 삭제하는 방법으로 파기합니다.</p>

<h2 id="p6">6. 개인정보의 제3자 제공</h2>
<p>연구소는 이용자의 개인정보를 원칙적으로 제3자에게 제공하지 않습니다. 다만 법률에 특별한 규정이 있거나 수사·재판 등 법령에 따른 적법한 요청이 있는 경우에는 예외로 합니다.</p>

<h2 id="p7">7. 개인정보 처리의 위탁 및 국외 이전</h2>
<p>사이트는 아래의 외부 서비스(Google LLC 등)를 이용하며, 그 과정에서 개인정보가 국외(미국 등)의 서버에 저장·처리될 수 있습니다.</p>
<ul>
<li><strong>Google Forms · Google Sheets</strong>: 무료 방문 점검 신청 접수 및 상담 관리 / 이전 항목: 신청서에 적어 주신 정보 / 보유 기간: 위 4항의 보관 기간</li>
<li><strong>Gmail (Google)</strong>: 이메일 문의 응대 / 이전 항목: 이메일 주소, 문의 내용 / 보유 기간: 문의 응대 완료 시까지</li>
<li><strong>Google Analytics 4 (Google)</strong>: 이용 통계 분석 / 이전 항목: 익명화된 접속·이용 정보 / 보유 기간: Google Analytics 보존 설정에 따름</li>
<li><strong>Google AdSense (Google)</strong>: 광고를 게재하는 경우 광고 표시·측정 / 이전 항목: 쿠키 기반 이용 정보 / 보유 기간: Google 정책에 따름</li>
<li><strong>Microsoft Clarity (Microsoft Corporation)</strong>: 히트맵·세션 리플레이 기반 이용 통계 분석 / 이전 항목: 마스킹된 화면·클릭·스크롤 정보, 기기 정보 / 보유 기간: Microsoft Clarity 보존 설정에 따름</li>
<li><strong>PostHog (PostHog, Inc., 미국 US Cloud)</strong>: 이벤트·유입 통계 분석 / 이전 항목: 익명화된 페이지뷰·도구 이용 이벤트 / 보유 기간: PostHog 보존 설정에 따름</li>
<li><strong>Loops (Loops, Inc., 미국)</strong>: 이메일 소식 신청 확인 메일과 안내 메일 발송, 발송·오픈·클릭 통계 관리 / 국외 이전 항목: 이메일 주소, 오픈·클릭 이벤트 / 이전 국가: 미국 / 이전 시기 및 방법: 이메일 소식 신청 즉시, 정보통신망을 통한 전송 / 보유 기간: 수신거부 또는 삭제 요청 시까지 / 이전받는 자의 이용 목적: 이메일 발송 대행 / 수신거부·삭제 요청: 메일 하단 수신거부 링크 또는 sleepspacelab.kr@gmail.com</li>
</ul>

<h2 id="p8">8. 쿠키 및 유사 기술, 이용 통계·광고 고지</h2>
<p>쿠키는 웹사이트가 이용자의 브라우저에 저장하는 작은 정보 파일입니다. 사이트는 아래와 같은 목적으로 쿠키를 사용합니다.</p>
<h3>① Google Analytics 4 (이용 통계)</h3>
<p>Google Analytics 4는 쿠키(예: _ga, _ga_*)를 이용해 방문 횟수, 방문 페이지, 체류 시간, 기기·유입 경로 등을 통계로 수집합니다. 개인을 직접 식별하지 않는 통계 목적이며, 브라우저 부가기능(<a href="https://tools.google.com/dlpage/gaoptout" target="_blank" rel="noopener">Google 애널리틱스 차단</a>)이나 브라우저 설정으로 수집을 거부할 수 있습니다.</p>
<h3>② Google AdSense (광고 쿠키)</h3>
<p>사이트에 Google AdSense 광고를 게재하게 되면, Google과 제3자 공급업체가 쿠키를 사용하여 이용자의 이전 방문 기록(이 사이트 및 다른 웹사이트)을 기반으로 광고를 표시할 수 있습니다. 이용자는 <a href="https://adssettings.google.com" target="_blank" rel="noopener">Google 광고 설정</a>에서 맞춤형 광고를 사용 중지하거나, <a href="https://www.aboutads.info/choices" target="_blank" rel="noopener">www.aboutads.info/choices</a>에서 제3자 공급업체의 맞춤형 광고 쿠키 사용을 거부할 수 있습니다. Google이 파트너 사이트의 정보를 어떻게 사용하는지는 <a href="https://policies.google.com/technologies/partner-sites" target="_blank" rel="noopener">Google의 파트너 사이트 데이터 사용 안내</a>에서 확인할 수 있습니다.</p>
<h3>③ Microsoft Clarity · PostHog (이용 통계)</h3>
<p>Microsoft Clarity는 쿠키를 저장하지 않고 방문 페이지의 히트맵과 세션 리플레이(입력칸·민감 영역은 마스킹)를 수집해 페이지 구성 개선에 사용합니다. PostHog는 방문·도구 이용 이벤트 통계를 수집하며, 세션 리플레이와 자동 수집은 꺼져 있고 브라우저의 추적 방지(DNT) 설정 시에는 전송하지 않습니다.</p>
<h3>④ 쿠키 저장 거부·삭제 방법</h3>
<p>사용하는 브라우저의 설정에서 쿠키 저장을 거부하거나 저장된 쿠키를 삭제할 수 있습니다. 다만 화면 테마, 체크리스트 저장 등 일부 기능이 정상 동작하지 않을 수 있습니다.</p>
<h3>⑤ EEA(유럽경제지역)·영국·스위스 이용자</h3>
<p>해당 지역에서 광고가 게재되는 경우, Google 인증 동의 관리 플랫폼(CMP)을 통해 광고 쿠키와 개인정보 사용에 대한 동의를 요청합니다. 동의하지 않아도 사이트와 무료 도구는 이용할 수 있으며, 동의는 언제든지 철회할 수 있습니다.</p>

<h2 id="p9">9. 제휴·외부 링크 안내</h2>
<p>사이트의 일부 글에는 제휴 마케팅 링크(예: 쿠팡 파트너스)가 포함될 수 있으며, 제휴 링크를 통해 상품을 구매·이용하는 경우 연구소가 일정 수수료를 받을 수 있습니다. 이는 대가성 고지에 해당하며, 콘텐츠의 기준과 판단에는 영향을 주지 않습니다. 제휴 링크를 포함한 외부 사이트에는 해당 사업자의 개인정보처리방침이 적용되므로, 외부 사이트의 쿠키·정보 수집은 해당 사업자에게 문의해 주세요.</p>

<h2 id="p10">10. 정보주체의 권리·의무 및 행사 방법</h2>
<p>이용자는 언제든지 자신의 개인정보에 대해 열람, 정정, 삭제, 처리 정지를 요청할 수 있으며, 수집·이용 동의를 철회할 수 있습니다. <a href="../contact/index.html">문의하기</a> 페이지의 이메일로 요청하시면 본인 확인 후 지체 없이 처리해 드립니다. 상담 신청을 철회하거나 이메일 소식 수신을 원하지 않으시면 메일 하단의 수신거부 링크를 누르시거나 같은 이메일로 알려 주세요.</p>

<h2 id="p11">11. 아동의 개인정보</h2>
<p>사이트는 만 14세 미만 아동을 대상으로 하지 않으며, 아동의 개인정보를 의도적으로 수집하지 않습니다. 아동의 개인정보가 수집된 사실을 알게 된 경우 지체 없이 파기합니다.</p>

<h2 id="p12">12. 개인정보의 안전성 확보 조치</h2>
<ul>
<li>개인정보에 접근할 수 있는 계정·권한을 최소한으로 제한하고, 접속 기록이 남는 계정으로 관리합니다.</li>
<li>사이트는 HTTPS(SSL) 암호화 통신으로 제공하며, 상담 신청 응답 시트는 비공개로 관리합니다.</li>
<li>무료 도구의 입력값은 브라우저에서만 처리되어 서버로 전송되지 않습니다.</li>
</ul>

<h2 id="p13">13. 개인정보 보호책임자 및 문의처</h2>
<ul>
<li><strong>개인정보 보호책임자</strong>: 박상면 (박상면의 수면·공간환경 연구소 운영자)</li>
<li><strong>문의 이메일</strong>: <a href="mailto:sleepspacelab.kr@gmail.com">sleepspacelab.kr@gmail.com</a> (<a href="../contact/index.html">문의하기</a>)</li>
</ul>
<p>개인정보 침해로 구제를 받고자 하는 경우 아래 기관에 도움을 요청할 수 있습니다.</p>
<ul>
<li>개인정보분쟁조정위원회: 1833-6972 (<a href="https://www.kopico.go.kr" target="_blank" rel="noopener">www.kopico.go.kr</a>)</li>
<li>개인정보침해신고센터: 국번 없이 118 (<a href="https://privacy.kisa.or.kr" target="_blank" rel="noopener">privacy.kisa.or.kr</a>)</li>
<li>대검찰청: 국번 없이 1301 (<a href="https://www.spo.go.kr" target="_blank" rel="noopener">www.spo.go.kr</a>)</li>
<li>경찰청: 국번 없이 182 (<a href="https://ecrm.cyber.go.kr" target="_blank" rel="noopener">ecrm.cyber.go.kr</a>)</li>
</ul>

<h2 id="p14">14. 방침의 변경</h2>
<p>이 방침은 내용이 바뀌거나 관계 법령·서비스가 변경되면 개정할 수 있으며, 개정 시 시행 전에 사이트에 게시하고 시행일과 최종 개정일을 표시합니다. 이 방침은 2026년 12월 27일부터 시행하며, 2026년 12월 29일 이메일 소식 구독의 수집 항목·보유 기간과 Loops(Loops, Inc.) 국외 이전 안내를 추가했습니다.</p>
"""

TERMS_PROSE = """
<h2 id="t1">제1조 (목적)</h2>
<p>본 약관은 박상면의 수면·공간환경 연구소(이하 "연구소")가 운영하는 sleepspacelab.kr(이하 "사이트") 및 사이트가 제공하는 글·인포그래픽·PDF 점검표(이하 "콘텐츠")와 무료 도구의 이용 조건과 절차, 이용자와 연구소의 권리·의무 및 책임 사항을 정하는 것을 목적으로 합니다.</p>

<h2 id="t2">제2조 (정의)</h2>
<ol>
<li>"사이트"란 연구소가 운영하는 웹사이트(sleepspacelab.kr)를 말합니다.</li>
<li>"콘텐츠"란 사이트에 게시된 글, 이미지, 인포그래픽, PDF 점검표를 말합니다.</li>
<li>"무료 도구"란 습도·환기 계산기, 자가진단, 교체 시기 체크, 체크리스트, 베개 높이 찾기, 결로 방지용품 재단표 계산기 등 사이트에서 무료로 제공하는 계산기·도구를 말합니다.</li>
<li>"이용자"란 사이트에 접속하여 콘텐츠와 무료 도구를 이용하는 분을 말합니다.</li>
</ol>

<h2 id="t3">제3조 (약관의 효력 및 변경)</h2>
<ol>
<li>본 약관은 사이트에 게시함으로써 효력이 발생합니다.</li>
<li>연구소는 필요에 따라 약관을 변경할 수 있으며, 변경된 약관은 사이트에 게시한 날부터 적용합니다. 이용자에게 중요한 내용은 시행 전에 안내합니다.</li>
<li>변경된 약관에 동의하지 않는 이용자는 사이트 이용을 중단할 수 있습니다.</li>
</ol>

<h2 id="t4">제4조 (서비스의 제공)</h2>
<ol>
<li>연구소는 콘텐츠와 무료 도구를 무료로 제공합니다. 무료 도구는 별도 회원가입이나 결제 없이 이용할 수 있습니다.</li>
<li>연구소는 사이트의 내용·구성·기능을 변경하거나 제공을 중단할 수 있으며, 서비스 중단으로 발생한 손해에 대해서는 책임을 지지 않습니다. 다만 안정적인 운영을 위해 노력합니다.</li>
<li>사이트는 정기 점검, 시스템 장애, 통신 두절 등 불가항력적인 사유로 일시 중단될 수 있습니다.</li>
</ol>

<h2 id="t5">제5조 (이용자의 의무)</h2>
<ol>
<li>이용자는 콘텐츠와 무료 도구를 참고 자료로만 활용하며, 중요한 결정은 의료진·제조사·전문가 등과 상담해 판단해야 합니다.</li>
<li>이용자는 사이트 운영을 방해하는 행위(자동화된 대량 요청, 서버 부하 유발, 취약점 탐색 등)를 해서는 안 됩니다.</li>
<li>이용자는 콘텐츠를 무단으로 복제·배포·판매하거나 상업적으로 재이용할 수 없습니다. 다만 출처(해당 페이지의 URL)를 표시한 개인적·비상업적 인용은 허용됩니다.</li>
</ol>

<h2 id="t6">제6조 (지식재산권)</h2>
<ol>
<li>사이트의 콘텐츠(글, 인포그래픽, 도구 화면, 디자인, PDF)에 대한 저작권은 연구소 또는 정당한 권리자에게 있습니다.</li>
<li>이용자는 연구소의 사전 동의 없이 콘텐츠를 복제·수정·배포하거나 상업적으로 이용할 수 없습니다.</li>
<li>인용할 때에는 글 제목과 URL 등 출처를 밝혀 주세요.</li>
</ol>

<h2 id="t7">제7조 (면책 고지 및 주의사항)</h2>
<ol>
<li>사이트의 모든 콘텐츠와 무료 도구의 결과는 일반적인 정보 제공 및 교육 목적의 내용이며, 의학적 진단·치료·처방을 대신하지 않습니다. 건강에 대한 걱정이 계속되면 의료진과 상담하시기 바랍니다.</li>
<li>무료 도구의 결과는 이용자가 입력한 값과 일반적인 기준을 바탕으로 한 추정치입니다. 주거 환경·제품·계절·개인차에 따라 실제와 다를 수 있으며, 정확성과 완전성을 보장하지 않습니다.</li>
<li>제품의 상태·수명·교체 시기·설치 방법 등은 제조사 설명서와 현장 상태를 우선으로 하며, 콘텐츠만으로 판단해 발생한 결과에 대해 연구소는 책임을 지지 않습니다.</li>
<li>사이트에는 외부 사이트로 연결되는 링크와 제휴 마케팅 링크(예: 쿠팡 파트너스)가 포함될 수 있습니다. 제휴 링크를 통한 거래는 이용자와 해당 사업자 사이에서 이루어지며, 연구소는 외부 사이트의 내용·상품·거래·개인정보 처리에 대해 책임을 지지 않습니다. 연구소는 제휴 링크를 통한 구매에 대해 일정 수수료를 받을 수 있습니다.</li>
<li>무료 방문 점검·상담 신청은 신청 자체로 비용이 청구되지 않으며, 세부 내용은 신청 후 안내드리는 절차와 현장 확인을 따릅니다.</li>
<li>천재지변, 시스템 장애, 통신 장애 등 연구소가 통제할 수 없는 사유로 발생한 손해에 대해서는 책임을 지지 않습니다.</li>
</ol>

<h2 id="t8">제8조 (손해배상)</h2>
<ol>
<li>연구소는 무료로 제공되는 콘텐츠·무료 도구의 이용과 관련하여 고의 또는 중대한 과실이 없는 한 이용자에게 발생한 손해에 대해 책임을 지지 않습니다.</li>
<li>이용자가 본 약관을 위반하여 연구소에 손해를 입힌 경우 이용자는 이를 배상해야 합니다.</li>
</ol>

<h2 id="t9">제9조 (준거법 및 분쟁 해결)</h2>
<ol>
<li>본 약관은 대한민국 법령에 따라 해석됩니다.</li>
<li>사이트 이용과 관련한 분쟁은 상호 협의로 해결하며, 협의가 이루어지지 않는 경우 대한민국 법원의 관할에 따릅니다.</li>
</ol>

<h2 id="t10">제10조 (문의)</h2>
<p>본 약관에 대한 문의는 <a href="../contact/index.html">문의하기</a> 페이지 또는 이메일(<a href="mailto:sleepspacelab.kr@gmail.com">sleepspacelab.kr@gmail.com</a>)로 연락해 주세요.</p>
<p>본 약관은 2026년 12월 27일부터 시행합니다.</p>
"""


def _policy_jsonld(page_type, name, description, url):
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": page_type,
                "@id": url + "#webpage",
                "url": url,
                "name": name,
                "description": description,
                "inLanguage": "ko",
                "isPartOf": {"@id": SITE_URL + "/#website"},
                "about": {"@id": SITE_URL + "/#person"},
                "publisher": {"@id": SITE_URL + "/#person"},
                "dateModified": POLICY_UPDATED,
            },
            {
                "@type": "BreadcrumbList",
                "@id": url + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": name, "item": url},
                ],
            },
        ],
    }


def _policy_toc_html(prose_html: str) -> str:
    """정책 페이지의 h2 id를 모아 접이식 목차(details)를 만든다. (2026-12-27 2차 검수)"""
    items = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', prose_html, flags=re.S)
    if len(items) < 3:
        return ""
    lis = "".join(
        '<li><a href="#%s">%s</a></li>' % (esc(i), re.sub(r"<[^>]+>", "", t).strip())
        for i, t in items
    )
    return (
        '<details class="policy-toc">'
        '<summary>이 페이지 목차 (%d개 항목)</summary>'
        '<ol>%s</ol></details>'
        % (len(items), lis)
    )


def _write_policy_page(*, slug, page_type, h1, eyebrow, lead, meta_line, description, prose_html, card_html=""):
    root = "../"
    canonical = "%s/%s/" % (SITE_URL, slug)
    toc_html = _policy_toc_html(prose_html)
    body = (
        '<section class="page-hero"><div class="container container--narrow">'
        '<span class="eyebrow">%s</span><h1>%s</h1><p class="lead">%s</p><p class="policy-meta">%s</p>'
        '</div></section>'
        '<section class="about-body"><div class="container container--narrow">'
        '%s%s'
        '<div class="prose">%s</div>'
        '<nav class="policy-nav" aria-label="정책 및 안내 문서">'
        '<a href="%sprivacy/index.html">개인정보처리방침</a>'
        '<a href="%sterms/index.html">이용약관</a>'
        '<a href="%scontact/index.html">문의하기</a>'
        '<a href="%sabout.html">연구소 소개</a>'
        '<a href="%sindex.html">홈으로</a>'
        '</nav>'
        '</div></section>'
        % (
            esc(eyebrow), esc(h1), esc(lead), esc(meta_line),
            card_html, toc_html, prose_html,
            root, root, root, root, root,
        )
    )
    jsonld = _policy_jsonld(page_type, h1, description, canonical)
    html_doc = page_shell(
        title="%s | %s" % (h1, SITE_TITLE),
        description=description,
        canonical=canonical,
        root=root,
        active="",
        body=body,
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="%s">\n' % esc("%s — %s" % (h1, SITE_TITLE))
            + jsonld_script(jsonld)
        ),
        body_class="page-policy page-policy-%s" % slug,
    )
    out_dir = ROOT / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")


def build_privacy():
    _write_policy_page(
        slug="privacy",
        page_type="WebPage",
        h1="개인정보처리방침",
        eyebrow="PRIVACY POLICY",
        lead="박상면의 수면·공간환경 연구소는 사이트를 이용하는 분들의 개인정보를 소중히 다루며, 어떤 정보를 어떤 목적으로 수집하고 어떻게 보관·파기하는지 이 방침에서 안내합니다.",
        meta_line="시행일 2026-12-27 · 최종 개정일 2026-12-29",
        description=(
            "박상면의 수면·공간환경 연구소(sleepspacelab.kr)의 개인정보처리방침입니다. 수집 항목, 이용 목적, "
            "보관 기간과 파기 방법, 이메일 소식 구독(Loops 국외 이전), Google Analytics·AdSense 광고 쿠키 고지, Microsoft Clarity·PostHog 이용 통계, EEA 동의 안내, 정보주체의 권리와 문의처를 설명합니다."
        ),
        prose_html=PRIVACY_PROSE,
    )


def build_terms():
    _write_policy_page(
        slug="terms",
        page_type="WebPage",
        h1="이용약관",
        eyebrow="TERMS OF USE",
        lead="사이트와 무료 도구·콘텐츠를 이용하기 전에 아래 이용 조건과 면책 고지를 확인해 주세요.",
        meta_line="시행일 2026-12-27 · 최종 개정일 2026-12-27",
        description=(
            "박상면의 수면·공간환경 연구소(sleepspacelab.kr) 이용약관입니다. 콘텐츠와 무료 도구 이용 조건, 지식재산권, "
            "의학 정보 면책 고지, 제휴 링크 고지, 분쟁 해결 기준을 안내합니다."
        ),
        prose_html=TERMS_PROSE,
    )


def build_contact():
    email = (SITE.get("email") or "").strip()
    email_safe = esc(email)
    mailto = "mailto:%s" % email_safe
    cta_url = (CTA.get("url") or "").strip()
    form_btn = (
        '<a class="btn btn-ghost btn-sm" href="%s" target="_blank" rel="noopener">무료 방문 점검 신청서 열기 (30초)</a>' % esc(cta_url)
    ) if cta_url else ""
    card_html = (
        '<div class="contact-card">'
        '<span class="eyebrow">EMAIL</span>'
        '<p class="contact-email"><a href="%s">%s</a></p>'
        '<p>콘텐츠 오류·제안, 광고·제휴, 개인정보 관련 요청을 받는 공식 문의 이메일입니다. 보통 평일 기준 2~3일 정도 걸립니다.</p>'
        '<p class="contact-actions"><a class="btn btn-primary btn-sm" href="%s">이메일 보내기</a>%s</p>'
        '</div>'
        % (mailto, email_safe, mailto, form_btn)
    )
    form_line = (
        '<p><a class="btn btn-primary btn-sm" href="%s" target="_blank" rel="noopener">무료 방문 점검 신청서 열기 (30초)</a></p>' % esc(cta_url)
    ) if cta_url else ""
    prose = (
        '<h2 id="c1">1. 문의 이메일</h2>'
        '<p>모든 문의는 이메일 <a href="%s">%s</a>로 받고 있습니다. 아래 내용을 함께 적어 주시면 확인이 빠릅니다.</p>'
        '<ul>'
        '<li>문의 유형(콘텐츠 오류·제안 / 광고·제휴 / 개인정보 요청 / 상담 일정 변경 등)</li>'
        '<li>관련 페이지 주소(글이나 도구의 URL)</li>'
        '<li>회신받을 이메일 주소</li>'
        '</ul>'
        '<h2 id="c2">2. 무료 방문 점검 신청</h2>'
        '<p>경기북부·서울북부 지역의 무료 침대·침실 방문 점검은 아래 신청서(Google Forms)로 접수합니다. 방문 가능 지역이 아니어도 비대면 상담은 전국에서 신청할 수 있습니다.</p>'
        '%s'
        '<p>신청서에는 동네 / 아파트명, 관심 항목, 연락받을 번호, 개인정보 수집·이용 동의 여부를 적습니다(매트리스 사용 연수는 선택). 수집 항목과 보관 기간은 <a href="../privacy/index.html">개인정보처리방침</a>에서 확인할 수 있습니다.</p>'
        '<h2 id="c3">3. 이런 문의를 받습니다</h2>'
        '<ul>'
        '<li><strong>콘텐츠·무료 도구 오류 제보와 개선 제안</strong> — 계산 결과가 이상하거나 설명이 이해되지 않는 부분, 오탈자 등</li>'
        '<li><strong>광고·제휴·협업 문의</strong> — 광고 게재, 제휴, 콘텐츠 협업 제안</li>'
        '<li><strong>개인정보 관련 요청</strong> — 상담 신청 정보의 열람·정정·삭제·처리 정지, 동의 철회</li>'
        '<li><strong>상담 신청 후 일정 변경·취소</strong> — 신청하신 연락처와 동네를 함께 알려 주세요</li>'
        '</ul>'
        '<h2 id="c4">4. 안내 사항</h2>'
        '<ul>'
        '<li>사이트에는 특정 고객의 개인정보나 내부 영업 자료를 게시하지 않으며, 문의 답변에서도 이를 공유하지 않습니다.</li>'
        '<li>방문 점검·상담 관련 개별 사정은 신청서 접수 후 안내드리는 채널에서 다룹니다.</li>'
        '<li>의학적 진단·치료에 대한 개별 상담은 드리지 않습니다. 건강에 대한 걱정이 계속되면 의료진과 상담하시길 권합니다.</li>'
        '<li>답변은 사실 확인과 일정에 따라 평일 기준 2~3일 정도 걸릴 수 있습니다.</li>'
        '</ul>'
        % (mailto, email_safe, form_line)
    )
    _write_policy_page(
        slug="contact",
        page_type="ContactPage",
        h1="문의하기",
        eyebrow="CONTACT",
        lead="콘텐츠 오류·제안, 광고·제휴, 개인정보 관련 요청, 무료 방문 점검 신청을 이 페이지에서 안내합니다.",
        meta_line="공식 문의 이메일 %s · 무료 방문 점검 신청서 연결" % email,
        description=(
            "박상면의 수면·공간환경 연구소(sleepspacelab.kr) 문의 안내입니다. 콘텐츠 오류·제안, 광고·제휴, 개인정보 요청은 "
            "이메일 sleepspacelab.kr@gmail.com으로, 경기북부·서울북부 무료 방문 점검은 신청서로 접수합니다."
        ),
        prose_html=prose,
        card_html=card_html,
    )


def build_diagnosis(posts):
    """30초 침실 결로·곰팡이 위험도 자가진단 페이지 (/diagnosis/index.html)."""
    template = render_template("diagnosis.html")
    cta_url = CTA.get("url", "") or "#"
    cta_label = DIAGNOSIS_GRADES[0]["cta"]  # 초기 등급(안심) 기준 — 결과 표시 시 등급별로 JS가 교체
    related = "".join(post_card_html(p, "../") for p in posts[:3])
    body = (
        template
        .replace("{{ROOT}}", "../")
        .replace("{{QUIZ_HTML}}", diag_quiz_html())
        .replace("{{QUIZ_JSON}}", diag_data_json())
        .replace("{{FAQ_HTML}}", diag_faq_html())
        .replace("{{RELATED_POSTS}}", related)
        .replace("{{CTA_URL}}", esc(cta_url))
        .replace("{{CTA_LABEL}}", esc(cta_label))
        .replace("{{CTA_ASSURE}}", cta_assure_html())
        .replace("{{CTA_BANNER}}", cta_banner_html("../"))
        .replace("{{CTA_PDF_BUTTON}}", cta_pdf_button_html("../"))
        .replace("{{CTA_VISIT_NOTE}}", visit_note_html())
        .replace("{{CONTACT_BRIDGE}}", contact_bridge_html("diagnosis", "../", inset=True))
    )
    description = (
        "30초면 끝나는 침실 결로·곰팡이 위험도 자가진단. 결로·겨울 습도·환기 빈도·매트리스 하단 통풍·"
        "벽면 곰팡이·침구 눅눅함 6개 문항으로 위험 등급(안심·주의·위험)과 맞춤 실천 팁 3가지를 바로 알려드립니다."
    )
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage",
                "@id": DIAGNOSIS_URL,
                "name": "30초 침실 결로·곰팡이 위험도 자가진단 — " + SITE_TITLE,
                "description": description,
                "url": DIAGNOSIS_URL,
                "inLanguage": "ko",
                "isPartOf": {"@id": SITE_URL + "/#website"},
                "author": {"@type": "Person", "@id": SITE_URL + "/#person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
                "primaryImageOfPage": {"@type": "ImageObject", "url": SITE_URL + "/assets/og-cover.png", "width": 1200, "height": 630},
            },
            {
                "@type": "WebApplication",
                "@id": DIAGNOSIS_URL + "#tool",
                "name": "30초 침실 결로·곰팡이 위험도 자가진단",
                "url": DIAGNOSIS_URL,
                "description": description,
                "applicationCategory": "LifestyleApplication",
                "operatingSystem": "Any",
                "browserRequirements": "HTML5, JavaScript",
                "isAccessibleForFree": True,
                "inLanguage": "ko",
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
                "author": {"@type": "Person", "@id": SITE_URL + "/#person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
                "isPartOf": {"@id": DIAGNOSIS_URL},
            },
            {
                "@type": "BreadcrumbList",
                "@id": DIAGNOSIS_URL + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "30초 침실 결로·곰팡이 위험도 자가진단", "item": DIAGNOSIS_URL},
                ],
            },
            faq_jsonld(DIAGNOSIS_FAQS, DIAGNOSIS_URL),
        ],
    }
    html_doc = page_shell(
        title="30초 침실 결로·곰팡이 위험도 자가진단 | %s" % SITE_TITLE,
        description=description,
        canonical=DIAGNOSIS_URL,
        root="../",
        active="diagnosis/index.html",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="30초 침실 결로·곰팡이 위험도 자가진단">\n'
            '<link rel="stylesheet" href="../assets/diagnosis.css">\n'
            % ()
            + jsonld_script(jsonld)
        ),
        body_class="page-diagnosis",
    )
    out_dir = ROOT / "diagnosis"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# 무료 미니 도구 2탄 — 겨울 침실 적정 습도·환기 계산기 (/humidity-calc/)
# ---------------------------------------------------------------------------
HUMIDITY_FAQS = [
    {"q": "이 계산기는 어떤 기준으로 목표 습도를 계산하나요?",
     "a": "국토교통부 공동주택 결로 방지를 위한 설계기준의 창틀·창짝 온도차이비율(TDR) 상한 0.28을 보수적으로 가정해 창 표면 온도를 어림하고, 표면 온도보다 1℃ 낮은 이슬점이 되는 습도를 마그누스 근사식으로 역산합니다. 여기에 일반 쾌적 하한 40%와 집먼지진드기 억제 상한 55%를 적용하고, 창에 결로가 보이면 상한을 3~5%p 더 낮춥니다."}, 
    {"q": "결로가 없는데도 55%로 제한하는 이유는 무엇인가요?",
     "a": "습도가 55%를 넘으면 집먼지진드기가 번식하기 쉬워지고 60% 이상에서는 곰팡이가 활발해집니다. 결로가 없더라도 침실 습도는 45~55% 구간을 목표로 관리하는 것이 알레르기·곰팡이 예방에 유리합니다. 바깥이 덜 추운 날은 계산상 상한이 55%로 유지됩니다."},
    {"q": "바깥 기온이 영상이면 결과가 달라지나요?",
     "a": "네. 바깥 기온이 올라가면 창 표면 온도가 높아져 결로 방지 상한이 올라가고, 목표 범위는 일반 권장 상한인 55%에 가까워집니다. 다만 실제 창·벽 표면 온도는 단열과 바람에 따라 달라지므로 온습도계로 매일 확인하는 것이 좋습니다."},
    {"q": "단순 이슬점 근사 공식은 어떻게 쓰나요?",
     "a": "Td ≈ T − (100 − RH) ÷ 5 입니다. 실내 20℃·습도 50%면 20 − 50 ÷ 5 = 10℃(정확한 값 약 9.3℃), 60%면 20 − 40 ÷ 5 = 12℃(약 12.0℃)로 어림할 수 있습니다. 계산기는 더 정확한 마그누스 근사식을 쓰고, 화면에는 단순 근사식 값도 함께 보여줍니다."},
    {"q": "입력한 온도와 습도는 저장되거나 전송되나요?",
     "a": "아니요. 모든 계산은 지금 보고 있는 브라우저 안에서만 이루어지며, 입력값과 결과는 어느 서버로도 전송·저장되지 않습니다. 브라우저를 닫으면 사라집니다."},
]


def tool_faq_html(faqs) -> str:
    return '<div class="faq">%s</div>' % "".join(
        '<details><summary>%s</summary><p>%s</p></details>' % (esc(f["q"]), esc(f["a"])) for f in faqs
    )


def tool_page_jsonld(*, page_url, name, description, faqs, breadcrumb_name):
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage",
                "@id": page_url,
                "name": name + " — " + SITE_TITLE,
                "description": description,
                "url": page_url,
                "inLanguage": "ko",
                "isPartOf": {"@id": SITE_URL + "/#website"},
                "author": {"@type": "Person", "@id": SITE_URL + "/#person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
                "primaryImageOfPage": {"@type": "ImageObject", "url": SITE_URL + "/assets/og-cover.png", "width": 1200, "height": 630},
            },
            {
                "@type": "WebApplication",
                "@id": page_url + "#tool",
                "name": name,
                "url": page_url,
                "description": description,
                "applicationCategory": "LifestyleApplication",
                "operatingSystem": "Any",
                "browserRequirements": "HTML5, JavaScript",
                "isAccessibleForFree": True,
                "inLanguage": "ko",
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
                "author": {"@type": "Person", "@id": SITE_URL + "/#person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
                "isPartOf": {"@id": page_url},
            },
            {
                "@type": "BreadcrumbList",
                "@id": page_url + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "무료 도구", "item": SITE_URL + "/#tools"},
                    {"@type": "ListItem", "position": 3, "name": breadcrumb_name, "item": page_url},
                ],
            },
            faq_jsonld(faqs, page_url),
        ],
    }


def build_humidity_calc(posts):
    """겨울 침실 적정 습도·환기 계산기 페이지 (/humidity-calc/index.html)."""
    cta_url = CTA.get("url", "") or "#"
    cta_label = CTA.get("button_label", "무료 방문 점검 신청하기 (30초)")
    faqs = HUMIDITY_FAQS
    by_slug = {p["slug"]: p for p in posts}
    picks = [by_slug[s] for s in ("uijeongbu-apartment-winter-condensation", "bedroom-humidity-air-quality", "bed-frame-level-breathability") if s in by_slug][:3]
    related = "".join(post_card_html(p, "../") for p in picks)

    body = '''<div class="tool-page">
<nav class="container tool-breadcrumb" aria-label="breadcrumb">
<ol class="breadcrumb"><li><a href="../index.html">홈</a></li><li><a href="../index.html#tools">도구</a></li><li aria-current="page">겨울 침실 적정 습도·환기 계산기</li></ol>
</nav>

<section class="page-hero tool-hero">
<div class="container tool-hero-grid">
<div class="tool-hero-copy">
<span class="eyebrow">FREE TOOL · 계산기 2탄</span>
<h1>겨울 침실<br>적정 습도·환기 계산기</h1>
<p class="lead">실내 온도, 현재 습도, 바깥 기온, 창 결로 여부만 넣으면 <strong>결로 방지 기준에 맞는 목표 습도</strong>와 <strong>하루 환기 횟수·시간</strong>을 바로 알려드려요.</p>
<ul class="tool-facts"><li>4개 입력 · 약 20초</li><li>회원가입·설치 없음</li><li>입력값은 브라우저 밖으로 나가지 않아요</li></ul>
<a class="btn btn-gold" href="#calcCard">바로 계산하기 ↓</a>
</div>
<div class="tool-hero-art">
<svg viewBox="0 0 360 280" role="img" aria-label="창문에 맺힌 결로 방울과 습도 45~55% 게이지를 표현한 일러스트">
<title>결로와 적정 습도 게이지 일러스트</title>
<rect x="0" y="0" width="360" height="280" rx="24" fill="var(--surface)" stroke="var(--line)"/>
<rect x="26" y="30" width="178" height="160" rx="14" fill="var(--ig-blue-soft)" stroke="var(--ig-blue)" stroke-width="2"/>
<line x1="115" y1="30" x2="115" y2="190" stroke="var(--ig-blue)" stroke-width="3"/>
<line x1="26" y1="110" x2="204" y2="110" stroke="var(--ig-blue)" stroke-width="3"/>
<rect x="26" y="190" width="178" height="12" rx="4" fill="var(--ig-blue)" opacity=".55"/>
<g fill="var(--ig-blue)" opacity=".9">
<path d="M56 150c0-8 6-15 6-15s6 7 6 15a6 6 0 0 1-12 0z"/>
<path d="M88 164c0-6 4.5-11 4.5-11s4.5 5 4.5 11a4.5 4.5 0 0 1-9 0z"/>
<path d="M150 152c0-8 6-15 6-15s6 7 6 15a6 6 0 0 1-12 0z"/>
<path d="M172 74c0-6 4.5-11 4.5-11s4.5 5 4.5 11a4.5 4.5 0 0 1-9 0z"/>
<path d="M50 74c0-6 4.5-11 4.5-11s4.5 5 4.5 11a4.5 4.5 0 0 1-9 0z"/>
</g>
<rect x="232" y="30" width="102" height="160" rx="18" fill="var(--surface-2)" stroke="var(--line-strong)" stroke-width="2"/>
<text x="283" y="56" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ink-3)">목표 습도</text>
<text x="283" y="92" text-anchor="middle" font-family="Georgia, serif" font-size="25" font-weight="900" fill="var(--accent)">45~55%</text>
<rect x="246" y="108" width="74" height="12" rx="6" fill="var(--bg-2)"/>
<rect x="246" y="108" width="41" height="12" rx="6" fill="var(--accent)"/>
<rect x="284" y="104" width="3" height="20" rx="1.5" fill="var(--ink)"/>
<text x="283" y="140" text-anchor="middle" font-size="10.5" fill="var(--ink-3)">이슬점 9.3℃</text>
<text x="283" y="156" text-anchor="middle" font-size="10.5" fill="var(--ink-3)">창 표면 10.2℃</text>
<rect x="246" y="166" width="74" height="16" rx="7" fill="var(--gold-soft)"/>
<text x="283" y="178" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--ink-2)">환기 하루 3회</text>
<rect x="26" y="220" width="308" height="36" rx="12" fill="var(--ig-accent-soft)"/>
<text x="180" y="243" text-anchor="middle" font-size="12" font-weight="700" fill="var(--ig-accent)">온도 · 습도 · 바깥 기온 → 목표 습도와 환기 횟수</text>
</svg>
</div>
</div>
</section>

<section class="tool-section" id="calc">
<div class="container container--narrow">

<div class="tool-card" id="calcCard">
<div class="tool-card-top"><h2>우리 집 침실 조건 입력</h2><span>HYGROMETER · 20초</span></div>
<form id="hcForm" class="hc-form" novalidate>
<div class="hc-field">
<label for="hcTemp">실내 온도</label>
<div class="hc-input-wrap"><input id="hcTemp" name="hcTemp" type="number" inputmode="decimal" min="5" max="35" step="0.5" value="21"><span>℃</span></div>
</div>
<div class="hc-field">
<label for="hcHum">현재 상대습도</label>
<div class="hc-input-wrap"><input id="hcHum" name="hcHum" type="number" inputmode="numeric" min="10" max="100" step="1" value="45"><span>%</span></div>
</div>
<div class="hc-field">
<label for="hcOut">바깥 기온 대략</label>
<select id="hcOut" name="hcOut"><option value="-10">영하 10℃ 안팎 (한파)</option><option value="-3" selected>영하 3℃ 안팎 (겨울 아침)</option><option value="3">영상 3℃ 안팎 (낮)</option><option value="8">영상 8℃ 안팎 (포근한 날)</option></select>
</div>
<div class="hc-field">
<label for="hcCond">침실 창 결로 여부</label>
<select id="hcCond" name="hcCond"><option value="none" selected>없음 — 창문이 맑다</option><option value="sometimes">가끔 — 추운 날 아침에만</option><option value="daily">거의 매일 — 물방울·성에</option></select>
</div>
<div class="hc-actions"><button type="submit" class="btn btn-primary" id="hcCalcBtn">목표 습도 계산하기</button><button type="button" class="btn btn-ghost btn-sm" id="hcReset">초기화</button></div>
</form>
<p class="tool-note">※ 입력값은 서버로 전송·저장되지 않고 지금 보는 브라우저에서만 계산됩니다. 결과는 일반적인 환경 관리 참고 자료입니다.</p>
</div>

<div class="tool-result" id="hcResult" hidden aria-live="polite" data-level="good">
<span class="eyebrow">계산 결과</span>
<div class="tool-result-badge-row"><span class="tool-badge" id="hcBadge">적정</span><span class="tool-score">목표 <strong id="hcTarget">40~55%</strong></span></div>
<h2 id="hcTitle" tabindex="-1">결과</h2>
<p id="hcDesc"></p>
<div class="hc-metrics">
<div class="hc-metric"><span>적정 목표 습도</span><strong id="hcM1">40~55%</strong><small>결로 방지 상한 기준</small></div>
<div class="hc-metric"><span>지금 이슬점</span><strong id="hcM2">9.3℃</strong><small id="hcM2Sub">단순 근사식 10.0℃</small></div>
<div class="hc-metric"><span>추정 창 표면</span><strong id="hcM3">11.6℃</strong><small id="hcM3Sub">실외 영하 3℃ 기준</small></div>
<div class="hc-metric"><span>하루 권장 환기</span><strong id="hcM4">하루 2~3회</strong><small id="hcM4Sub">1회 5~10분 맞통풍</small></div>
</div>
<div class="hc-scale" aria-hidden="true"><span class="hc-scale-target" id="hcTargetBar"></span><span class="hc-scale-marker" id="hcMarker"></span></div>
<div class="hc-scale-labels"><span>0%</span><span>40%</span><span>55%</span><span>60%</span><span>100%</span></div>
<p class="hc-detail" id="hcDetail"></p>
<h3 class="tool-sub">지금 바로 실천할 팁</h3>
<ol class="tool-tips" id="hcTips"></ol>
<div class="tool-result-actions">
<button type="button" class="btn btn-ghost btn-sm" id="hcCopy">결과 복사하기</button>
<button type="button" class="btn btn-ghost btn-sm" id="hcAgain">조건 바꿔 다시 계산</button>
<a class="btn btn-ghost btn-sm" href="../diagnosis/index.html">30초 결로·곰팡이 자가진단 →</a>
</div>
</div>

<div class="tool-result tool-result--cta" aria-label="무료 수면·공간 정밀진단 안내">
<div>
<span class="cta-eyebrow">무료 수면·공간 정밀진단</span>
<h3>계산 결과가 위험 쪽이라면, 현장에서 확인해 보세요</h3>
<p>무료 방문 점검을 신청하기 전에 가장 많이 궁금해하시는 두 가지를 먼저 안내해 드립니다.</p>
{{CTA_ASSURE}}
</div>
{{CTA_ACTIONS}}
</div>

<div class="tool-guide">
<h2>이렇게 계산합니다 — 단순 이슬점 근사 공식</h2>
<div class="tool-formula">
<p><strong>1) 창 표면 온도 어림:</strong> <code>T표면 = T실내 − TDR × (T실내 − T바깥)</code> — 국토교통부 「공동주택 결로 방지를 위한 설계기준」의 창틀·창짝 온도차이비율(TDR) 상한 0.28을 보수적으로 가정했습니다.</p>
<p><strong>2) 결로 방지 이슬점 상한:</strong> <code>Td,최대 = T표면 − 1℃</code> (안전 여유)</p>
<p><strong>3) 그 이슬점이 되는 습도:</strong> 마그누스 근사식으로 역산합니다. 손으로 어림할 때는 <code>Td ≈ T − (100 − RH) ÷ 5</code> — 실내 20℃·습도 50%면 이슬점 약 9.3℃, 60%면 약 12.0℃입니다.</p>
<p><strong>4) 목표 범위:</strong> 일반 쾌적 하한 40%와 집먼지진드기 억제 상한 55% 중 낮은 값을 쓰고, 창에 결로가 가끔 보이면 3%p, 매일 보이면 5%p 상한을 더 낮춥니다.</p>
</div>
<div class="tool-guide-grid" style="margin-top:14px">
<a class="tool-guide-card" href="../posts/uijeongbu-apartment-winter-condensation.html"><strong>의정부 아파트 결로 대책</strong><span>1월 평균 -3.5℃ 의정부에서 침실 습도 45~55%를 맞추는 환기·제습·가습 루틴.</span></a>
<a class="tool-guide-card" href="../posts/bedroom-humidity-air-quality.html"><strong>아이 방 공기 5가지 숫자</strong><span>온도 20~22℃, 습도 45~55%, CO₂·미세먼지·TVOC 기준과 하루 5분 루틴.</span></a>
<a class="tool-guide-card" href="../diagnosis/index.html"><strong>30초 결로·곰팡이 자가진단</strong><span>6문항으로 안심·주의·위험 등급과 맞춤 실천 팁 3가지를 바로 확인하세요.</span></a>
</div>
</div>

<div class="tool-faq">
<h2>자주 묻는 질문</h2>
{{FAQ_HTML}}
</div>

<div class="tool-cta-wrap">{{CTA_BANNER}}</div>

<div class="tool-related">
<h2>함께 읽으면 좋은 인사이트</h2>
<div class="card-grid">{{RELATED_POSTS}}</div>
</div>

</div>
</section>
</div>

<script>
(function () {
  "use strict";
  var form = document.getElementById("hcForm");
  var result = document.getElementById("hcResult");
  if (!form || !result) return;
  var temp = document.getElementById("hcTemp");
  var hum = document.getElementById("hcHum");
  var outSel = document.getElementById("hcOut");
  var condSel = document.getElementById("hcCond");
  var last = null;

  function num(v, d) { var n = parseFloat(v); return isFinite(n) ? n : d; }
  function clamp(n, a, b) { return Math.min(b, Math.max(a, n)); }
  function es(t) { return 6.112 * Math.exp(17.62 * t / (243.12 + t)); }
  function dewPoint(t, rh) {
    var e = Math.max(0.01, (rh / 100) * es(t));
    var l = Math.log(e / 6.112);
    return 243.12 * l / (17.62 - l);
  }
  function rhForDewPoint(t, td) { return clamp(100 * es(td) / es(t), 0, 100); }
  function fmt(n, d) { return (Math.round(n * Math.pow(10, d)) / Math.pow(10, d)).toFixed(d); }
  function tname(t) { return t < 0 ? "영하 " + Math.abs(t) + "℃" : "영상 " + t + "℃"; }
  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
  function showToast(msg) {
    var t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg; t.classList.add("is-visible");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(function () { t.classList.remove("is-visible"); }, 2200);
  }

  function buildTips(cause) {
    var sets = {
      good: [
        { t: "온습도계는 머리맡 1m 높이에", b: "창가나 난방기 앞이 아닌 침대 머리맡에 두고 매일 같은 시간에 읽으면 우리 집 패턴이 보입니다." },
        { t: "하루 2~3회, 5~10분 맞통풍", b: "오전 10시에서 오후 7시 사이에 맞바람이 통하는 두 창문을 함께 열어 주세요. 한파 날에는 5분으로 줄여 자주 엽니다." },
        { t: "아침 이불 걷고 창문 5분", b: "기상 직후 이불을 걷어 공기를 쐬고 창문을 5분 열면 밤새 갇힌 수분과 이산화탄소가 빠집니다. 침구는 55℃ 이상으로 세탁하세요." }
      ],
      dry: [
        { t: "가습기는 벽·가전에서 30cm, 코에서 2m", b: "평평한 곳에 두고 미스트를 아이 얼굴에 직접 쐬지 마세요. 바닥에서 1m 안팎 높이가 방 전체 습도를 고르게 합니다." },
        { t: "물은 매일 갈고 물통은 자주 세척", b: "물통과 진동자는 2일에 한 번 닦고 주 1회 중성세제로 세척한 뒤 3회 이상 헹구세요. 살균제·방향제는 넣지 않습니다." },
        { t: "환기는 하루 2회 5분, 환기 후 가습", b: "환기로 빠진 수분을 보충하되 목표 상한을 넘기지 않게 하세요. 실내 빨래·젖은 타월은 습도가 높을 때만 활용합니다." }
      ],
      caution: [
        { t: "창틀 물기는 아침에 바로 닦기", b: "물방울이 고인 채 두면 창틀 실리콘과 벽지 가장자리부터 곰팡이가 시작됩니다. 마른 행주로 즉시 닦고 배수구를 확인하세요." },
        { t: "제습기·에어컨은 50~55% 설정", b: "문을 닫은 방에서 돌리고, 물통은 매일 비우세요. 실내 빨래와 젖은 타월은 습도가 내려갈 때까지 치워 둡니다." },
        { t: "커튼·가구를 벽에서 10cm 띄우기", b: "공기가 돌 자리를 만들고 난방은 20~22℃로 유지하세요. 온도가 너무 높으면 실내외 온도 차가 커져 결로가 늘어납니다." }
      ],
      danger: [
        { t: "습도를 먼저 낮추고 창틀 물기 닦기", b: "제습기·에어컨을 50% 내외로 맞추고 아침마다 창틀 물기를 즉시 닦으세요. 물이 고인 자리는 선풍기로 말립니다." },
        { t: "하루 3회 짧게 맞통풍", b: "두 창문을 함께 열고 5~10분 환기하세요. 환기 직후에는 제습기·난방으로 습도와 온도를 다시 안정시킵니다." },
        { t: "커튼·가구 10cm, 온도 20~22℃", b: "창을 덮는 커튼은 창에서 10cm 이상 띄우고, 침대·옷장을 벽에서 떨어뜨려 곰팡이 시작 자리를 줄이세요." }
      ],
      "danger-cond": [
        { t: "창호 단열 상태 점검", b: "매일 결로가 생긴다면 계산보다 창호 표면이 차갑다는 신호입니다. 단열 필름·두꺼운 커튼을 검토하고 커튼은 창에서 10cm 띄우세요." },
        { t: "하루 3회, 5~10분 짧게 맞통풍", b: "환기로 밤새 갇힌 수분을 빼고, 환기 직후 제습기·난방으로 습도와 온도를 다시 잡아 주세요." },
        { t: "창틀 배수구 확인·물기 즉시 제거", b: "배수구가 막혔는지 확인하고 물방울은 바로 닦으세요. 곰팡이가 생긴 곳은 제거제로 닦은 뒤 완전히 말립니다." }
      ]
    };
    return sets[cause] || sets.good;
  }

  function compute(scroll) {
    var tIn = clamp(num(temp.value, 21), 5, 35);
    var rh = clamp(num(hum.value, 45), 10, 100);
    var tOut = num(outSel.value, -3);
    var cond = condSel.options[condSel.selectedIndex] ? condSel.value : "none";
    if (cond !== "none" && cond !== "sometimes" && cond !== "daily") cond = "none";
    temp.value = tIn; hum.value = rh;

    var tdr = 0.28;
    var safety = 1.0;
    var surface = tIn - tdr * (tIn - tOut);
    var tdMax = surface - safety;
    var rawMax = rhForDewPoint(tIn, tdMax);
    var adjust = cond === "daily" ? 5 : cond === "sometimes" ? 3 : 0;
    var upper = Math.round(Math.min(55, rawMax) - adjust);
    upper = clamp(upper, 20, 55);
    var lower = upper <= 40 ? Math.max(25, upper - 10) : 40;
    var tdNow = dewPoint(tIn, rh);
    var tdFast = tIn - (100 - rh) / 5;
    var margin = surface - tdNow;

    var cause;
    if (rh > upper + 5 || margin <= 0) cause = "danger";
    else if (rh > upper) cause = "caution";
    else if (cond === "daily") cause = "danger-cond";
    else if (rh < lower) cause = "dry";
    else cause = "good";

    var levelKey = cause.indexOf("danger") === 0 ? "danger" : cause;
    var badge, title, desc;
    if (cause === "good") {
      badge = "적정";
      title = "지금 습도는 적정 구간 — 이대로 유지하면 좋아요";
      desc = "현재 " + fmt(rh, 0) + "%는 목표 " + lower + "~" + upper + "% 안에 있습니다. 온습도계로 매일 같은 시간에 확인하며 유지하세요.";
    } else if (cause === "dry") {
      badge = "건조";
      title = "지금은 건조한 편 — 가습으로 " + lower + "% 이상 올려 주세요";
      desc = "현재 " + fmt(rh, 0) + "%는 목표 하한 " + lower + "%보다 " + Math.round(lower - rh) + "%p 낮습니다. 가습기나 젖은 수건으로 올리되 " + upper + "%를 넘기지 마세요.";
    } else if (cause === "caution") {
      badge = "과습 주의";
      title = "적정 상한을 넘었어요 — 결로가 생기기 전에 낮추세요";
      desc = "현재 " + fmt(rh, 0) + "%는 결로 방지 상한 " + upper + "%보다 " + Math.round(rh - upper) + "%p 높습니다. 제습기·에어컨을 50% 내외로 맞추고 실내 빨래와 젖은 타월을 치우세요.";
    } else if (cause === "danger") {
      badge = "과습·결로 위험";
      title = "과습·결로 위험 — 습도를 먼저 낮추세요";
      desc = "현재 " + fmt(rh, 0) + "%와 바깥 " + tname(tOut) + " 조건에서는 이슬점 " + fmt(tdNow, 1) + "℃가 추정 창 표면 " + fmt(surface, 1) + "℃와 같거나 높습니다. 습도를 " + upper + "% 아래로 낮추고 창틀 물기를 즉시 닦으세요.";
    } else {
      badge = "결로 위험";
      title = "창 표면이 이슬점보다 낮아요 — 결로가 이미 생기고 있어요";
      desc = "현재 습도 " + fmt(rh, 0) + "%는 목표 범위지만 매일 결로가 생긴다는 것은 창호 표면이 계산보다 차갑다는 뜻입니다. 상한을 " + adjust + "%p 낮춘 " + lower + "~" + upper + "%를 제안하며, 창호 단열·환기 점검이 필요합니다.";
    }

    var vCount, vTime;
    if (cause === "danger" || cause === "danger-cond") { vCount = "하루 3회"; vTime = tOut <= -10 ? "5분" : "10분"; }
    else if (cause === "caution") { vCount = "하루 3회"; vTime = tOut <= -10 ? "5분" : "5~10분"; }
    else if (cause === "dry") { vCount = "하루 2회"; vTime = "5분"; }
    else { vCount = "하루 2~3회"; vTime = tOut <= -10 ? "5분" : "5~10분"; }
    var vSub = "1회 " + vTime + " 맞통풍";
    var condNote = cond === "sometimes" ? "가끔 생기는 결로를 반영해 상한을 3%p 낮췄습니다. " : cond === "daily" ? "매일 생기는 결로를 반영해 상한을 5%p 낮췄습니다. " : "";
    var detail = "이슬점 " + fmt(tdNow, 1) + "℃ (단순 근사식 " + fmt(tdFast, 1) + "℃) · 추정 창 표면 " + fmt(surface, 1) + "℃ · 여유 " + (margin >= 0 ? "+" : "") + fmt(margin, 1) + "℃. " + condNote + "가정: 창틀 TDR 0.28 · 안전 여유 1℃.";

    result.setAttribute("data-level", levelKey);
    document.getElementById("hcBadge").textContent = badge;
    document.getElementById("hcTarget").textContent = lower + "~" + upper + "%";
    document.getElementById("hcTitle").textContent = title;
    document.getElementById("hcDesc").textContent = desc;
    document.getElementById("hcM1").textContent = lower + "~" + upper + "%";
    document.getElementById("hcM2").textContent = fmt(tdNow, 1) + "℃";
    document.getElementById("hcM2Sub").textContent = "단순 근사식 " + fmt(tdFast, 1) + "℃";
    document.getElementById("hcM3").textContent = fmt(surface, 1) + "℃";
    document.getElementById("hcM3Sub").textContent = "실외 " + tname(tOut) + " 기준";
    document.getElementById("hcM4").textContent = vCount;
    document.getElementById("hcM4Sub").textContent = vSub + (tOut <= -10 ? " · 한파에는 짧게" : "");
    document.getElementById("hcTargetBar").style.left = lower + "%";
    document.getElementById("hcTargetBar").style.width = Math.max(2, upper - lower) + "%";
    document.getElementById("hcMarker").style.left = rh + "%";
    document.getElementById("hcDetail").textContent = detail;

    var tips = buildTips(cause);
    document.getElementById("hcTips").innerHTML = tips.map(function (t) {
      return "<li><strong>" + esc(t.t) + "</strong><p>" + esc(t.b) + "</p></li>";
    }).join("");

    last = { tIn: tIn, rh: rh, tOut: tOut, cond: cond, lower: lower, upper: upper, badge: badge, title: title, vCount: vCount, vSub: vSub, tdNow: tdNow, surface: surface, margin: margin };
    result.hidden = false;
    if (scroll) {
      try { document.getElementById("hcTitle").focus({ preventScroll: true }); } catch (e) {}
      result.scrollIntoView({ behavior: "smooth", block: "start" });
      try { if (typeof window.gtag === "function") window.gtag("event", "tool_calculate", { tool_name: "humidity_calc", level: levelKey }); } catch (e) {}
    }
  }

  form.addEventListener("submit", function (e) { e.preventDefault(); compute(true); });
  form.addEventListener("change", function () { if (!result.hidden) compute(false); });
  document.getElementById("hcReset").addEventListener("click", function () {
    temp.value = 21; hum.value = 45; outSel.value = "-3"; condSel.value = "none";
    result.hidden = true; last = null;
    document.getElementById("calcCard").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  document.getElementById("hcAgain").addEventListener("click", function () {
    document.getElementById("calcCard").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  document.getElementById("hcCopy").addEventListener("click", function () {
    if (!last) return;
    var text = "겨울 침실 적정 습도·환기 계산기 결과\\n· 목표 습도: " + last.lower + "~" + last.upper + "%\\n· 진단: " + last.badge + " — " + last.title + "\\n· 이슬점 " + fmt(last.tdNow, 1) + "℃ / 추정 창 표면 " + fmt(last.surface, 1) + "℃ / 여유 " + (last.margin >= 0 ? "+" : "") + fmt(last.margin, 1) + "℃\\n· 환기: " + last.vCount + " · " + last.vSub + "\\n직접 계산해 보기: " + window.location.href.split("?")[0];
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { showToast("계산 결과를 복사했습니다."); }, function () { showToast("결과 복사가 막혀 있어요. 화면을 길게 눌러 복사해 주세요."); });
    } else {
      showToast("결과 복사가 막혀 있어요. 화면을 길게 눌러 복사해 주세요.");
    }
  });
})();
</script>
'''

    body = (body
            .replace("{{FAQ_HTML}}", tool_faq_html(faqs))
            .replace("{{RELATED_POSTS}}", related)
            .replace("{{CTA_BANNER}}", cta_banner_html("../"))
            .replace("{{CTA_URL}}", esc(cta_url))
            .replace("{{CTA_LABEL}}", esc(cta_label))
            .replace("{{CTA_ASSURE}}", cta_assure_html())
            .replace("{{CTA_ACTIONS}}", cta_action_html("../")))

    description = (
        "겨울 침실 적정 습도·환기 계산기. 실내 온도, 현재 상대습도, 바깥 기온(영하/영상), 창 결로 여부를 넣으면 "
        "결로 방지 기준에 맞는 목표 습도 범위와 지금 상태 진단, 하루 권장 맞통풍 횟수·시간, 맞춤 팁 3가지를 바로 알려드립니다."
    )
    jsonld = tool_page_jsonld(
        page_url=HUMIDITY_URL,
        name="겨울 침실 적정 습도·환기 계산기",
        description=description,
        faqs=faqs,
        breadcrumb_name="겨울 침실 적정 습도·환기 계산기",
    )
    html_doc = page_shell(
        title="겨울 침실 적정 습도·환기 계산기 | " + SITE_TITLE,
        description=description,
        canonical=HUMIDITY_URL,
        root="../",
        active="index.html#tools",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="겨울 침실 적정 습도·환기 계산기">\n'
            '<link rel="stylesheet" href="../assets/tools.css">\n'
            + jsonld_script(jsonld)
        ),
        body_class="page-tool page-humidity-calc",
    )
    out_dir = ROOT / "humidity-calc"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# 무료 미니 도구 3탄 — 매트리스·프레임 교체 시기 1분 체크 (/replace-check/)
# ---------------------------------------------------------------------------
REPLACE_FAQS = [
    {"q": "점수가 높다고 바로 교체해야 하나요?",
     "a": "아니요. 이 점수는 사용 기간·꺼짐·프레임 상태·위생·습도환경을 6문항으로 점검한 생활 환경 참고 지표입니다. 60점 이상이면 교체 신호가 겹쳐 있다는 뜻이므로, 먼저 프레임 보강과 습도·환기 관리로 개선되는지 확인하고 그래도 남는 불편과 상태를 보고 교체를 검토하세요."},
    {"q": "매트리스는 몇 년마다 바꾸는 게 좋나요?",
     "a": "정해진 법적 기준은 없고 제품·소재·사용 환경에 따라 다릅니다. 일반적으로 7~10년을 넘기면 지지력 저하와 꺼짐, 냄새·집먼지진드기 축적을 점검할 시기로 봅니다. 기간보다 아침 허리 불편, 가운데 꺼짐, 곰팡이·냄새 같은 신호를 함께 보세요."},
    {"q": "프레임만 바꾸면 되나요, 매트리스만 바꾸면 되나요?",
     "a": "결과 화면의 첫 줄인 먼저 바꿔야 할 쪽을 보세요. 프레임 수평·중앙 지지대·갈빗대가 문제라면 다리 높낮이 조절과 보강만으로 체감이 달라지는 경우가 많고, 사용 기간과 꺼짐이 뚜렷하면 매트리스 교체를 검토합니다. 곰팡이·냄새가 원인이면 습도·환기를 먼저 잡아야 바꿔도 재발하지 않습니다."},
    {"q": "매트리스에 곰팡이가 생겼는데 닦으면 되나요?",
     "a": "표면의 가벼운 얼룩은 제거제로 닦고 완전히 말릴 수 있지만, 속까지 배어 눅눅한 냄새가 나거나 넓게 번졌다면 닦아도 돌아오기 어렵습니다. 습도 45~55%와 하단 통풍으로 원인을 먼저 차단하고, 범위가 넓으면 매트리스 교체를 검토하세요."},
    {"q": "입력한 응답은 어디에 저장되나요?",
     "a": "아니요. 응답과 점수는 어느 서버로도 전송·저장되지 않고 지금 보고 있는 브라우저 안에서만 계산됩니다. 브라우저를 닫으면 사라집니다."},
]


def build_replace_check(posts):
    """매트리스·프레임 교체 시기 1분 체크 페이지 (/replace-check/index.html)."""
    cta_url = CTA.get("url", "") or "#"
    cta_label = CTA.get("button_label", "무료 방문 점검 신청하기 (30초)")
    faqs = REPLACE_FAQS
    by_slug = {p["slug"]: p for p in posts}
    picks = [by_slug[s] for s in ("bed-frame-level-breathability", "yangju-house-first-floor-bed-moisture", "bedroom-humidity-air-quality") if s in by_slug][:3]
    related = "".join(post_card_html(p, "../") for p in picks)

    questions = [
        ("침대를 쓰신 지 얼마나 되었나요?", [
            ("1년 미만", 0), ("1~3년", 1), ("3~5년", 3), ("5~7년", 5), ("7~10년", 8), ("10년 이상", 12),
        ]),
        ("매트리스가 꺼졌거나 자고 나면 허리·어깨가 불편한가요?", [
            ("아니다", 0), ("가끔 아침에 뻐근하다", 4), ("자주 허리·어깨가 불편하다", 8), ("가운데가 꺼진 느낌·보임이 있다", 10),
        ]),
        ("프레임이 삐걱거리거나 수평이 기울어 있나요?", [
            ("아니다, 수평 양호", 0), ("가끔 삐걱거린다", 3), ("1° 이상 기울거나 한쪽이 내려앉았다", 7), ("중앙 지지대가 없거나 가운데가 처진다", 9),
        ]),
        ("매트리스에 곰팡이·얼룩·눅눅한 냄새가 있나요?", [
            ("없다", 0), ("약간의 얼룩이나 냄새가 있다", 4), ("곰팡이 얼룩·눅눅한 냄새가 뚜렷하다", 9),
        ]),
        ("침구 세탁과 매트리스 관리는 얼마나 자주 하나요?", [
            ("주 1회 세탁 + 매트리스 관리", 0), ("한 달에 한두 번 한다", 2), ("거의 안 한다 / 커버 없음", 5), ("커버 없이 1년 이상 그대로 썼다", 7),
        ]),
        ("침실 습도와 환기 상태는 어떤가요?", [
            ("온습도계로 45~55% 유지, 하루 2~3회 환기", 0), ("환기는 가끔, 습도는 잘 모른다", 3), ("결로·곰팡이·눅눅함이 있다", 7),
        ]),
    ]
    qparts = []
    for qi, (legend, opts) in enumerate(questions):
        ohtml = []
        for oi, (text, score) in enumerate(opts):
            oid = "rc-%d-%d" % (qi, oi)
            ohtml.append(
                '<label class="rc-option" for="%s"><input type="radio" id="%s" name="rc%d" value="%d" data-q="%d">'
                '<span class="rc-mark" aria-hidden="true"></span><span>%s</span></label>'
                % (oid, oid, qi, score, qi, esc(text))
            )
        qparts.append(
            '<fieldset class="rc-q" data-q="%d"><legend><span class="rc-no">Q%d</span>%s</legend>'
            '<div class="rc-options">%s</div></fieldset>'
            % (qi, qi + 1, esc(legend), "".join(ohtml))
        )
    quiz_html = "\n".join(qparts)

    body = '''<div class="tool-page">
<nav class="container tool-breadcrumb" aria-label="breadcrumb">
<ol class="breadcrumb"><li><a href="../index.html">홈</a></li><li><a href="../index.html#tools">도구</a></li><li aria-current="page">매트리스·프레임 교체 시기 1분 체크</li></ol>
</nav>

<section class="page-hero tool-hero">
<div class="container tool-hero-grid">
<div class="tool-hero-copy">
<span class="eyebrow">FREE TOOL · 계산기 3탄</span>
<h1>매트리스·프레임<br>교체 시기 1분 체크</h1>
<p class="lead">사용 기간, 꺼짐·허리 불편, 프레임 삐걱·수평, 곰팡이·냄새, 세탁 주기 등 6문항에 답하면 <strong>0~100점 교체 신호 점수</strong>와 <strong>먼저 바꿔야 할 쪽</strong>을 알려드려요.</p>
<ul class="tool-facts"><li>6문항 · 약 1분</li><li>회원가입·설치 없음</li><li>응답은 브라우저 밖으로 나가지 않아요</li></ul>
<a class="btn btn-gold" href="#rcCard">바로 체크하기 ↓</a>
</div>
<div class="tool-hero-art">
<svg viewBox="0 0 360 280" role="img" aria-label="침대 옆 수평계와 0~100점 교체 신호 게이지를 표현한 일러스트">
<title>침대 프레임 수평계와 교체 신호 게이지 일러스트</title>
<rect x="0" y="0" width="360" height="280" rx="24" fill="var(--surface)" stroke="var(--line)"/>
<rect x="24" y="118" width="246" height="26" rx="9" fill="var(--ig-accent-soft)" stroke="var(--ig-accent)" stroke-width="2"/>
<text x="147" y="135" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ig-accent)">매트리스</text>
<rect x="24" y="146" width="246" height="9" rx="4" fill="var(--ig-accent)"/>
<g fill="var(--ig-accent)">
<rect x="40" y="146" width="16" height="6" rx="2"/><rect x="78" y="146" width="16" height="6" rx="2"/>
<rect x="116" y="146" width="16" height="6" rx="2"/><rect x="154" y="146" width="16" height="6" rx="2"/>
<rect x="192" y="146" width="16" height="6" rx="2"/><rect x="230" y="146" width="16" height="6" rx="2"/>
</g>
<rect x="34" y="155" width="8" height="34" rx="2" fill="var(--ig-accent)"/>
<rect x="252" y="155" width="8" height="34" rx="2" fill="var(--ig-accent)"/>
<rect x="143" y="155" width="8" height="34" rx="2" fill="var(--ig-gold)"/>
<line x1="24" y1="192" x2="270" y2="192" stroke="var(--ig-soft)" stroke-width="2" stroke-dasharray="5 5"/>
<rect x="66" y="80" width="162" height="32" rx="12" fill="var(--surface-2)" stroke="var(--line-strong)" stroke-width="2"/>
<circle cx="86" cy="96" r="7" fill="var(--ig-gold)"/>
<text x="104" y="101" font-size="11" font-weight="700" fill="var(--ink-2)">수평 ±0.5° 이내</text>
<rect x="232" y="34" width="102" height="206" rx="18" fill="var(--surface-2)" stroke="var(--line-strong)" stroke-width="2"/>
<text x="283" y="58" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ink-3)">교체 신호 점수</text>
<text x="283" y="92" text-anchor="middle" font-family="Georgia, serif" font-size="26" font-weight="900" fill="var(--accent)">0~100</text>
<rect x="248" y="110" width="70" height="10" rx="5" fill="var(--accent-soft)"/>
<rect x="271" y="110" width="24" height="10" fill="var(--gold-soft)"/>
<rect x="295" y="110" width="23" height="10" rx="5" fill="var(--warm-soft)"/>
<text x="266" y="136" text-anchor="middle" font-size="8.5" fill="var(--ink-3)">계속 사용</text>
<text x="283" y="149" text-anchor="middle" font-size="8.5" fill="var(--ink-3)">보강·점검</text>
<text x="312" y="136" text-anchor="middle" font-size="8.5" fill="var(--ink-3)">교체 검토</text>
<rect x="246" y="168" width="74" height="24" rx="8" fill="var(--ig-gold-soft)"/>
<text x="283" y="184" text-anchor="middle" font-size="10" font-weight="700" fill="var(--ink-2)">프레임·매트리스</text>
<rect x="246" y="198" width="74" height="24" rx="8" fill="var(--ig-blue-soft)"/>
<text x="283" y="214" text-anchor="middle" font-size="10" font-weight="700" fill="var(--ink-2)">습도·환경</text>
<rect x="24" y="222" width="198" height="30" rx="10" fill="var(--ig-gold-soft)"/>
<text x="123" y="242" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ink-2)">먼저 바꿔야 할 쪽을 바로 알려드려요</text>
</svg>
</div>
</div>
</section>

<section class="tool-section" id="check">
<div class="container container--narrow">

<div class="tool-card" id="rcCard">
<div class="tool-card-top"><h2>6문항으로 교체 신호 확인</h2><span>1 MIN CHECK</span></div>
<form id="rcForm" class="rc-form" novalidate>
{{QUIZ_HTML}}
<div class="rc-actions"><button type="submit" class="btn btn-primary" id="rcSubmit">교체 신호 점수 확인하기</button><button type="button" class="btn btn-ghost btn-sm" id="rcReset">초기화</button></div>
<p class="rc-hint" id="rcHint" hidden></p>
</form>
<p class="tool-note">※ 모든 문항에 답하면 점수가 계산됩니다. 응답은 서버로 전송·저장되지 않고 지금 보는 브라우저에서만 사용됩니다. 결과는 참고용 점검이며 의학적 진단이 아닙니다.</p>
</div>

<div class="tool-result" id="rcResult" hidden aria-live="polite" data-level="good">
<span class="eyebrow">체크 결과</span>
<div class="tool-result-badge-row"><span class="tool-badge" id="rcGrade">보강·점검 권장</span><span class="tool-score"><strong id="rcScore">0</strong> / 100점</span></div>
<h2 id="rcTitle" tabindex="-1">결과</h2>
<p id="rcDesc"></p>
<div class="rc-gauge" aria-hidden="true"><div class="rc-gauge-track"><span class="rc-gauge-marker" id="rcMarker"></span></div><div class="rc-gauge-labels"><span>0 계속 사용</span><span>30 보강·점검</span><span>60 교체 검토</span><span>100</span></div></div>
<h3 class="tool-sub">먼저 바꿔야 할 쪽</h3>
<div class="rc-priority"><span class="rc-priority-badge" id="rcPriorityBadge">매트리스</span><div><h3 id="rcPriorityTitle">점검 순서</h3><p id="rcPriorityDesc"></p></div></div>
<div class="rc-bars" aria-label="영역별 신호 비율">
<div class="rc-bar-row" id="rcRowFrame"><span>프레임</span><span class="rc-bar-track"><span class="rc-bar-fill" id="rcFillFrame"></span></span><span class="rc-bar-val" id="rcValFrame">0%</span></div>
<div class="rc-bar-row" id="rcRowMattress"><span>매트리스</span><span class="rc-bar-track"><span class="rc-bar-fill" id="rcFillMattress"></span></span><span class="rc-bar-val" id="rcValMattress">0%</span></div>
<div class="rc-bar-row" id="rcRowEnv"><span>습도·환경</span><span class="rc-bar-track"><span class="rc-bar-fill" id="rcFillEnv"></span></span><span class="rc-bar-val" id="rcValEnv">0%</span></div>
</div>
<h3 class="tool-sub">지금 해볼 팁 3가지</h3>
<ol class="tool-tips" id="rcTips"></ol>
<div class="tool-result-actions">
<button type="button" class="btn btn-ghost btn-sm" id="rcCopy">결과 복사하기</button>
<a class="btn btn-ghost btn-sm" href="../humidity-calc/index.html">습도·환기 계산기 →</a>
<a class="btn btn-ghost btn-sm" href="../diagnosis/index.html">30초 결로·곰팡이 자가진단 →</a>
</div>
</div>

<div class="tool-result tool-result--cta" aria-label="무료 수면·공간 정밀진단 안내">
<div>
<span class="cta-eyebrow">무료 수면·공간 정밀진단</span>
<h3>매트리스·프레임, 현장에서 확인해 보세요</h3>
<p>무료 방문 점검을 신청하기 전에 가장 많이 궁금해하시는 두 가지를 먼저 안내해 드립니다.</p>
{{CTA_ASSURE}}
</div>
{{CTA_ACTIONS}}
</div>

<div class="tool-guide">
<h2>점수는 이렇게 읽습니다</h2>
<div class="tool-guide-grid">
<div class="tool-guide-card"><strong>0~29점 · 계속 사용</strong><span>뚜렷한 교체 신호가 적습니다. 6개월에 한 번 수평·꺼짐·냄새를 점검하고 현재 습관을 유지하세요.</span></div>
<div class="tool-guide-card"><strong>30~59점 · 보강·점검 권장</strong><span>작은 신호가 쌓이고 있습니다. 프레임 보강·위생 관리·습도 조절로 개선되는 경우가 많으니 2~4주 실천 후 다시 체크하세요.</span></div>
<div class="tool-guide-card"><strong>60~100점 · 교체 검토</strong><span>여러 신호가 겹쳐 있습니다. 프레임과 습도 환경을 먼저 정비해도 남는 불편과 상태를 보고 교체 시기를 잡으세요.</span></div>
</div>
<div class="tool-formula">
<p><strong>계산 방법:</strong> 6문항의 배점 합계(최대 54점)를 100점 만점으로 환산합니다. 사용 기간·꺼짐·허리 불편·위생·세탁 주기는 <strong>매트리스</strong>, 프레임 삐걱·수평·중앙 지지대는 <strong>프레임</strong>, 곰팡이·냄새와 침실 습도·환기는 <strong>습도·환경</strong> 영역으로 나눠 가장 비중이 큰 쪽을 먼저 손볼 자리로 추천합니다.</p>
<p>※ 정해진 법적 기준이 아닌 일반적인 환경 점검 참고 지표입니다. 아침 허리 통증이 계속되거나 피부·호흡기 증상이 있으면 의료진과 상담하세요.</p>
</div>
</div>

<div class="tool-faq">
<h2>자주 묻는 질문</h2>
{{FAQ_HTML}}
</div>

<div class="tool-cta-wrap">{{CTA_BANNER}}</div>

<div class="tool-related">
<h2>함께 읽으면 좋은 인사이트</h2>
<div class="card-grid">{{RELATED_POSTS}}</div>
</div>

</div>
</section>
</div>

<script>
(function () {
  "use strict";
  var form = document.getElementById("rcForm");
  var result = document.getElementById("rcResult");
  if (!form || !result) return;
  var fieldsets = Array.prototype.slice.call(form.querySelectorAll(".rc-q"));
  var hint = document.getElementById("rcHint");
  var last = null;

  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
  function showToast(msg) {
    var t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg; t.classList.add("is-visible");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(function () { t.classList.remove("is-visible"); }, 2200);
  }
  function scoreOf(name) {
    var els = form.elements[name];
    if (!els) return -1;
    if (els.length === undefined) return els.checked ? parseInt(els.value, 10) : -1;
    for (var k = 0; k < els.length; k++) { if (els[k].checked) return parseInt(els[k].value, 10); }
    return -1;
  }

  form.addEventListener("change", function (e) {
    var input = e.target;
    if (!input || !input.matches || !input.matches("input[type=radio]")) return;
    var fs = input.closest ? input.closest(".rc-q") : null;
    if (fs) {
      fs.classList.remove("is-missing");
      Array.prototype.forEach.call(fs.querySelectorAll(".rc-option"), function (label) {
        var radio = label.querySelector("input");
        label.classList.toggle("is-selected", !!(radio && radio.checked));
      });
    }
  });

  var PRIORITY = {
    frame: { badge: "프레임", title: "프레임 수평·지지대부터 점검하세요", desc: "프레임의 삐걱임·기울기·처짐 신호가 가장 큽니다. 매트리스를 내리고 수평계로 0.5° 이내인지 확인한 뒤 다리 높낮이, 중앙 지지대, 갈빗대(슬랫) 간격 5~7cm를 먼저 보강하세요. 프레임만 잡아도 체감이 달라지는 경우가 많습니다." },
    mattress: { badge: "매트리스", title: "매트리스 상태와 위생을 먼저 점검하세요", desc: "사용 기간·꺼짐·허리 불편·세탁 주기가 가장 큰 비중입니다. 가능하면 상하·앞뒤 방향을 바꿔 꺼짐을 분산하고 진드기 차단 커버를 씌우세요. 꺼짐과 냄새가 넓다면 7~10년 사용 여부와 함께 교체를 검토합니다." },
    env: { badge: "습도·환경", title: "습도와 환기 환경부터 잡으세요", desc: "곰팡이·눅눅한 냄새 신호가 가장 큽니다. 매트리스를 바꿔도 원인이 남으면 재발하므로, 온습도계로 45~55%를 맞추고 하루 2~3회 환기와 매트리스 세워 통풍을 먼저 하세요." },
    none: { badge: "양호", title: "세 영역 모두 양호 — 지금 관리를 유지하세요", desc: "뚜렷한 신호가 없습니다. 6개월에 한 번 매트리스 수평·꺼짐·냄새를 점검하고, 침구 55℃ 이상 세탁과 환기 습관을 이어가세요." }
  };
  var TIPS = {
    frame: [
      { t: "수평계로 네 모서리·중앙 재기", b: "매트리스를 내린 단단한 프레임 위에서 머리 좌우·발치 좌우·중앙을 재어 0.5° 이내인지 확인하세요. 1°를 넘으면 다리 높낮이 조절 나사나 단단한 받침으로 먼저 맞춥니다." },
      { t: "중앙 지지대·갈빗대 점검", b: "1.8m 이상 침대는 가운데 다리·빔을 확인하고, 폼·라텍스 매트리스는 갈빗대 간격을 5~7cm 이하로 유지하세요. 갈라지거나 쏠린 슬랫은 교체합니다." },
      { t: "삐걱임 원인 찾기", b: "나사 조임·슬랫 마찰·헤드보드 고정 중 어디서 나는 소리인지 하나씩 확인해 고치면 대부분 줄어듭니다. 침대를 벽에서 5~10cm 띄우면 통풍도 좋아집니다." }
    ],
    mattress: [
      { t: "사용 기간과 꺼짐 확인", b: "일반적으로 7~10년을 넘기면 지지력 저하를 점검할 시기입니다. 가운데가 꺼졌다면 임시 토퍼로 버티기보다 교체 시기를 잡고, 지금은 방향을 돌려 꺼짐을 분산하세요." },
      { t: "진드기 커버·55℃ 이상 세탁", b: "진드기 차단 커버를 씌우고 침구는 주 1회 55℃ 이상으로 세탁·건조하세요. 매트리스는 1~2주에 한 번 세워 밑면을 말립니다." },
      { t: "새 매트리스를 고를 때", b: "같은 자세로 15분 이상 누워 보고, 뒤집기·회전이 가능한지와 통기성을 확인하세요. 폼·라텍스라면 갈빗대 간격이 좁은 프레임과 함께 쓰는 것이 좋습니다." }
    ],
    env: [
      { t: "온습도계로 45~55% 유지", b: "머리맡 1m 높이에 온습도계를 두고 60% 이상이면 제습기·에어컨을 50% 내외로 맞추세요. 겨울에는 40% 아래로 내려가지 않게 가습합니다." },
      { t: "하루 2~3회 5~10분 맞통풍", b: "오전 10시~오후 7시에 두 창문을 함께 열고, 아침에는 이불을 걷고 창문을 5분 엽니다. 창틀 물기는 바로 닦으세요." },
      { t: "매트리스 세워 통풍", b: "1~2주에 한 번 매트리스를 세워 하루 정도 밑면에 공기를 쐬고, 프레임 통기구·서랍형은 서랍을 열어 두세요." }
    ],
    none: [
      { t: "6개월마다 한 번 점검", b: "매트리스 밑면·프레임 수평·냄새를 간단히 확인해 기록해 두세요. 이사 후나 매트리스를 바꿀 때는 특히 꼼꼼히 봅니다." },
      { t: "침구 55℃ 이상 세탁", b: "주 1회 뜨거운 물로 세탁·건조하고 진드기 차단 커버를 함께 쓰세요." },
      { t: "환기·습도 루틴 유지", b: "하루 2~3회 5~10분 맞통풍과 침실 습도 45~55%를 계속 유지하세요." }
    ]
  };

  function setBar(pct, key) {
    document.getElementById("rcFill" + key).style.width = Math.max(0, Math.min(100, pct)) + "%";
    document.getElementById("rcVal" + key).textContent = pct + "%";
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var q = [];
    var missing = -1;
    for (var i = 0; i < 6; i++) {
      var s = scoreOf("rc" + i);
      if (s < 0 && missing === -1) missing = i;
      q.push(s < 0 ? 0 : s);
    }
    fieldsets.forEach(function (fs, idx) { fs.classList.toggle("is-missing", scoreOf("rc" + idx) < 0); });
    if (missing !== -1) {
      hint.hidden = false;
      hint.textContent = "아직 답하지 않은 질문이 있습니다. 빨간 점선으로 표시된 문항부터 골라 주세요.";
      fieldsets[missing].scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    hint.hidden = true;

    var raw = q[0] + q[1] + q[2] + q[3] + q[4] + q[5];
    var MAX = 54;
    var pct = Math.round(raw / MAX * 100);
    var levelKey, grade, title, desc;
    if (pct < 30) {
      levelKey = "good"; grade = "계속 사용";
      title = "지금은 계속 사용해도 괜찮아요";
      desc = "뚜렷한 교체 신호가 적습니다. 6개월에 한 번 수평·꺼짐·냄새만 점검하고, 침구 세탁과 환기 습관을 유지하세요.";
    } else if (pct < 60) {
      levelKey = "caution"; grade = "보강·점검 권장";
      title = "교체보다 보강·점검을 먼저 해 보세요";
      desc = "작은 신호가 쌓이고 있습니다. 프레임 보강·위생 관리·습도 조절로 상당 부분 개선될 수 있으니 2~4주 실천 후 다시 체크해 보세요.";
    } else {
      levelKey = "danger"; grade = "교체 검토";
      title = "교체 시기를 검토할 신호가 뚜렷합니다";
      desc = "여러 신호가 겹쳐 있습니다. 먼저 프레임과 습도 환경을 정비해도 개선이 없다면 매트리스·프레임 교체를 검토하세요.";
    }

    var framePct = Math.round(q[2] / 9 * 100);
    var mattressPct = Math.round((q[0] + q[1] + q[3] * 0.5 + q[4]) / 33.5 * 100);
    var envPct = Math.round((q[3] * 0.5 + q[5] * 1.5) / 15 * 100);
    var priority = "none";
    if (raw > 0) {
      if (envPct >= framePct && envPct >= mattressPct) priority = "env";
      else if (framePct >= mattressPct) priority = "frame";
      else priority = "mattress";
    }
    var pinfo = PRIORITY[priority];

    result.setAttribute("data-level", levelKey);
    document.getElementById("rcGrade").textContent = grade;
    document.getElementById("rcScore").textContent = String(pct);
    document.getElementById("rcTitle").textContent = title;
    document.getElementById("rcDesc").textContent = desc;
    document.getElementById("rcMarker").style.left = Math.max(2, Math.min(98, pct)) + "%";
    document.getElementById("rcPriorityBadge").textContent = pinfo.badge;
    document.getElementById("rcPriorityTitle").textContent = pinfo.title;
    document.getElementById("rcPriorityDesc").textContent = pinfo.desc;
    setBar(framePct, "Frame"); setBar(mattressPct, "Mattress"); setBar(envPct, "Env");
    document.getElementById("rcRowFrame").classList.toggle("is-top", priority === "frame");
    document.getElementById("rcRowMattress").classList.toggle("is-top", priority === "mattress");
    document.getElementById("rcRowEnv").classList.toggle("is-top", priority === "env");
    document.getElementById("rcTips").innerHTML = (TIPS[priority] || TIPS.none).map(function (t) {
      return "<li><strong>" + esc(t.t) + "</strong><p>" + esc(t.b) + "</p></li>";
    }).join("");

    last = { pct: pct, grade: grade, title: title, priority: pinfo.badge, framePct: framePct, mattressPct: mattressPct, envPct: envPct };
    result.hidden = false;
    try { document.getElementById("rcTitle").focus({ preventScroll: true }); } catch (e2) {}
    result.scrollIntoView({ behavior: "smooth", block: "start" });
    try { if (typeof window.gtag === "function") window.gtag("event", "tool_calculate", { tool_name: "replace_check", level: levelKey }); } catch (e3) {}
  });

  document.getElementById("rcReset").addEventListener("click", function () {
    form.reset();
    fieldsets.forEach(function (fs) {
      fs.classList.remove("is-missing");
      Array.prototype.forEach.call(fs.querySelectorAll(".rc-option"), function (l) { l.classList.remove("is-selected"); });
    });
    hint.hidden = true; result.hidden = true; last = null;
    document.getElementById("rcCard").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  document.getElementById("rcCopy").addEventListener("click", function () {
    if (!last) return;
    var text = "매트리스·프레임 교체 시기 1분 체크 결과\\n· 점수: " + last.pct + "점 / 100 — " + last.grade + "\\n· " + last.title + "\\n· 먼저 손볼 곳: " + last.priority + " (프레임 " + last.framePct + "% · 매트리스 " + last.mattressPct + "% · 습도·환경 " + last.envPct + "%)\\n직접 체크해 보기: " + window.location.href.split("?")[0];
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { showToast("체크 결과를 복사했습니다."); }, function () { showToast("결과 복사가 막혀 있어요. 화면을 길게 눌러 복사해 주세요."); });
    } else {
      showToast("결과 복사가 막혀 있어요. 화면을 길게 눌러 복사해 주세요.");
    }
  });
})();
</script>
'''

    body = (body
            .replace("{{QUIZ_HTML}}", quiz_html)
            .replace("{{FAQ_HTML}}", tool_faq_html(faqs))
            .replace("{{RELATED_POSTS}}", related)
            .replace("{{CTA_BANNER}}", cta_banner_html("../", show_precheck=False))
            .replace("{{CTA_URL}}", esc(cta_url))
            .replace("{{CTA_LABEL}}", esc(cta_label))
            .replace("{{CTA_ASSURE}}", cta_assure_html())
            .replace("{{CTA_ACTIONS}}", cta_action_html("../")))

    description = (
        "매트리스·프레임 교체 시기 1분 체크. 사용 기간, 꺼짐·허리 불편, 프레임 삐걱·수평, 곰팡이·냄새, "
        "세탁·케어 주기, 침실 습도·환기 6문항으로 0~100점 교체 신호 점수와 등급(계속 사용·보강·점검 권장·교체 검토), "
        "먼저 바꿔야 할 쪽과 팁 3가지를 알려드립니다."
    )
    jsonld = tool_page_jsonld(
        page_url=REPLACE_URL,
        name="매트리스·프레임 교체 시기 1분 체크",
        description=description,
        faqs=faqs,
        breadcrumb_name="매트리스·프레임 교체 시기 1분 체크",
    )
    html_doc = page_shell(
        title="매트리스·프레임 교체 시기 1분 체크 | " + SITE_TITLE,
        description=description,
        canonical=REPLACE_URL,
        root="../",
        active="index.html#tools",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="매트리스·프레임 교체 시기 1분 체크">\n'
            '<link rel="stylesheet" href="../assets/tools.css">\n'
            + jsonld_script(jsonld)
        ),
        body_class="page-tool page-replace-check",
    )
    out_dir = ROOT / "replace-check"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# 무료 미니 도구 4탄 — 이사·입주 D-day 침대 체크리스트 (/movein-bed-checklist/)
# ---------------------------------------------------------------------------
MOVEIN_FAQS = [
    {"q": "이사 날짜를 바꾸면 체크한 내용은 어떻게 되나요?",
     "a": "날짜와 체크 상태는 지금 보는 브라우저의 저장 공간(localStorage)에만 저장됩니다. 날짜를 바꾸면 D-day 표시와 지금 확인하면 좋은 단계만 새 날짜에 맞춰 바뀌고, 이미 체크한 항목은 그대로 남습니다."},
    {"q": "체크한 내용이 서버로 전송되거나 다른 기기와 공유되나요?",
     "a": "아니요. 입력한 이사 날짜와 체크 상태는 어느 서버로도 전송되지 않고 지금 보는 브라우저에만 저장됩니다. 다른 기기·브라우저와는 공유되지 않으며, 브라우저 저장 공간을 비우거나 비공개 모드에서 창을 닫으면 사라집니다."},
    {"q": "D-7, D-1, 입주 후 2주 단계는 어떤 기준인가요?",
     "a": "D-7은 이사 일주일 전 새 침실 실측과 프레임·매트리스 상태 점검, D-1은 하루 전 부품 정리와 새 집 환경 준비, 입주 후 2주는 프레임 조립 수평과 침실 환기·습도 루틴을 확인하는 단계입니다."},
    {"q": "프레임과 벽 사이 간격은 왜 5cm 이상 두는 게 좋나요?",
     "a": "벽과 침대 사이에 공기가 지나갈 틈을 두면 침대 하부 통풍이 좋아지고, 벽지와 매트리스가 맞닿아 생길 수 있는 습기·결로·곰팡이를 줄이는 데 도움이 됩니다."},
    {"q": "인쇄하거나 PDF로 저장할 수 있나요?",
     "a": "네. '인쇄·PDF 저장' 버튼을 누르면 메뉴와 안내 문구를 빼고 체크리스트만 깔끔하게 인쇄할 수 있습니다. 체크한 항목의 표시와 이사 날짜, 진행률이 함께 인쇄됩니다."},
    {"q": "입주 후 2주가 지나도 계속 쓸 수 있나요?",
     "a": "네. 날짜와 관계없이 15개 항목은 항상 화면에 표시됩니다. D-day 표시만 입주 후 경과일로 바뀌므로, 마지막 단계 항목을 천천히 확인해 보세요."},
]

MOVEIN_PHASES = [
    {
        "id": "d7",
        "badge": "D-7",
        "title": "이사 1주 전 · 새 집 실측과 침대 준비",
        "sub": "새 침실에 침대가 들어갈 자리를 먼저 재고, 옮길 침대의 상태를 점검해요.",
        "items": [
            ("d7-1", "안방·침실 실측 — 침대 폭 + 양옆 통로 50cm, 벽과 5cm 이상 여유", "프레임 외곽 크기에 양옆 최소 50cm, 벽과 5cm 이상 간격을 더해 도면이나 줄자로 확인해 두면 배치가 흔들리지 않아요."),
            ("d7-2", "프레임 볼트·나사 조임 상태 확인, 이사 날 풀 나사 목록 적어 두기", "흔들리거나 삐걱거리는 프레임은 이사 전에 조여 두고, 분해할 볼트와 필요한 공구(육각·십자)를 미리 적어 둡니다."),
            ("d7-3", "갈빗대(슬랫) 갈라짐·처짐 확인, 1.8m 이상은 중앙 지지대·다리 확인", "갈빗대 간격 5~7cm, 가운데 지지대가 없거나 처졌다면 이사 후 조립 전에 보강 부품을 준비해 두세요."),
            ("d7-4", "매트리스 밑면·옆면 습기·곰팡이·냄새 점검 후 세워서 통풍", "이사 며칠 전부터 매트리스를 세워 두면 밑면의 습기와 냄새를 미리 날릴 수 있어요. 얼룩이 넓거나 냄새가 남으면 교체 신호를 함께 확인해 보세요."),
            ("d7-5", "이사 당일 운반 동선·엘리베이터 폭 확인, 매트리스 커버 씌우기", "엘리베이터 문 폭과 계단 회전 폭을 미리 확인하고, 매트리스에는 먼지·긁힘 방지 커버를 씌워 두면 이동 중 오염을 줄일 수 있습니다."),
        ],
    },
    {
        "id": "d1",
        "badge": "D-1",
        "title": "이사 하루 전 · 부품 정리와 새 집 환경 준비",
        "sub": "조립에 필요한 부품을 한곳에 모으고, 새 침실의 환기·습도 측정 자리를 정해요.",
        "items": [
            ("d1-1", "프레임 볼트·부품·공구를 한 봉투에 모아 라벨링(여분 나사 포함)", "분해한 나사는 길이별로 나눠 봉투에 넣고 '침대 프레임'이라고 적어 두면 조립할 때 헤매지 않습니다."),
            ("d1-2", "진드기 차단 방수 커버 씌우고 테이프로 먼지 막기", "매트리스 전체를 덮는 방수 커버를 씌우면 운반 중 먼지·습기 유입을 줄일 수 있어요. 커버가 없다면 마른 천으로 덮어 둡니다."),
            ("d1-3", "새 침실 온습도계·수평계, 가습기·제습기 둘 자리 정하기", "온습도계는 침대 머리맡 1m 안팎, 가습기·제습기는 벽과 가전에서 30cm 이상 띄운 평평한 곳이 좋습니다."),
            ("d1-4", "창문 2개 맞통풍 가능 여부와 창틀 배수구 막힘 확인", "맞바람이 통하는 창문 두 개를 함께 열 수 있어야 환기가 쉬워요. 창틀 배수구가 막혀 있으면 결로수가 고일 수 있으니 미리 뚫어 둡니다."),
        ],
    },
    {
        "id": "d14",
        "badge": "입주 후 2주",
        "title": "입주 후 2주 · 조립 수평과 습도·환기 루틴",
        "sub": "침대를 조립한 뒤 처음 2주 동안 수평·간격을 잡고, 환기와 습도 루틴을 몸에 익혀요.",
        "items": [
            ("d14-1", "프레임 조립 후 수평계로 네 모서리·가운데 확인(0.5° 이내)", "매트리스를 올리기 전에 단단한 프레임 위에서 수평을 재고, 1°를 넘으면 다리 높낮이 조절이나 단단한 받침으로 먼저 맞춥니다."),
            ("d14-2", "프레임과 벽 사이 5cm 이상 간격 두기", "벽과 침대 사이에 5cm 이상 공기 길을 두면 하부 통풍과 결로·곰팡이 예방에 도움이 됩니다."),
            ("d14-3", "매트리스가 밀리지 않게 고정, 갈빗대 간격 5~7cm 재확인", "폼·라텍스 매트리스는 갈빗대 간격이 넓으면 처질 수 있어 5~7cm 이하인지 조립 후 한 번 더 확인하세요."),
            ("d14-4", "입주 첫 2주 매일 환기 — 아침 이불 걷고 5분, 하루 2~3회 5~10분 맞통풍", "새 집은 공사 잔여 습기와 냄새가 남아 있기 쉬워요. 아침 기상 직후 이불을 걷고 창문을 5분, 낮에는 두 창문을 함께 열어 맞통풍합니다."),
            ("d14-5", "온습도계로 침실 습도 45~55% 확인, 60% 넘으면 제습기·에어컨 50% 설정", "습도가 60%를 넘으면 곰팡이·집먼지진드기가 번식하기 쉬워요. 방 크기에 맞는 제습기 용량은 용량 계산기로 확인해 보세요."),
            ("d14-6", "매트리스 1~2주에 한 번 세워 밑면 통풍, 침구 55℃ 이상 세탁", "매트리스를 세워 하루 정도 밑면에 공기를 쐬고, 침구는 주 1회 55℃ 이상으로 세탁·건조하면 위생 관리에 좋습니다."),
        ],
    },
]


def build_movein_checklist(posts):
    """이사·입주 D-day 침대 체크리스트 페이지 (/movein-bed-checklist/index.html)."""
    cta_url = CTA.get("url", "") or "#"
    cta_label = CTA.get("button_label", "무료 방문 점검 신청하기 (30초)")
    faqs = MOVEIN_FAQS
    by_slug = {p["slug"]: p for p in posts}
    picks = [by_slug[s] for s in (
        "hoeryong-parkview-january-movein-condensation-checklist",
        "bed-frame-level-breathability",
        "uijeongbu-apartment-winter-condensation",
    ) if s in by_slug][:3]
    related = "".join(post_card_html(p, "../") for p in picks)

    phases_html = []
    total_items = 0
    for ph in MOVEIN_PHASES:
        items_html = []
        for iid, title, desc in ph["items"]:
            total_items += 1
            items_html.append(
                '<li class="mc-item"><label class="mc-label" for="mc-%s">'
                '<input type="checkbox" id="mc-%s" data-item="%s" data-phase="%s">'
                '<span class="mc-box" aria-hidden="true"></span>'
                '<span class="mc-text"><span class="mc-item-title">%s</span>'
                '<span class="mc-item-desc">%s</span></span></label></li>'
                % (iid, iid, iid, ph["id"], esc(title), esc(desc))
            )
        phases_html.append(
            '<section class="mc-phase" data-phase="%s" aria-labelledby="mcH-%s">'
            '<div class="mc-phase-head"><span class="mc-phase-badge">%s</span>'
            '<div class="mc-phase-copy"><h3 id="mcH-%s">%s</h3><p>%s</p></div>'
            '<span class="mc-phase-count" id="mcCount-%s">0/%d</span></div>'
            '<ul class="mc-list">%s</ul></section>'
            % (ph["id"], ph["id"], esc(ph["badge"]), ph["id"], esc(ph["title"]), esc(ph["sub"]),
               ph["id"], len(ph["items"]), "".join(items_html))
        )
    phases = "\n".join(phases_html)

    body = '''<div class="tool-page">
<nav class="container tool-breadcrumb" aria-label="breadcrumb">
<ol class="breadcrumb"><li><a href="../index.html">홈</a></li><li><a href="../index.html#tools">도구</a></li><li aria-current="page">이사·입주 D-day 침대 체크리스트</li></ol>
</nav>

<section class="page-hero tool-hero">
<div class="container tool-hero-grid">
<div class="tool-hero-copy">
<span class="eyebrow">FREE TOOL · 저장형 체크리스트</span>
<h1>이사·입주 D-day<br>침대 체크리스트</h1>
<p class="lead">이사 날짜를 넣으면 <strong>D-7 · D-1 · 입주 후 2주</strong> 단계별 침대 점검 항목 <strong>15개</strong>를 날짜에 맞춰 보여드려요. 체크한 항목은 이 브라우저에 자동 저장돼 다시 열어도 이어서 볼 수 있습니다.</p>
<ul class="tool-facts"><li>15개 항목 · 3단계</li><li>체크 자동 저장</li><li>인쇄·PDF 저장용 레이아웃</li></ul>
<a class="btn btn-gold" href="#mcCard">체크리스트 시작하기 ↓</a>
</div>
<div class="tool-hero-art">
<svg viewBox="0 0 360 280" role="img" aria-label="벽과 5cm 간격을 둔 침대 프레임과 D-7·D-1·입주 후 2주 단계를 표현한 일러스트">
<title>이사·입주 D-day 침대 체크리스트 일러스트</title>
<rect x="0" y="0" width="360" height="280" rx="24" fill="var(--surface)" stroke="var(--line)"/>
<rect x="20" y="34" width="14" height="190" rx="4" fill="var(--ig-soft)" opacity=".55"/>
<line x1="34" y1="120" x2="62" y2="120" stroke="var(--ig-warm)" stroke-width="2"/>
<text x="48" y="110" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--ig-warm)">5cm+</text>
<rect x="64" y="108" width="176" height="30" rx="10" fill="var(--ig-accent-soft)" stroke="var(--ig-accent)" stroke-width="2"/>
<text x="152" y="127" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ig-accent)">매트리스</text>
<rect x="64" y="138" width="176" height="10" rx="4" fill="var(--ig-accent)"/>
<g fill="var(--ig-accent)">
<rect x="80" y="138" width="14" height="6" rx="2"/><rect x="112" y="138" width="14" height="6" rx="2"/>
<rect x="144" y="138" width="14" height="6" rx="2"/><rect x="176" y="138" width="14" height="6" rx="2"/>
<rect x="208" y="138" width="14" height="6" rx="2"/>
</g>
<rect x="74" y="148" width="8" height="36" rx="2" fill="var(--ig-accent)"/>
<rect x="222" y="148" width="8" height="36" rx="2" fill="var(--ig-accent)"/>
<rect x="148" y="148" width="8" height="36" rx="2" fill="var(--ig-gold)"/>
<line x1="60" y1="186" x2="244" y2="186" stroke="var(--ig-soft)" stroke-width="2" stroke-dasharray="5 5"/>
<rect x="252" y="30" width="88" height="206" rx="16" fill="var(--surface-2)" stroke="var(--line-strong)" stroke-width="2"/>
<text x="296" y="52" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--ink-3)">이사 D-day</text>
<rect x="262" y="62" width="68" height="28" rx="9" fill="var(--ig-accent-soft)"/>
<text x="296" y="81" text-anchor="middle" font-size="12" font-weight="800" fill="var(--ig-accent)">D-7</text>
<rect x="262" y="96" width="68" height="28" rx="9" fill="var(--ig-gold-soft)"/>
<text x="296" y="115" text-anchor="middle" font-size="12" font-weight="800" fill="var(--ink-2)">D-1</text>
<rect x="262" y="130" width="68" height="28" rx="9" fill="var(--ig-blue-soft)"/>
<text x="296" y="149" text-anchor="middle" font-size="10.5" font-weight="800" fill="var(--ink-2)">입주 후 2주</text>
<rect x="262" y="170" width="68" height="10" rx="5" fill="var(--bg-2)"/>
<rect x="262" y="170" width="40" height="10" rx="5" fill="var(--ig-accent)"/>
<text x="296" y="196" text-anchor="middle" font-size="9.5" fill="var(--ink-3)">15개 항목 저장</text>
<text x="296" y="212" text-anchor="middle" font-size="9.5" fill="var(--ink-3)">자동 진행률</text>
<rect x="20" y="232" width="320" height="30" rx="10" fill="var(--ig-accent-soft)"/>
<text x="180" y="251" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--ig-accent)">이사 날짜 입력 → 단계별 체크 → 자동 저장·인쇄</text>
</svg>
</div>
</div>
</section>

<section class="tool-section" id="check">
<div class="container container--narrow">

<div class="tool-card" id="mcCard">
<div class="tool-card-top"><h2>이사·입주일 입력</h2><span>MOVE-IN D-DAY</span></div>
<div class="mc-top">
<div class="mc-date-field">
<label for="mcDate">이사·입주 날짜</label>
<input type="date" id="mcDate" name="mcDate">
</div>
<div class="mc-dday-box">
<span class="mc-dday-label">D-day</span>
<strong class="mc-dday" id="mcDday" aria-live="polite">날짜를 입력해 주세요</strong>
</div>
</div>
<p class="mc-phase-hint" id="mcPhaseHint">이사 날짜를 넣으면 지금 확인하면 좋은 단계를 표시해 드려요.</p>
<div class="mc-progress-wrap">
<div class="mc-progress-head"><span>전체 진행률</span><strong id="mcProgressText">0 / {{TOTAL}} 완료 (0%)</strong></div>
<div class="mc-progress" id="mcProgress" role="progressbar" aria-label="체크리스트 진행률" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><span class="mc-progress-fill" id="mcProgressFill"></span></div>
</div>
<div class="mc-actions">
<button type="button" class="btn btn-ghost btn-sm" id="mcPrint">인쇄·PDF 저장</button>
<button type="button" class="btn btn-ghost btn-sm" id="mcReset">진행 초기화</button>
<span class="mc-saved" id="mcSaved">체크 상태는 이 브라우저에만 저장됩니다</span>
</div>
<p class="tool-checkline">이사 전 침대·침실 상태를 직접 점검받고 싶다면 → <a href="{{CTA_URL}}" target="_blank" rel="noopener">무료 방문 점검 신청</a></p>
</div>

<div class="mc-print-head">
<strong>이사·입주 D-day 침대 체크리스트</strong>
<span id="mcPrintMeta">이사일: — · 진행률: 0 / {{TOTAL}}</span>
</div>

{{PHASES}}

{{PDF_LINE}}

{{CONTACT_BRIDGE}}

<div class="tool-result tool-result--cta" aria-label="무료 침대·침실 방문 점검 안내">
<div>
<span class="cta-eyebrow">무료 침대·침실 방문 점검</span>
<h3>이사 전에 현장에서 한 번 확인해 보세요</h3>
<p>무료 방문 점검을 신청하기 전에 가장 많이 궁금해하시는 두 가지를 먼저 안내해 드립니다.</p>
{{CTA_ASSURE}}
</div>
{{CTA_ACTIONS}}
</div>

<div class="tool-guide">
<h2>이사 날짜별로 이렇게 활용하세요</h2>
<div class="tool-guide-grid">
<div class="tool-guide-card"><strong>D-7 · 실측과 준비</strong><span>새 침실에 침대가 들어갈 자리(양옆 50cm, 벽과 5cm)를 재고, 프레임 볼트·갈빗대·매트리스 습기를 미리 점검합니다.</span></div>
<div class="tool-guide-card"><strong>D-1 · 부품 정리</strong><span>볼트·부품을 한 봉투에 모아 라벨링하고, 매트리스 커버와 온습도계·수평계 자리를 정합니다.</span></div>
<div class="tool-guide-card"><strong>입주 후 2주 · 수평과 환기</strong><span>프레임 수평 0.5° 이내와 벽 간격 5cm를 확인하고, 하루 2~3회 환기와 침실 습도 45~55% 루틴을 잡습니다.</span></div>
</div>
<div class="tool-guide-grid" style="margin-top:12px">
<a class="tool-guide-card" href="../humidifier-dehumidifier-size/index.html"><strong>방 크기별 가습기·제습기 용량 계산기</strong><span>입주 후 습도 관리에 필요한 하루 용량과 가동시간을 방 면적으로 계산해 보세요.</span></a>
<a class="tool-guide-card" href="../diagnosis/index.html"><strong>30초 결로·곰팡이 자가진단</strong><span>이사 간 집에 결로·곰팡이 징후가 있다면 6문항으로 위험 등급을 먼저 확인하세요.</span></a>
<a class="tool-guide-card" href="../replace-check/index.html"><strong>매트리스·프레임 교체 시기 1분 체크</strong><span>옮길 침대의 교체 신호가 궁금하다면 6문항 체크로 먼저 확인해 보세요.</span></a>
</div>
</div>

<div class="tool-faq">
<h2>자주 묻는 질문</h2>
{{FAQ_HTML}}
</div>

<div class="tool-cta-wrap">{{CTA_BANNER}}</div>

<div class="tool-related">
<h2>함께 읽으면 좋은 인사이트</h2>
<div class="card-grid">{{RELATED_POSTS}}</div>
</div>

</div>
</section>
</div>

<script>
(function () {
  "use strict";
  var KEY = "ssl_movein_bed_checklist_v1";
  var boxes = Array.prototype.slice.call(document.querySelectorAll(".mc-item input[type=checkbox]"));
  var dateInput = document.getElementById("mcDate");
  var ddayEl = document.getElementById("mcDday");
  var hintEl = document.getElementById("mcPhaseHint");
  var fillEl = document.getElementById("mcProgressFill");
  var barEl = document.getElementById("mcProgress");
  var textEl = document.getElementById("mcProgressText");
  var savedEl = document.getElementById("mcSaved");
  var printMeta = document.getElementById("mcPrintMeta");
  var phases = Array.prototype.slice.call(document.querySelectorAll(".mc-phase"));
  if (!dateInput || !boxes.length) return;
  var TOTAL = boxes.length;
  var state = { date: "", checked: {} };

  function load() {
    try {
      var raw = localStorage.getItem(KEY);
      if (!raw) return;
      var data = JSON.parse(raw);
      if (data && typeof data === "object") {
        if (typeof data.date === "string" && /^\\d{4}-\\d{2}-\\d{2}$/.test(data.date)) state.date = data.date;
        if (data.checked && typeof data.checked === "object") state.checked = data.checked;
      }
    } catch (e) {}
  }
  function save(stamp) {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {}
    var d = new Date();
    var hh = ("0" + d.getHours()).slice(-2), mm = ("0" + d.getMinutes()).slice(-2);
    savedEl.textContent = (stamp ? "저장됨 " : "자동 저장 ") + hh + ":" + mm + " · 이 브라우저에만 저장";
  }
  function today0() { var d = new Date(); d.setHours(0, 0, 0, 0); return d; }
  function parseDate(s) {
    if (!/^\\d{4}-\\d{2}-\\d{2}$/.test(s)) return null;
    var p = s.split("-");
    var d = new Date(parseInt(p[0], 10), parseInt(p[1], 10) - 1, parseInt(p[2], 10));
    d.setHours(0, 0, 0, 0);
    return isNaN(d.getTime()) ? null : d;
  }
  function updateDday() {
    var md = parseDate(state.date);
    phases.forEach(function (ph) { ph.classList.remove("is-current"); });
    if (!md) {
      ddayEl.textContent = "날짜를 입력해 주세요";
      ddayEl.className = "mc-dday";
      hintEl.textContent = "이사 날짜를 넣으면 지금 확인하면 좋은 단계를 표시해 드려요.";
      return;
    }
    var days = Math.round((md - today0()) / 86400000);
    var label, cur, hint;
    if (days > 1) {
      label = "D-" + days; cur = "d7";
      hint = "이사까지 " + days + "일 남았어요. 지금은 D-7 준비 단계를 차례로 점검해 보세요.";
    } else if (days === 1) {
      label = "D-1"; cur = "d1";
      hint = "내일이 이사날이에요. D-1 단계의 부품 정리와 새 집 환경 준비를 확인해 보세요.";
    } else if (days === 0) {
      label = "D-DAY"; cur = "d1";
      hint = "오늘이 이사·입주일이에요. D-1 단계를 마무리하고 입주 후 2주 항목을 이어서 확인하세요.";
    } else if (days >= -14) {
      label = "D+" + Math.abs(days); cur = "d14";
      hint = "입주 후 " + Math.abs(days) + "일째예요. 지금은 입주 후 2주 단계를 확인해 보세요.";
    } else {
      label = "입주 후 " + Math.abs(days) + "일"; cur = "d14";
      hint = "입주 후 2주가 지났어요. 마지막 단계 항목을 천천히 확인해 보세요.";
    }
    ddayEl.textContent = label;
    ddayEl.className = "mc-dday is-set" + (days < 0 ? " is-after" : "");
    hintEl.textContent = hint;
    phases.forEach(function (ph) { if (ph.getAttribute("data-phase") === cur) ph.classList.add("is-current"); });
  }
  function updateProgress() {
    var done = 0;
    var byPhase = {};
    boxes.forEach(function (cb) {
      var ph = cb.getAttribute("data-phase") || "";
      if (!byPhase[ph]) byPhase[ph] = { done: 0, total: 0 };
      byPhase[ph].total += 1;
      var checked = !!state.checked[cb.getAttribute("data-item")];
      cb.checked = checked;
      var item = cb.closest ? cb.closest(".mc-item") : null;
      if (item) item.classList.toggle("is-done", checked);
      if (checked) { done += 1; byPhase[ph].done += 1; }
    });
    var pct = TOTAL ? Math.round(done / TOTAL * 100) : 0;
    fillEl.style.width = pct + "%";
    barEl.setAttribute("aria-valuenow", String(pct));
    textEl.textContent = done + " / " + TOTAL + " 완료 (" + pct + "%)";
    phases.forEach(function (ph) {
      var id = ph.getAttribute("data-phase");
      var el = document.getElementById("mcCount-" + id);
      var b = byPhase[id] || { done: 0, total: 0 };
      if (el) el.textContent = b.done + "/" + b.total;
    });
    if (printMeta) printMeta.textContent = "이사일: " + (state.date || "—") + " · 진행률: " + done + " / " + TOTAL;
  }

  function onDateChange() {
    var v = dateInput.value || "";
    if (v === state.date) return;
    state.date = v;
    save(true);
    updateDday();
    updateProgress();
    try { if (typeof window.gtag === "function") window.gtag("event", "tool_checklist", { tool_name: "movein_bed_checklist", action: "date_set" }); } catch (e) {}
  }
  dateInput.addEventListener("change", onDateChange);
  dateInput.addEventListener("input", onDateChange);
  boxes.forEach(function (cb) {
    cb.addEventListener("change", function () {
      var k = cb.getAttribute("data-item");
      if (cb.checked) state.checked[k] = true; else delete state.checked[k];
      save(false);
      updateProgress();
      try { if (typeof window.gtag === "function" && cb.checked) window.gtag("event", "tool_checklist", { tool_name: "movein_bed_checklist", action: "check_item", item: k }); } catch (e) {}
    });
  });
  document.getElementById("mcPrint").addEventListener("click", function () { updateProgress(); window.print(); });
  document.getElementById("mcReset").addEventListener("click", function () {
    if (!window.confirm("저장된 이사 날짜와 체크 상태를 모두 지울까요?")) return;
    state = { date: "", checked: {} };
    dateInput.value = "";
    try { localStorage.removeItem(KEY); } catch (e) {}
    savedEl.textContent = "체크 상태는 이 브라우저에만 저장됩니다";
    updateDday();
    updateProgress();
    document.getElementById("mcCard").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  window.addEventListener("beforeprint", updateProgress);

  load();
  dateInput.value = state.date;
  updateDday();
  updateProgress();
})();
</script>
'''

    body = (body
            .replace("{{TOTAL}}", str(total_items))
            .replace("{{PHASES}}", phases)
            .replace("{{PDF_LINE}}", pdf_download_line_html("../", "이사·입주 때 함께 보는 겨울철 침실 셀프 체크리스트 PDF"))
            .replace("{{CONTACT_BRIDGE}}", contact_bridge_html("movein_checklist", "../"))
            .replace("{{FAQ_HTML}}", tool_faq_html(faqs))
            .replace("{{RELATED_POSTS}}", related)
            .replace("{{CTA_BANNER}}", cta_banner_html("../", show_precheck=False))
            .replace("{{CTA_URL}}", esc(cta_url))
            .replace("{{CTA_LABEL}}", esc(cta_label))
            .replace("{{CTA_ASSURE}}", cta_assure_html())
            .replace("{{CTA_ACTIONS}}", cta_action_html("../")))

    description = (
        "이사·입주 D-day 침대 체크리스트. 이사 날짜를 넣으면 D-7·D-1·입주 후 2주 단계별로 "
        "프레임 볼트·수평, 갈빗대, 매트리스 습기, 벽과 5cm 이상 간격, 환기·습도 등 15개 항목을 보여주고 "
        "체크 상태를 브라우저에 자동 저장합니다. 인쇄·PDF용 레이아웃도 제공합니다."
    )
    jsonld = tool_page_jsonld(
        page_url=MOVEIN_URL,
        name="이사·입주 D-day 침대 체크리스트",
        description=description,
        faqs=faqs,
        breadcrumb_name="이사·입주 D-day 침대 체크리스트",
    )
    html_doc = page_shell(
        title="이사·입주 D-day 침대 체크리스트 | " + SITE_TITLE,
        description=description,
        canonical=MOVEIN_URL,
        root="../",
        active="index.html#tools",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="이사·입주 D-day 침대 체크리스트">\n'
            '<link rel="stylesheet" href="../assets/tools.css">\n'
            + jsonld_script(jsonld)
        ),
        body_class="page-tool page-movein-checklist",
    )
    out_dir = ROOT / "movein-bed-checklist"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# 무료 미니 도구 5탄 — 방 크기별 가습기·제습기 용량·가동시간 계산기 (/humidifier-dehumidifier-size/)
# ---------------------------------------------------------------------------
SIZE_FAQS = [
    {"q": "권장 용량과 가동시간은 어떻게 계산하나요?",
     "a": "방 부피(면적 × 천장 높이)와 실내 온도에서 현재·목표 습도의 절대습도 차이를 마그누스 근사식으로 구합니다. 여기에 공기 교체 횟수(회/h)와 여유율 1.2배를 곱해 하루 필요 가습·제습량(L/일)을 내고, 가습기는 취침 8시간 기준의 시간당 가습량(mL/h)을, 제습기는 실내 온도 보정을 거친 제품 표기 용량(L/일)을 표준 용량 단계에서 고릅니다."},
    {"q": "평과 ㎡는 어떻게 바꾸나요?",
     "a": "1평 = 3.3058㎡입니다. 계산기의 ㎡·평 버튼을 누르면 입력한 면적이 자동으로 환산됩니다. 예를 들어 15㎡는 약 4.5평입니다."},
    {"q": "제습기 표기 용량(L/일)과 계산 결과가 다른 이유는 무엇인가요?",
     "a": "제품에 적힌 제습량은 일반적으로 27℃·60% 표준 조건에서 잰 값이라, 실내 온도가 낮으면 실제 제습량이 줄어듭니다. 계산기는 22℃ 이하 ×1.8, 23~25℃ ×1.5, 26℃ 이상 ×1.0으로 보정해 권장 표기 용량을 잡았습니다. 제품 방식(컴프레서·제습제)에 따라 차이가 크므로 상품 표기 조건을 함께 확인해 주세요."},
    {"q": "가습기 표기 mL/h는 무엇인가요?",
     "a": "가습기가 한 시간에 내보내는 물의 양(시간당 가습량)입니다. 계산 결과의 '권장 제품 표기 용량' 이상인 제품을 고르면, 하루 권장 가동시간 안에 필요한 수분을 채울 수 있습니다."},
    {"q": "하루 가동시간은 어떻게 활용하나요?",
     "a": "권장 용량의 제품으로 하루 필요량을 채우는 데 걸리는 시간입니다. 가습기는 취침 30~60분 전에 켜서 8시간 안팎, 제습기는 목표 습도까지 연속 가동한 뒤 자동 습도 조절로 50~55%에서 멈추도록 설정하는 것을 권장합니다. 온습도계로 실제 습도를 확인하며 조절하세요."},
    {"q": "입력한 값은 저장되거나 전송되나요?",
     "a": "아니요. 모든 계산은 지금 보고 있는 브라우저 안에서만 이루어지며, 입력값과 결과는 어느 서버로도 전송·저장되지 않습니다. 브라우저를 닫으면 사라집니다."},
]


def build_size_calculator(posts):
    """방 크기별 가습기·제습기 용량·가동시간 계산기 (/humidifier-dehumidifier-size/index.html)."""
    cta_url = CTA.get("url", "") or "#"
    cta_label = CTA.get("button_label", "무료 방문 점검 신청하기 (30초)")
    faqs = SIZE_FAQS
    by_slug = {p["slug"]: p for p in posts}
    picks = [by_slug[s] for s in (
        "winter-heating-dry-bedroom-humidity-40-50",
        "bedroom-humidity-air-quality",
        "uijeongbu-apartment-winter-condensation",
    ) if s in by_slug][:3]
    related = "".join(post_card_html(p, "../") for p in picks)

    disclosure = CTA.get("affiliate_disclosure", "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.")
    humid_link = CTA.get("coupang_humidifier_url", "https://link.coupang.com/a/jLPQFFe4aW")
    dehumid_link = CTA.get("coupang_dehumidifier_url", "https://link.coupang.com/a/jLPznahtCe")

    body = '''<div class="tool-page">
<nav class="container tool-breadcrumb" aria-label="breadcrumb">
<ol class="breadcrumb"><li><a href="../index.html">홈</a></li><li><a href="../index.html#tools">도구</a></li><li aria-current="page">방 크기별 가습기·제습기 용량 계산기</li></ol>
</nav>

<div class="container tool-disclosure-wrap"><p class="affiliate-disclosure">{{DISCLOSURE}}</p></div>

<section class="page-hero tool-hero">
<div class="container tool-hero-grid">
<div class="tool-hero-copy">
<span class="eyebrow">FREE TOOL · 계산기 4탄</span>
<h1>방 크기별<br>가습기·제습기 용량 계산기</h1>
<p class="lead">방 면적(평·㎡), 천장 높이, 실내 온도, 현재·목표 습도를 넣으면 <strong>하루 필요 가습·제습량(L/일)</strong>과 <strong>권장 제품 용량(mL/h · L/일)</strong>, <strong>하루 가동시간</strong>을 바로 계산해요.</p>
<ul class="tool-facts"><li>6개 입력 · 약 20초</li><li>평 ↔ ㎡ 전환</li><li>입력값은 브라우저 밖으로 나가지 않아요</li></ul>
<a class="btn btn-gold" href="#szCard">바로 계산하기 ↓</a>
</div>
<div class="tool-hero-art">
<svg viewBox="0 0 360 280" role="img" aria-label="방 면적과 습도 게이지, 가습 방울과 제습 표시를 표현한 일러스트">
<title>방 크기별 가습기·제습기 용량 계산기 일러스트</title>
<rect x="0" y="0" width="360" height="280" rx="24" fill="var(--surface)" stroke="var(--line)"/>
<rect x="24" y="34" width="180" height="150" rx="14" fill="var(--ig-blue-soft)" stroke="var(--ig-blue)" stroke-width="2"/>
<line x1="84" y1="34" x2="84" y2="184" stroke="var(--ig-blue)" stroke-width="1.5" opacity=".5"/>
<line x1="144" y1="34" x2="144" y2="184" stroke="var(--ig-blue)" stroke-width="1.5" opacity=".5"/>
<line x1="24" y1="84" x2="204" y2="84" stroke="var(--ig-blue)" stroke-width="1.5" opacity=".5"/>
<line x1="24" y1="134" x2="204" y2="134" stroke="var(--ig-blue)" stroke-width="1.5" opacity=".5"/>
<text x="114" y="116" text-anchor="middle" font-size="20" font-weight="900" fill="var(--ig-blue)">15㎡</text>
<text x="114" y="138" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--ink-3)">≈ 4.5평 · 천장 2.4m</text>
<text x="114" y="162" text-anchor="middle" font-size="10" fill="var(--ink-3)">바닥 면적 × 천장 높이 = 방 부피</text>
<rect x="224" y="34" width="112" height="150" rx="16" fill="var(--surface-2)" stroke="var(--line-strong)" stroke-width="2"/>
<text x="280" y="56" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--ink-3)">목표 습도 45~55%</text>
<rect x="240" y="68" width="80" height="16" rx="8" fill="var(--bg-2)"/>
<rect x="240" y="68" width="36" height="16" rx="8" fill="var(--ig-blue)"/>
<rect x="276" y="68" width="20" height="16" rx="4" fill="var(--ig-accent)"/>
<text x="258" y="102" text-anchor="middle" font-size="10" fill="var(--ink-3)">지금 30%</text>
<text x="300" y="102" text-anchor="middle" font-size="10" fill="var(--ink-3)">목표 45%</text>
<g fill="var(--ig-blue)">
<path d="M252 122c0-7 5.5-13 5.5-13s5.5 6 5.5 13a5.5 5.5 0 0 1-11 0z"/>
<path d="M276 128c0-5 4-9 4-9s4 4 4 9a4 4 0 0 1-8 0z"/>
</g>
<text x="266" y="160" text-anchor="middle" font-size="9.5" fill="var(--ink-3)">가습 mL/h</text>
<text x="300" y="160" text-anchor="middle" font-size="9.5" fill="var(--ink-3)">제습 L/일</text>
<rect x="24" y="200" width="312" height="44" rx="12" fill="var(--ig-accent-soft)"/>
<text x="180" y="219" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ig-accent)">면적 · 천장고 · 현재/목표 습도 → 권장 용량</text>
<text x="180" y="236" text-anchor="middle" font-size="10" fill="var(--ink-2)">하루 필요량(L/일) · 하루 가동시간(시간)</text>
</svg>
</div>
</div>
</section>

<section class="tool-section" id="calc">
<div class="container container--narrow">

<div class="tool-card" id="szCard">
<div class="tool-card-top"><h2>우리 방 조건 입력</h2><span>ROOM SIZE · 20초</span></div>
<form id="szForm" class="hc-form" novalidate>
<div class="hc-field">
<label for="szArea">방 면적</label>
<div class="sz-area-row">
<div class="hc-input-wrap"><input id="szArea" name="szArea" type="number" inputmode="decimal" min="0.5" max="400" step="0.1" value="15"><span id="szAreaUnit">㎡</span></div>
<div class="sz-unit-toggle" role="group" aria-label="면적 단위">
<button type="button" class="sz-unit-btn is-active" data-unit="m2" aria-pressed="true">㎡</button>
<button type="button" class="sz-unit-btn" data-unit="pyeong" aria-pressed="false">평</button>
</div>
</div>
</div>
<div class="hc-field">
<label for="szCeil">천장 높이</label>
<div class="hc-input-wrap"><input id="szCeil" name="szCeil" type="number" inputmode="decimal" min="2" max="4" step="0.1" value="2.4"><span>m</span></div>
</div>
<div class="hc-field">
<label for="szTemp">실내 온도</label>
<div class="hc-input-wrap"><input id="szTemp" name="szTemp" type="number" inputmode="decimal" min="5" max="35" step="0.5" value="21"><span>℃</span></div>
</div>
<div class="hc-field">
<label for="szCur">현재 습도</label>
<div class="hc-input-wrap"><input id="szCur" name="szCur" type="number" inputmode="numeric" min="10" max="100" step="1" value="30"><span>%</span></div>
</div>
<div class="hc-field">
<label for="szTarget">목표 습도</label>
<div class="hc-input-wrap"><input id="szTarget" name="szTarget" type="number" inputmode="numeric" min="20" max="80" step="1" value="45"><span>%</span></div>
</div>
<div class="hc-field">
<label for="szAch">공기 교체(틈새·환기)</label>
<select id="szAch" name="szAch"><option value="0.3">낮음 — 문 닫힘, 틈새 적음 (0.3회/h)</option><option value="0.5" selected>보통 — 일반 침실 (0.5회/h)</option><option value="0.8">잦음 — 환기 자주 (0.8회/h)</option></select>
</div>
<div class="hc-actions"><button type="submit" class="btn btn-primary" id="szCalcBtn">용량·가동시간 계산하기</button><button type="button" class="btn btn-ghost btn-sm" id="szReset">초기화</button></div>
</form>
<p class="rc-hint" id="szHint" hidden></p>
<p class="tool-note">※ 입력값은 서버로 전송·저장되지 않고 지금 보는 브라우저에서만 계산됩니다. 결과는 일반적인 환경 관리 참고 자료이며, 제품 표기 용량·조건은 상품 페이지에서 확인해 주세요.</p>
</div>

<div class="tool-result" id="szResult" hidden aria-live="polite" data-level="humid">
<span class="eyebrow">계산 결과</span>
<div class="tool-result-badge-row"><span class="tool-badge" id="szBadge">가습 필요</span><span class="tool-score">방 부피 <strong id="szVolume">36 ㎥</strong></span></div>
<h2 id="szTitle" tabindex="-1">결과</h2>
<p id="szDesc"></p>
<div class="hc-metrics">
<div class="hc-metric"><span>하루 필요량</span><strong id="szM1">1.4 L/일</strong><small>물 무게 기준 (1L ≈ 1kg)</small></div>
<div class="hc-metric"><span>권장 제품 표기 용량</span><strong id="szM2">200 mL/h</strong><small id="szM2Sub">가습기 표기 · 시간당 가습량</small></div>
<div class="hc-metric"><span>하루 가동시간</span><strong id="szM3">7.1시간</strong><small id="szM3Sub">권장 용량 기준</small></div>
<div class="hc-metric"><span>절대습도 차이</span><strong id="szM4">2.7 g/㎥</strong><small id="szM4Sub">30% → 45% · 21℃</small></div>
</div>
<p class="hc-detail" id="szDetail"></p>
<h3 class="tool-sub">지금 바로 실천할 팁</h3>
<ol class="tool-tips" id="szTips"></ol>
<div class="tool-result-actions">
<button type="button" class="btn btn-ghost btn-sm" id="szCopy">결과 복사하기</button>
<a class="btn btn-ghost btn-sm" href="../humidity-calc/index.html">겨울 침실 습도·환기 계산기 →</a>
<a class="btn btn-ghost btn-sm" href="../movein-bed-checklist/index.html">이사·입주 침대 체크리스트 →</a>
</div>
{{CONTACT_BRIDGE}}
</div>

<p class="tool-checkline">우리 집 습도·결로를 직접 측정·점검받고 싶다면 → <a href="{{CTA_URL}}" target="_blank" rel="noopener">무료 방문 점검 신청</a></p>

<aside class="affiliate-box" aria-label="함께 확인하면 좋은 생활 소품">
<p class="affiliate-box-title">계산 결과에 맞춰 비교해 볼 수 있는 제품</p>
<ul class="affiliate-list">
<li id="affHumid"><a href="{{HUMID_LINK}}" target="_blank" rel="noopener sponsored">침실 가습기</a><span>가습 모드 — 제품 표기 시간당 가습량(mL/h)을 확인하세요.</span></li>
<li id="affDehumid"><a href="{{DEHUMID_LINK}}" target="_blank" rel="noopener sponsored">가정용 제습기</a><span>제습 모드 — 제품 표기 하루 제습량(L/일)과 표준 조건을 확인하세요.</span></li>
</ul>
<p class="affiliate-box-note">위 링크는 쿠팡 파트너스 제휴 링크입니다. 링크를 통한 활동에 따라 일정액의 수수료를 제공받습니다. 제품의 표기 용량·표준 조건·가동 조건은 상품 페이지에서 확인해 주세요.</p>
</aside>

<div class="tool-result tool-result--cta" aria-label="무료 수면·공간 정밀진단 안내">
<div>
<span class="cta-eyebrow">무료 수면·공간 정밀진단</span>
<h3>침실 습도가 계속 안 잡히면, 현장에서 함께 확인해 보세요</h3>
<p>무료 방문 점검을 신청하기 전에 가장 많이 궁금해하시는 두 가지를 먼저 안내해 드립니다.</p>
{{CTA_ASSURE}}
</div>
{{CTA_ACTIONS}}
</div>

<div class="tool-guide">
<h2>이렇게 계산합니다</h2>
<div class="tool-formula">
<p><strong>1) 절대습도(g/㎥):</strong> <code>AH = 216.7 × (RH ÷ 100) × e_s(T) ÷ (273.15 + T)</code>, <code>e_s(T) = 6.112 × exp(17.62T ÷ (243.12 + T))</code> — 실내 온도 T(℃)에서 공기 1㎥에 든 수증기 양을 마그누스 근사식으로 구합니다.</p>
<p><strong>2) 방 부피(㎥):</strong> <code>면적(㎡) × 천장 높이(m)</code> — 1평 = 3.3058㎡.</p>
<p><strong>3) 하루 필요량(L/일):</strong> <code>|AH목표 − AH현재| × 부피 × 공기 교체(회/h) × 24 × 1.2(여유) ÷ 1000</code> — 현재와 같은 습도를 유지하면서 목표까지 올리거나 내리는 데 하루 필요한 물의 양입니다.</p>
<p><strong>4) 가습기 권장 용량(mL/h):</strong> 하루 필요량을 취침 8시간 기준으로 나눈 값 이상인 표준 단계(150·200·300·400·500·700·1000·1500 mL/h)에서 고르고, 하루 가동시간은 <code>하루 필요량(mL) ÷ 용량(mL/h)</code>으로 계산합니다.</p>
<p><strong>5) 제습기 권장 용량(L/일):</strong> 제품 표기 제습량은 일반적으로 27℃·60% 표준 조건 기준이라 실내 온도가 낮으면 실제 제습량이 줄어듭니다. 22℃ 이하 ×1.8, 23~25℃ ×1.5, 26℃ 이상 ×1.0으로 보정한 값 이상인 표준 단계(5·10·12·16·20·25·30 L/일)에서 고르고, 하루 가동시간은 <code>24 × 하루 필요량 ÷ (표기 용량 ÷ 보정 계수)</code>로 계산합니다.</p>
<p>※ 공기 교체 횟수는 문을 닫은 침실 기준 기본 0.5회/h로 가정했습니다. 실제 집의 기밀도·바깥 날씨·실내 빨래 같은 습기 원인에 따라 차이가 날 수 있으므로, 온습도계로 45~55%를 확인하며 조절하세요.</p>
</div>
<div class="tool-guide-grid" style="margin-top:14px">
<a class="tool-guide-card" href="../humidity-calc/index.html"><strong>겨울 침실 적정 습도·환기 계산기</strong><span>실내·바깥 온도와 창 결로 여부로 목표 습도와 하루 환기 횟수를 계산해 보세요.</span></a>
<a class="tool-guide-card" href="../movein-bed-checklist/index.html"><strong>이사·입주 D-day 침대 체크리스트</strong><span>입주 첫 2주 환기·습도 45~55% 루틴을 단계별 체크리스트로 챙겨 보세요.</span></a>
<a class="tool-guide-card" href="../diagnosis/index.html"><strong>30초 결로·곰팡이 자가진단</strong><span>결로·곰팡이 징후가 있다면 6문항으로 위험 등급과 실천 팁을 먼저 확인하세요.</span></a>
</div>
</div>

{{PDF_LINE}}

<div class="tool-faq">
<h2>자주 묻는 질문</h2>
{{FAQ_HTML}}
</div>

<div class="tool-cta-wrap">{{CTA_BANNER}}</div>

<div class="tool-related">
<h2>함께 읽으면 좋은 인사이트</h2>
<div class="card-grid">{{RELATED_POSTS}}</div>
</div>

</div>
</section>
</div>

<script>
(function () {
  "use strict";
  var form = document.getElementById("szForm");
  var result = document.getElementById("szResult");
  if (!form || !result) return;
  var area = document.getElementById("szArea");
  var areaUnit = document.getElementById("szAreaUnit");
  var ceilH = document.getElementById("szCeil");
  var tempIn = document.getElementById("szTemp");
  var curIn = document.getElementById("szCur");
  var tgtIn = document.getElementById("szTarget");
  var achSel = document.getElementById("szAch");
  var hint = document.getElementById("szHint");
  var unitBtns = Array.prototype.slice.call(document.querySelectorAll(".sz-unit-btn"));
  var affHumid = document.getElementById("affHumid");
  var affDehumid = document.getElementById("affDehumid");
  var PYEONG = 3.3058;
  var HUM_TIERS = [150, 200, 300, 400, 500, 700, 1000, 1500];
  var DEH_TIERS = [5, 10, 12, 16, 20, 25, 30];
  var unit = "m2";
  var last = null;

  function num(v, d) { var n = parseFloat(v); return isFinite(n) ? n : d; }
  function clamp(n, a, b) { return Math.min(b, Math.max(a, n)); }
  function es(t) { return 6.112 * Math.exp(17.62 * t / (243.12 + t)); }
  function ah(t, rh) { return 216.7 * (rh / 100) * es(t) / (273.15 + t); }
  function fmt(n, d) { return (Math.round(n * Math.pow(10, d)) / Math.pow(10, d)).toFixed(d); }
  function trimNum(n) { return String(Math.round(n * 10) / 10); }
  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
  function showToast(msg) {
    var t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg; t.classList.add("is-visible");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(function () { t.classList.remove("is-visible"); }, 2200);
  }
  function dehFactor(t) { if (t <= 22) return 1.8; if (t <= 25) return 1.5; return 1.0; }
  function pickHumTier(need) {
    for (var i = 0; i < HUM_TIERS.length; i++) { if (HUM_TIERS[i] >= need) return HUM_TIERS[i]; }
    return Math.ceil(need / 100) * 100;
  }
  function pickDehTier(need) {
    for (var i = 0; i < DEH_TIERS.length; i++) { if (DEH_TIERS[i] >= need) return DEH_TIERS[i]; }
    return Math.ceil(need / 5) * 5;
  }

  unitBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = btn.getAttribute("data-unit");
      if (!next || next === unit) return;
      var raw = parseFloat(area.value);
      if (isFinite(raw)) {
        var conv = next === "pyeong" ? raw / PYEONG : raw * PYEONG;
        area.value = fmt(conv, 1);
      }
      unit = next;
      areaUnit.textContent = unit === "pyeong" ? "평" : "㎡";
      unitBtns.forEach(function (b) {
        var on = b === btn;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-pressed", on ? "true" : "false");
      });
      if (!result.hidden) compute(false);
    });
  });

  function compute(scroll) {
    var rawArea = clamp(num(area.value, unit === "pyeong" ? 4.5 : 15), 0.5, 400);
    var areaM2 = clamp(unit === "pyeong" ? rawArea * PYEONG : rawArea, 1, 300);
    var ceil = clamp(num(ceilH.value, 2.4), 2, 4);
    var t = clamp(num(tempIn.value, 21), 5, 35);
    var cur = clamp(Math.round(num(curIn.value, 30)), 10, 100);
    var target = clamp(Math.round(num(tgtIn.value, 45)), 20, 80);
    var ach = num(achSel.value, 0.5);
    if (!(ach > 0)) ach = 0.5;
    ceilH.value = trimNum(ceil); tempIn.value = trimNum(t); curIn.value = String(cur); tgtIn.value = String(target);

    var mode = target > cur ? "humid" : (target < cur ? "dehumid" : "same");
    var vol = areaM2 * ceil;
    var ahCur = ah(t, cur), ahTgt = ah(t, target);
    var diff = Math.abs(ahTgt - ahCur);

    if (mode === "same" || diff < 0.05) {
      result.hidden = true;
      hint.hidden = false;
      hint.textContent = "현재 습도와 목표 습도가 같아 계산할 가습·제습량이 없습니다. 목표 습도를 현재와 다르게 입력해 주세요.";
      return;
    }
    hint.hidden = true;

    var dailyL = diff * vol * ach * 24 * 1.2 / 1000;
    var dailyMl = dailyL * 1000;
    var pyeong = areaM2 / PYEONG;
    var badge, title, desc, m2, m2sub, runTxt, tips, detail;

    if (mode === "humid") {
      var needHour = dailyMl / 8;
      var humTier = pickHumTier(needHour);
      var runHours = dailyMl / humTier;
      badge = "가습 필요";
      title = "가습 모드 — 하루 약 " + fmt(dailyL, 1) + " L를 보충하면 돼요";
      desc = fmt(areaM2, 1) + "㎡(" + fmt(pyeong, 1) + "평) · 천장 " + fmt(ceil, 1) + "m · 실내 " + trimNum(t) + "℃ 기준으로 현재 " + cur + "%에서 목표 " + target + "%까지 올리는 데 하루 약 " + fmt(dailyL, 1) + " L의 수분이 필요합니다. 시간당 " + humTier + " mL/h 가습기라면 하루 약 " + fmt(Math.min(runHours, 24), 1) + "시간 가동으로 채울 수 있어요.";
      m2 = humTier + " mL/h";
      m2sub = "가습기 표기 · 시간당 가습량";
      runTxt = fmt(Math.min(runHours, 24), 1) + "시간";
      detail = "방 부피 " + fmt(vol, 1) + "㎥ · 절대습도 " + fmt(ahCur, 1) + " → " + fmt(ahTgt, 1) + " g/㎥ (차이 " + fmt(diff, 1) + " g/㎥) · 공기 교체 " + ach + "회/h · 여유율 1.2배 · 실내 " + trimNum(t) + "℃ · 1평=3.3058㎡ 가정.";
      tips = [
        { t: "가습기는 벽·가전에서 30cm, 코에서 2m 이상", b: "평평한 곳에 두고 미스트가 벽·가구·베개에 직접 닿지 않게 하세요. 바닥에서 1m 안팎 높이가 방 전체 습도를 고르게 합니다." },
        { t: "물은 매일 갈고 물통은 주 1~2회 세척", b: "물통과 진동자는 이틀에 한 번 헹구고 주 1회 중성세제로 세척한 뒤 3회 이상 헹구세요. 살균제·방향제는 넣지 않습니다." },
        { t: "45~55%를 넘기지 않게 자동 정지 활용", b: "습도가 55%를 넘으면 집먼지진드기·곰팡이가 번식하기 쉬워요. 온습도계로 확인하며 45~55%에서 멈추도록 설정하세요." }
      ];
      if (target > 55) tips.unshift({ t: "목표 습도 " + target + "%는 55%를 넘어요", b: "침실 습도는 45~55%를 권장합니다. 55%를 넘으면 집먼지진드기·곰팡이가 번식하기 쉬우니 목표를 50% 안팎으로 낮춰 보세요." });
      result.setAttribute("data-level", "humid");
    } else {
      var factor = dehFactor(t);
      var factorTxt = fmt(factor, 1);
      var ratedNeed = dailyL * factor;
      var dehTier = pickDehTier(ratedNeed);
      var actualPerDay = dehTier / factor;
      var runHoursD = 24 * dailyL / actualPerDay;
      badge = "제습 필요";
      title = "제습 모드 — 하루 약 " + fmt(dailyL, 1) + " L를 빼면 돼요";
      desc = fmt(areaM2, 1) + "㎡(" + fmt(pyeong, 1) + "평) · 천장 " + fmt(ceil, 1) + "m · 실내 " + trimNum(t) + "℃ 기준으로 현재 " + cur + "%에서 목표 " + target + "%까지 낮추는 데 하루 약 " + fmt(dailyL, 1) + " L의 제습이 필요합니다. " + dehTier + " L/일 제품(실내 " + trimNum(t) + "℃ 보정 ×" + factorTxt + ")이라면 " + (runHoursD >= 23.5 ? "하루 종일(24시간) 연속 가동" : "하루 약 " + fmt(runHoursD, 1) + "시간 가동") + "이 기준이에요.";
      m2 = dehTier + " L/일";
      m2sub = "제품 표기 기준(27℃·60%) · 보정 ×" + factorTxt;
      runTxt = runHoursD >= 23.5 ? "24시간 연속" : fmt(runHoursD, 1) + "시간";
      detail = "방 부피 " + fmt(vol, 1) + "㎥ · 절대습도 " + fmt(ahCur, 1) + " → " + fmt(ahTgt, 1) + " g/㎥ (차이 " + fmt(diff, 1) + " g/㎥) · 공기 교체 " + ach + "회/h · 여유율 1.2배 · 실내 " + trimNum(t) + "℃ · 1평=3.3058㎡ 가정 · 제습기 온도 보정 ×" + factorTxt + ".";
      tips = [
        { t: "문 닫고 목표 습도까지 연속 가동", b: "창문과 방 문을 닫은 상태에서 돌리고, 자동 습도 조절을 50~55%로 맞춰 그 아래로 내려가면 멈추게 하세요." },
        { t: "물통은 매일 비우고 필터는 2주에 한 번 물 세척", b: "물통을 비우지 않으면 냄새·세균이 생기기 쉬워요. 먼지 필터는 2주에 한 번 물로 씻어 완전히 말린 뒤 끼웁니다." },
        { t: "실내 빨래·젖은 타월은 치우고 온도는 20~22℃로", b: "습기 원인을 줄이면 제습기 가동시간도 줄어요. 요리·샤워 뒤에는 5~10분 환기하고, 침실 온도는 20~22℃로 유지하세요." }
      ];
      if (cur > 60) tips.unshift({ t: "현재 습도 " + cur + "% — 60% 이상은 과습 구간", b: "습도가 60%를 넘으면 곰팡이·집먼지진드기가 번식하기 쉬워요. 먼저 55% 아래로 낮추고, 창틀 물기는 아침에 바로 닦아 주세요." });
      result.setAttribute("data-level", "dehumid");
    }

    document.getElementById("szBadge").textContent = badge;
    document.getElementById("szVolume").textContent = fmt(vol, 0) + " ㎥";
    document.getElementById("szTitle").textContent = title;
    document.getElementById("szDesc").textContent = desc;
    document.getElementById("szM1").textContent = fmt(dailyL, 1) + " L/일";
    document.getElementById("szM2").textContent = m2;
    document.getElementById("szM2Sub").textContent = m2sub;
    document.getElementById("szM3").textContent = runTxt;
    document.getElementById("szM3Sub").textContent = m2 + " 기준";
    document.getElementById("szM4").textContent = fmt(diff, 1) + " g/㎥";
    document.getElementById("szM4Sub").textContent = cur + "% → " + target + "% · " + trimNum(t) + "℃";
    document.getElementById("szDetail").textContent = detail;
    document.getElementById("szTips").innerHTML = tips.map(function (tp) {
      return "<li><strong>" + esc(tp.t) + "</strong><p>" + esc(tp.b) + "</p></li>";
    }).join("");
    if (affHumid) affHumid.classList.toggle("is-relevant", mode === "humid");
    if (affDehumid) affDehumid.classList.toggle("is-relevant", mode === "dehumid");

    last = { mode: mode, badge: badge, dailyL: dailyL, m2: m2, runTxt: runTxt, areaM2: areaM2, pyeong: pyeong, ceil: ceil, t: t, cur: cur, target: target };
    result.hidden = false;
    if (scroll) {
      try { document.getElementById("szTitle").focus({ preventScroll: true }); } catch (e) {}
      result.scrollIntoView({ behavior: "smooth", block: "start" });
      try { if (typeof window.gtag === "function") window.gtag("event", "tool_calculate", { tool_name: "humidifier_dehumidifier_size", level: mode }); } catch (e) {}
    }
  }

  form.addEventListener("submit", function (e) { e.preventDefault(); compute(true); });
  document.getElementById("szReset").addEventListener("click", function () {
    form.reset();
    unit = "m2";
    areaUnit.textContent = "㎡";
    unitBtns.forEach(function (b) {
      var on = b.getAttribute("data-unit") === "m2";
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    hint.hidden = true; result.hidden = true; last = null;
    if (affHumid) affHumid.classList.remove("is-relevant");
    if (affDehumid) affDehumid.classList.remove("is-relevant");
    document.getElementById("szCard").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  document.getElementById("szCopy").addEventListener("click", function () {
    if (!last) return;
    var text = "방 크기별 가습기·제습기 용량 계산 결과\\n· " + last.badge + " — 하루 " + fmt(last.dailyL, 1) + " L 필요\\n· 권장 제품 표기 용량: " + last.m2 + "\\n· 하루 가동시간: " + last.runTxt + "\\n· 방 " + fmt(last.areaM2, 1) + "㎡(" + fmt(last.pyeong, 1) + "평) · 천장 " + fmt(last.ceil, 1) + "m · " + trimNum(last.t) + "℃ · " + last.cur + "% → " + last.target + "%\\n직접 계산해 보기: " + window.location.href.split("?")[0];
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { showToast("계산 결과를 복사했습니다."); }, function () { showToast("결과 복사가 막혀 있어요. 화면을 길게 눌러 복사해 주세요."); });
    } else {
      showToast("결과 복사가 막혀 있어요. 화면을 길게 눌러 복사해 주세요.");
    }
  });
})();
</script>
'''

    body = (body
            .replace("{{DISCLOSURE}}", esc(disclosure))
            .replace("{{HUMID_LINK}}", esc(humid_link))
            .replace("{{DEHUMID_LINK}}", esc(dehumid_link))
            .replace("{{PDF_LINE}}", pdf_download_line_html("../", "함께 받아 두면 좋은 겨울철 침실 셀프 체크리스트 PDF"))
            .replace("{{CONTACT_BRIDGE}}", contact_bridge_html("humidity_size", "../", inset=True))
            .replace("{{FAQ_HTML}}", tool_faq_html(faqs))
            .replace("{{RELATED_POSTS}}", related)
            .replace("{{CTA_BANNER}}", cta_banner_html("../", show_precheck=False))
            .replace("{{CTA_URL}}", esc(cta_url))
            .replace("{{CTA_LABEL}}", esc(cta_label))
            .replace("{{CTA_ASSURE}}", cta_assure_html())
            .replace("{{CTA_ACTIONS}}", cta_action_html("../")))

    description = (
        "방 크기별 가습기·제습기 용량 계산기. 방 면적(평·㎡)·천장 높이·실내 온도·현재와 목표 습도를 넣으면 "
        "하루 필요 가습·제습량(L/일), 권장 제품 용량(mL/h·L/일), 하루 가동시간을 계산합니다."
    )
    jsonld = tool_page_jsonld(
        page_url=SIZE_URL,
        name="방 크기별 가습기·제습기 용량 계산기",
        description=description,
        faqs=faqs,
        breadcrumb_name="방 크기별 가습기·제습기 용량 계산기",
    )
    html_doc = page_shell(
        title="방 크기별 가습기·제습기 용량 계산기 | " + SITE_TITLE,
        description=description,
        canonical=SIZE_URL,
        root="../",
        active="index.html#tools",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="방 크기별 가습기·제습기 용량 계산기">\n'
            '<link rel="stylesheet" href="../assets/tools.css">\n'
            + jsonld_script(jsonld)
        ),
        body_class="page-tool page-humidifier-size",
    )
    out_dir = ROOT / "humidifier-dehumidifier-size"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# 무료 미니 도구 6탄 — 베개 높이 찾기 (/pillow-height/)
# ---------------------------------------------------------------------------
PILLOW_FAQS = [
    {"q": "베개 높이는 어떤 기준으로 계산하나요?",
     "a": "주로 자는 자세에 따른 기본 범위(바로 누움 6~8cm, 뒤척임 8~10cm, 옆으로 누움 10~12cm)에 어깨 넓이(옆으로·뒤척임만 좁음 -1cm, 넓음 +1cm)와 매트리스 경도(푹신 -1cm, 단단 +1cm)를 더해 시작 높이 범위를 잡습니다. 자세별 상한(바로 누움 9cm, 뒤척임 12cm, 옆으로 15cm)과 최소 4cm로 제한해 극단적인 조합에서도 과도한 높이가 나오지 않게 했습니다. 연구마다 권장 높이 결론이 다르므로 절대적인 정답이 아닌 출발점으로만 써 주세요."},
    {"q": "높이는 베개가 눌린 높이인가요, 베개 자체 높이인가요?",
     "a": "머리를 올렸을 때 베개가 눌린 상태의 높이(손으로 눌렀을 때의 높이) 기준입니다. 상품에 적힌 베개 높이는 누르기 전 두께인 경우가 많아 실제로 누웠을 때보다 높게 느껴질 수 있습니다. 새 베개를 고를 때도 같은 기준으로 비교해 보세요."},
    {"q": "수건으로 높이를 어떻게 맞추나요?",
     "a": "큰 수건을 접어 1겹(약 1cm)으로 만들고, 베개 커버 안이나 베개 밑에 넣어 높이를 조절합니다. 1~2일차에는 시작 높이로 자 보고, 3~4일차에 높으면 1겹 빼고 낮으면 1겹 더합니다. 5~7일차에 같은 높이로 이틀 연속 편안하면 그 높이를 '내 베개 높이'로 확정하세요. 한 번에 1겹씩만 바꾸는 것이 중요합니다."},
    {"q": "부모님께 보내는 공유 링크에는 무엇이 담기나요?",
     "a": "선택한 자세·어깨 넓이·매트리스 경도 3개만 주소에 담겨, 받는 분이 링크를 열면 같은 결과 화면이 바로 보입니다. 받는 분 호칭은 카드 문구에만 쓰이고 저장·전송되지 않으며, 이름·연락처 같은 개인정보는 수집하지 않습니다."},
    {"q": "이 결과는 의학적 조언인가요?",
     "a": "아니요. 이 도구는 일반적인 참고 정보이며 의학적 조언·진단·치료를 대신하지 않습니다. 통증 완화나 치료를 목적으로 하지 않으며, 목·어깨 불편이 계속되면 의료진과 상담하시길 권합니다."},
    {"q": "입력한 내용은 저장되나요?",
     "a": "아니요. 모든 계산은 지금 보고 있는 브라우저 안에서만 이루어지며, 입력값과 결과는 어느 서버로도 전송·저장되지 않습니다."},
]


def build_pillow_height(posts):
    """베개 높이 찾기 (/pillow-height/index.html)."""
    cta_url = CTA.get("url", "") or "#"
    cta_label = CTA.get("button_label", "무료 방문 점검 신청하기 (30초)")
    faqs = PILLOW_FAQS
    by_slug = {p["slug"]: p for p in posts}
    picks = [by_slug[s] for s in (
        "back-knee-scoliosis-mattress-frame-combination",
        "center-support-slats-sagging-check-reinforce",
        "wood-vs-steel-vs-fabric-bed-frame-comparison",
    ) if s in by_slug][:3]
    related = "".join(post_card_html(p, "../") for p in picks)

    disclosure = CTA.get("affiliate_disclosure", "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.")
    pillow_link = CTA.get("coupang_cervical_pillow_url", "https://link.coupang.com/a/jLPBYeoNxc")

    body = '''<div class="tool-page">
<nav class="container tool-breadcrumb" aria-label="breadcrumb">
<ol class="breadcrumb"><li><a href="../index.html">홈</a></li><li><a href="../index.html#tools">도구</a></li><li aria-current="page">베개 높이 찾기</li></ol>
</nav>

<div class="container tool-disclosure-wrap"><p class="affiliate-disclosure">{{DISCLOSURE}}</p></div>

<section class="page-hero tool-hero">
<div class="container tool-hero-grid">
<div class="tool-hero-copy">
<span class="eyebrow">FREE TOOL · 도구 6탄</span>
<h1>베개 높이<br>찾기 (3문항)</h1>
<p class="lead">주로 자는 자세, 어깨 넓이, 매트리스 경도만 고르면 <strong>시작 높이 범위(cm)</strong>와 수건 1겹으로 1주 만에 맞추는 순서를 알려드려요. 부모님·가족께 보낼 <strong>요약 카드</strong>로 복사·공유할 수 있어요.</p>
<ul class="tool-facts"><li>3문항 · 약 20초</li><li>수건 1겹 ≈ 1cm</li><li>입력값은 브라우저 밖으로 나가지 않아요</li></ul>
<a class="btn btn-gold" href="#phCard">바로 찾기 ↓</a>
</div>
<div class="tool-hero-art">
<svg viewBox="0 0 360 280" role="img" aria-label="베개와 높이 눈금, 눌린 높이 범위를 표현한 일러스트">
<title>베개 높이 찾기 일러스트</title>
<rect x="0" y="0" width="360" height="280" rx="24" fill="var(--surface)" stroke="var(--line)"/>
<rect x="34" y="170" width="292" height="16" rx="8" fill="var(--ig-blue-soft)" stroke="var(--ig-blue)" stroke-width="2"/>
<text x="180" y="200" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--ink-3)">매트리스 윗면</text>
<path d="M70 170c8-36 34-52 110-52s102 16 110 52z" fill="var(--ig-accent-soft)" stroke="var(--ig-accent)" stroke-width="2.5"/>
<text x="180" y="146" text-anchor="middle" font-size="13" font-weight="900" fill="var(--ig-accent)">베개 (눌린 높이)</text>
<line x1="318" y1="118" x2="318" y2="170" stroke="var(--warm)" stroke-width="3"/>
<line x1="310" y1="118" x2="326" y2="118" stroke="var(--warm)" stroke-width="3"/>
<line x1="310" y1="170" x2="326" y2="170" stroke="var(--warm)" stroke-width="3"/>
<text x="318" y="108" text-anchor="middle" font-size="12" font-weight="900" fill="var(--warm)">6~12cm</text>
<rect x="34" y="224" width="140" height="34" rx="10" fill="var(--ig-blue-soft)"/>
<text x="104" y="245" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--ig-blue)">바로 누움 6~8cm</text>
<rect x="186" y="224" width="140" height="34" rx="10" fill="var(--ig-accent-soft)"/>
<text x="256" y="245" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--ig-accent)">옆으로 10~12cm</text>
</svg>
</div>
</div>
</section>

<section class="tool-section" id="calc">
<div class="container container--narrow">

<p class="ph-disclaimer" id="phTopDisclaimer"><strong>의학적 조언이 아닌 일반 참고 정보입니다.</strong> 연구마다 권장 높이 결론이 다르고 사람·베개·매트리스마다 달라요. 통증 완화·치료를 목적으로 하지 않습니다.</p>

<div class="tool-card" id="phCard">
<div class="tool-card-top"><h2>3문항으로 시작 높이 찾기</h2><span>PILLOW HEIGHT · 20초</span></div>
<form id="phForm" novalidate>
<fieldset class="rc-q" data-q="0" id="phQ0">
<legend><span class="rc-no">Q1</span>주로 자는 자세는?</legend>
<p class="ph-help">잠들 때와 아침에 깨어났을 때 가장 많은 자세를 고르세요.</p>
<div class="rc-options">
<label class="rc-option" for="phPosBack"><input type="radio" id="phPosBack" name="phPos" value="back"><span class="rc-mark" aria-hidden="true"></span><span>바로 누움 — 등 대고</span></label>
<label class="rc-option" for="phPosSide"><input type="radio" id="phPosSide" name="phPos" value="side"><span class="rc-mark" aria-hidden="true"></span><span>옆으로 누움</span></label>
<label class="rc-option" for="phPosCombo"><input type="radio" id="phPosCombo" name="phPos" value="combo"><span class="rc-mark" aria-hidden="true"></span><span>뒤척임이 많음 — 두 자세가 섞여요</span></label>
</div>
</fieldset>
<fieldset class="rc-q" data-q="1" id="phQ1">
<legend><span class="rc-no">Q2</span>어깨 넓이는?</legend>
<p class="ph-help">옆으로 누웠을 때 머리와 매트리스 사이 빈틈을 가늠하는 항목이에요. 잘 모르겠으면 '보통'을 고르세요.</p>
<div class="rc-options">
<label class="rc-option" for="phShNarrow"><input type="radio" id="phShNarrow" name="phSh" value="narrow"><span class="rc-mark" aria-hidden="true"></span><span>좁음</span></label>
<label class="rc-option is-selected" for="phShMid"><input type="radio" id="phShMid" name="phSh" value="mid" checked><span class="rc-mark" aria-hidden="true"></span><span>보통</span></label>
<label class="rc-option" for="phShWide"><input type="radio" id="phShWide" name="phSh" value="wide"><span class="rc-mark" aria-hidden="true"></span><span>넓음</span></label>
</div>
</fieldset>
<fieldset class="rc-q" data-q="2" id="phQ2">
<legend><span class="rc-no">Q3</span>매트리스는 어느 쪽인가요?</legend>
<p class="ph-help">손으로 눌렀을 때 푹 들어가면 '푹신', 거의 안 들어가면 '단단'이에요.</p>
<div class="rc-options">
<label class="rc-option" for="phMatSoft"><input type="radio" id="phMatSoft" name="phMat" value="soft"><span class="rc-mark" aria-hidden="true"></span><span>푹신한 편</span></label>
<label class="rc-option is-selected" for="phMatMid"><input type="radio" id="phMatMid" name="phMat" value="mid" checked><span class="rc-mark" aria-hidden="true"></span><span>보통</span></label>
<label class="rc-option" for="phMatFirm"><input type="radio" id="phMatFirm" name="phMat" value="firm"><span class="rc-mark" aria-hidden="true"></span><span>단단한 편</span></label>
</div>
</fieldset>
<div class="rc-actions"><button type="submit" class="btn btn-primary" id="phCalcBtn">시작 높이 찾기</button><button type="button" class="btn btn-ghost btn-sm" id="phReset">초기화</button></div>
</form>
<p class="rc-hint" id="phHint" hidden></p>
<p class="tool-note">※ 입력값은 서버로 전송·저장되지 않고 지금 보는 브라우저에서만 계산됩니다. 결과는 머리를 올렸을 때 베개가 눌린 상태의 높이 기준이며, 일반적인 참고 정보입니다.</p>
</div>

<div class="tool-result" id="phResult" hidden aria-live="polite" data-level="pillow">
<span class="eyebrow">찾은 시작 높이</span>
<div class="tool-result-badge-row"><span class="tool-badge" id="phBadge">시작 높이</span><span class="tool-score">추천 높이 <strong id="phRange">7~9cm</strong></span></div>
<h2 id="phTitle" tabindex="-1">결과</h2>
<p id="phDesc"></p>
<p class="ph-disclaimer ph-disclaimer--result"><strong>의학적 조언이 아닌 일반 참고 정보입니다.</strong> 통증 완화·치료를 목적으로 하지 않으며, 연구마다 권장 높이 결론이 다릅니다.</p>
<div class="hc-metrics">
<div class="hc-metric"><span>시작 높이 (눌린 높이)</span><strong id="phM1">7~9cm</strong><small>머리를 올렸을 때 베개가 눌린 높이</small></div>
<div class="hc-metric"><span>수건 1겹</span><strong id="phM2">약 1cm</strong><small>한 번에 1겹씩만 더하고 빼요</small></div>
<div class="hc-metric"><span>조절 기간</span><strong id="phM3">1주</strong><small>1~2일 시작 → 5~7일 확정</small></div>
<div class="hc-metric"><span>이번 보정</span><strong id="phM4">±0cm</strong><small id="phM4Sub">어깨 보통 · 매트리스 보통</small></div>
</div>
<p class="hc-detail" id="phDetail"></p>
<h3 class="tool-sub">수건 1겹으로 1주 만에 맞추는 순서</h3>
<ol class="tool-tips">
<li><strong>1~2일차 — 시작 높이로 자고 아침 느낌 적어 두기</strong><p>지금 베개 높이와 시작 높이가 다르면 수건을 접어 베개 밑이나 커버 안에 넣어 맞춰 보세요. 수건 1겹은 약 1cm입니다.</p></li>
<li><strong>3~4일차 — 높거나 낮으면 수건 1겹만 더하기·빼기</strong><p>턱이 가슴 쪽으로 당겨지면 1겹 빼고, 턱이 위로 들리면 1겹 더합니다. 한 번에 1겹씩만 바꾸세요.</p></li>
<li><strong>5~6일차 — 같은 높이로 이틀 더 자 보기</strong><p>느낌이 확실해질 때까지 같은 높이를 유지합니다. 베개 솜이 눌려 낮아지면 수건 1겹으로 보정하세요.</p></li>
<li><strong>7일차 — 이틀 연속 편안한 높이를 '내 베개 높이'로 확정</strong><p>확정한 높이는 머리를 올렸을 때 눌린 높이(cm)로 적어 두고, 새 베개를 고를 때 같은 기준으로 비교하세요.</p></li>
</ol>
<h3 class="tool-sub">아침에 느끼는 높음·낮음 신호</h3>
<div class="ph-signals">
<div class="ph-signal ph-signal--hi"><strong>높을 때</strong><p>턱이 가슴 쪽으로 당겨지고 목이 앞으로 꺾인 느낌 · 베개가 머리를 밀어 올리는 느낌</p></div>
<div class="ph-signal ph-signal--lo"><strong>낮을 때</strong><p>턱이 위로 들리고 목 뒤가 빈 느낌 · 머리가 뒤로 젖혀지는 느낌</p></div>
<div class="ph-signal ph-signal--ok"><strong>잘 맞을 때</strong><p>이마·턱·가슴이 대략 한 줄 · 아침에 목·어깨가 개운한 느낌</p></div>
</div>

<div class="gift-card" id="phGift" aria-label="부모님·가족 선물용 요약 카드">
<div class="gift-card-head"><span class="eyebrow">GIFT CARD · 선물용 요약 카드</span><h3>부모님·가족께 보낼 베개 높이 카드</h3></div>
<div class="gift-card-field"><label for="phTo">받는 분 호칭 (선택)</label><input id="phTo" type="text" maxlength="12" placeholder="예: 엄마, 아빠, 남편" autocomplete="off"><span class="ph-help">비워 두면 '부모님·가족'으로 적혀요. 이름·연락처는 저장하지 않아요.</span></div>
<div class="gift-card-body" id="phGiftBody" aria-live="polite"></div>
<div class="tool-result-actions">
<button type="button" class="btn btn-primary btn-sm" id="phCopyCard">요약 카드 복사</button>
<button type="button" class="btn btn-ghost btn-sm" id="phCopyLink">공유 링크 복사</button>
<button type="button" class="btn btn-ghost btn-sm" id="phShare" hidden>공유하기</button>
<button type="button" class="btn btn-gold btn-sm btn-card-share" id="phShareCard">진단 카드 이미지로 저장·공유</button>
</div>
<p class="tool-note">‘진단 카드 이미지로 저장·공유’를 누르면 지금 결과를 1080×1080 정사각형 카드 PNG 1장으로 만들어 저장하거나 공유해요.</p>
<p class="tool-note">공유 링크에는 고른 답 3개만 주소에 담겨, 받는 분이 링크를 열면 같은 결과가 바로 보여요.</p>
</div>

<div class="tool-result-actions">
<a class="btn btn-ghost btn-sm" href="../movein-bed-checklist/index.html">이사·입주 침대 체크리스트 →</a>
<a class="btn btn-ghost btn-sm" href="../replace-check/index.html">매트리스·프레임 교체 시기 체크 →</a>
</div>
</div>

<p class="tool-checkline">우리 집 침대·침실 수치를 직접 측정·점검받고 싶다면 → <a href="{{CTA_URL}}" target="_blank" rel="noopener">무료 방문 점검 신청</a></p>

<aside class="affiliate-box" aria-label="함께 확인하면 좋은 생활 소품">
<p class="affiliate-box-title">높이를 정했다면, 같은 기준으로 비교해 볼 수 있는 제품</p>
<ul class="affiliate-list">
<li><a href="{{PILLOW_LINK}}" target="_blank" rel="noopener sponsored">경추 베개</a><span>높이 조절형·경추 지지형 등 형태별로 머리를 올렸을 때 눌린 높이를 확인해 보세요.</span></li>
</ul>
<p class="affiliate-box-note">위 링크는 쿠팡 파트너스 제휴 링크입니다. 링크를 통한 활동에 따라 일정액의 수수료를 제공받습니다. 제품의 높이·재질·사용법은 상품 페이지에서 확인해 주세요.</p>
</aside>

<div class="tool-result tool-result--cta" aria-label="무료 수면·공간 정밀진단 안내">
<div>
<span class="cta-eyebrow">무료 수면·공간 정밀진단</span>
<h3>베개를 바꿔도 아침이 뻐근하면, 침대와 침실 환경을 함께 확인해 보세요</h3>
<p>무료 방문 점검을 신청하기 전에 가장 많이 궁금해하시는 두 가지를 먼저 안내해 드립니다.</p>
{{CTA_ASSURE}}
</div>
{{CTA_ACTIONS}}
</div>

<div class="tool-guide">
<h2>이렇게 고릅니다</h2>
<div class="tool-formula">
<p><strong>1) 기본 범위(눌린 높이 기준):</strong> <code>바로 누움 6~8cm · 뒤척임 8~10cm · 옆으로 누움 10~12cm</code> — 수면 자세에 따라 머리와 매트리스 사이 빈틈이 달라지는 만큼 기본 폭을 달리 잡습니다.</p>
<p><strong>2) 어깨 넓이 보정:</strong> <code>옆으로·뒤척임: 좁음 -1cm · 보통 0 · 넓음 +1cm</code> — 바로 누울 때는 어깨 폭이 높이에 거의 영향을 주지 않아 보정하지 않습니다.</p>
<p><strong>3) 매트리스 경도 보정:</strong> <code>푹신 -1cm · 보통 0 · 단단 +1cm</code> — 단단한 매트리스는 어깨가 덜 가라앉아 빈틈이 조금 커집니다.</p>
<p><strong>4) 안전 범위:</strong> 자세별 상한(바로 누움 9cm · 뒤척임 12cm · 옆으로 15cm)과 최소 4cm로 제한해 극단적인 조합에서도 과도한 높이가 나오지 않게 했습니다.</p>
<p>※ 연구마다 권장 높이 결론이 다르고 사람·베개·매트리스마다 다릅니다. 이 결과는 절대적인 정답이 아닌 '조절을 시작할 출발점'으로만 써 주세요. 의학적 조언이 아닌 일반 참고 정보입니다.</p>
</div>
<div class="tool-guide-grid" style="margin-top:14px">
<a class="tool-guide-card" href="../replace-check/index.html"><strong>매트리스·프레임 교체 시기 1분 체크</strong><span>베개를 바꿔도 아침이 뻐근하다면 매트리스·프레임 상태를 먼저 점검해 보세요.</span></a>
<a class="tool-guide-card" href="../movein-bed-checklist/index.html"><strong>이사·입주 D-day 침대 체크리스트</strong><span>새 침대를 들이고 첫 2주 동안 환기·습도·수평을 챙기는 체크리스트입니다.</span></a>
<a class="tool-guide-card" href="../humidity-calc/index.html"><strong>겨울 침실 적정 습도·환기 계산기</strong><span>실내·바깥 온도와 창 결로 여부로 목표 습도와 하루 환기 횟수를 계산해 보세요.</span></a>
</div>
</div>

{{PDF_LINE}}

<div class="tool-faq">
<h2>자주 묻는 질문</h2>
{{FAQ_HTML}}
</div>

<div class="tool-cta-wrap">{{CTA_BANNER}}</div>

<div class="tool-related">
<h2>함께 읽으면 좋은 인사이트</h2>
<div class="card-grid">{{RELATED_POSTS}}</div>
</div>

</div>
</section>
</div>

<script src="../assets/share-card.js"></script>
<script>
(function () {
  "use strict";
  var form = document.getElementById("phForm");
  var result = document.getElementById("phResult");
  if (!form || !result) return;
  var hint = document.getElementById("phHint");
  var toInput = document.getElementById("phTo");
  var shareBtn = document.getElementById("phShare");
  var last = null;

  var POS = {
    back: { label: "바로 누움", lo: 6, hi: 8, cap: 9,
      desc: "바로 누우면 턱이 가슴 쪽으로 당겨지지 않고 목 뒤가 자연스럽게 받쳐지는 높이가 출발점이에요." },
    side: { label: "옆으로 누움", lo: 10, hi: 12, cap: 15,
      desc: "옆으로 누우면 어깨 높이만큼 머리와 매트리스 사이에 빈틈이 생겨요. 그 빈틈을 채워 주는 높이가 출발점이에요." },
    combo: { label: "뒤척임이 많음", lo: 8, hi: 10, cap: 12,
      desc: "뒤척임이 많으면 바로 누움과 옆으로 누움의 중간 높이가 무난해요. 두 자세 모두 편해야 하니까요." }
  };
  var SH = { narrow: { label: "좁음", d: -1 }, mid: { label: "보통", d: 0 }, wide: { label: "넓음", d: 1 } };
  var MAT = { soft: { label: "푹신한 편", d: -1 }, mid: { label: "보통", d: 0 }, firm: { label: "단단한 편", d: 1 } };

  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
  function showToast(msg) {
    var t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg; t.classList.add("is-visible");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(function () { t.classList.remove("is-visible"); }, 2200);
  }
  function radioVal(name) {
    var els = form.elements[name];
    if (!els) return "";
    if (els.length === undefined) return els.checked ? els.value : "";
    for (var k = 0; k < els.length; k++) { if (els[k].checked) return els[k].value; }
    return "";
  }
  function setRadio(name, value) {
    var els = form.elements[name];
    if (!els) return;
    if (els.length === undefined) { els.checked = (els.value === value); return; }
    for (var k = 0; k < els.length; k++) { els[k].checked = (els[k].value === value); }
  }
  function syncSelected() {
    var groups = ["phPos", "phSh", "phMat"];
    for (var g = 0; g < groups.length; g++) {
      var els = form.elements[groups[g]];
      if (!els) continue;
      if (els.length === undefined) continue;
      for (var k = 0; k < els.length; k++) {
        var label = els[k].closest ? els[k].closest(".rc-option") : null;
        if (label) label.classList.toggle("is-selected", !!els[k].checked);
      }
    }
  }
  function fmtSign(d) { return (d > 0 ? "+" : (d < 0 ? "-" : "±")) + Math.abs(d) + "cm"; }
  function legacyCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "0";
    ta.style.left = "0";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }
  function copyText(text, okMsg) {
    var fail = function () { showToast("복사가 막혀 있어요. 화면을 길게 눌러 복사해 주세요."); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { showToast(okMsg); }, function () {
        if (legacyCopy(text)) { showToast(okMsg); } else { fail(); }
      });
    } else {
      if (legacyCopy(text)) { showToast(okMsg); } else { fail(); }
    }
  }
  function shareUrlOf(posKey, shKey, matKey) {
    var base = String(window.location.href).split("#")[0].split("?")[0];
    return base + "?p=" + encodeURIComponent(posKey) + "&s=" + encodeURIComponent(shKey) + "&m=" + encodeURIComponent(matKey);
  }
  function recipient() {
    var v = toInput && toInput.value ? toInput.value.replace(/\\s+/g, " ").trim() : "";
    if (v.length > 12) v = v.slice(0, 12);
    return v;
  }
  function renderGift() {
    if (!last) return;
    var to = recipient();
    var head = to ? (to + "께 드리는 베개 높이 카드") : "부모님·가족께 드리는 베개 높이 카드";
    var body = document.getElementById("phGiftBody");
    if (!body) return;
    body.innerHTML = '<p class="gift-card-title">' + esc(head) + '</p>' +
      '<dl class="gift-card-list">' +
      '<div><dt>자는 자세</dt><dd>' + esc(last.posLabel) + '</dd></div>' +
      '<div><dt>어깨 넓이</dt><dd>' + esc(last.shLabel) + '</dd></div>' +
      '<div><dt>매트리스 경도</dt><dd>' + esc(last.matLabel) + '</dd></div>' +
      '<div class="is-key"><dt>시작 높이</dt><dd>' + esc(last.rangeTxt) + '</dd></div>' +
      '<div><dt>맞추는 법</dt><dd>수건 1겹(약 1cm)씩 1주에 걸쳐 조절</dd></div>' +
      '</dl>' +
      '<p class="gift-card-foot">머리를 올렸을 때 눌린 높이 기준 · 의학적 조언이 아닌 일반 참고 정보입니다 · sleepspacelab.kr/pillow-height</p>';
  }
  function cardText() {
    if (!last) return "";
    var to = recipient();
    var lines = [];
    lines.push(to ? "[" + to + "께 — 베개 높이 추천 카드]" : "[베개 높이 추천 카드]");
    lines.push("· 자는 자세: " + last.posLabel);
    lines.push("· 어깨 넓이: " + last.shLabel);
    lines.push("· 매트리스 경도: " + last.matLabel);
    lines.push("· 시작 높이: " + last.rangeTxt + " (머리를 올렸을 때 눌린 높이)");
    lines.push("· 맞추는 법: 수건 1겹(약 1cm)씩 1주에 걸쳐 조절");
    lines.push("· 의학적 조언이 아닌 일반 참고 정보입니다.");
    lines.push("같은 결과 보기: " + last.shareUrl);
    return lines.join("\\n");
  }

  function compute(scroll) {
    var posKey = radioVal("phPos");
    var shKey = radioVal("phSh");
    var matKey = radioVal("phMat");
    var q0 = document.getElementById("phQ0");
    if (!POS[posKey]) {
      if (hint) { hint.hidden = false; hint.textContent = "Q1. 주로 자는 자세를 먼저 하나 골라 주세요."; }
      if (q0) q0.classList.add("is-missing");
      return;
    }
    if (hint) hint.hidden = true;
    if (q0) q0.classList.remove("is-missing");
    var shKey2 = SH[shKey] ? shKey : "mid";
    var matKey2 = MAT[matKey] ? matKey : "mid";
    var p = POS[posKey], s = SH[shKey2], m = MAT[matKey2];
    var shoulderD = (posKey === "back") ? 0 : s.d;
    var adj = shoulderD + m.d;
    var lo = p.lo + adj, hi = p.hi + adj;
    if (hi > p.cap) hi = p.cap;
    if (lo > hi) lo = hi;
    if (lo < 4) lo = 4;
    if (hi > 15) hi = 15;
    if (hi < lo + 1) hi = Math.min(15, lo + 1);
    if (lo > hi) lo = hi;
    var rangeTxt = lo + "~" + hi + "cm";
    var adjTxt = (posKey === "back" ? "어깨 보정 없음" : "어깨 " + s.label + " " + fmtSign(s.d)) + " · 매트리스 " + m.label + " " + fmtSign(m.d);
    var title = p.label + " · 어깨 " + s.label + " · 매트리스 " + m.label + " → 시작 높이 " + rangeTxt;
    var desc = p.desc + " 어깨 " + s.label + ", 매트리스 " + m.label + " 기준으로 시작 높이는 " + rangeTxt + "예요. 머리를 올렸을 때 베개가 눌린 높이 기준입니다.";
    var detail = "기본 " + p.lo + "~" + p.hi + "cm(" + p.label + ")" +
      (posKey === "back" ? " · 어깨 보정 없음(바로 누움)" : " + 어깨 " + s.label + " " + fmtSign(s.d)) +
      " + 매트리스 " + m.label + " " + fmtSign(m.d) + " = " + rangeTxt +
      " · 자세별 상한 " + p.cap + "cm 이내 · 최소 4cm · 머리를 올렸을 때 눌린 높이 기준.";

    document.getElementById("phRange").textContent = rangeTxt;
    document.getElementById("phTitle").textContent = title;
    document.getElementById("phDesc").textContent = desc;
    document.getElementById("phM1").textContent = rangeTxt;
    document.getElementById("phM2").textContent = "약 1cm";
    document.getElementById("phM3").textContent = "1주";
    document.getElementById("phM4").textContent = fmtSign(adj);
    document.getElementById("phM4Sub").textContent = adjTxt;
    document.getElementById("phDetail").textContent = detail;

    last = {
      posKey: posKey, shKey: shKey2, matKey: matKey2,
      posLabel: p.label, shLabel: s.label, matLabel: m.label,
      rangeTxt: rangeTxt, adj: adj, adjTxt: adjTxt,
      shareUrl: shareUrlOf(posKey, shKey2, matKey2)
    };
    renderGift();
    if (shareBtn) { try { shareBtn.hidden = !(navigator.share); } catch (e) { shareBtn.hidden = true; } }
    result.hidden = false;
    if (scroll) {
      try { document.getElementById("phTitle").focus({ preventScroll: true }); } catch (e) {}
      result.scrollIntoView({ behavior: "smooth", block: "start" });
      try { if (typeof window.gtag === "function") window.gtag("event", "tool_calculate", { tool_name: "pillow_height", level: posKey }); } catch (e) {}
    }
  }

  form.addEventListener("change", function (e) {
    var input = e.target;
    if (!input || !input.matches || !input.matches("input[type=radio]")) return;
    syncSelected();
    if (radioVal("phPos")) compute(false);
  });
  form.addEventListener("submit", function (e) { e.preventDefault(); compute(true); });
  if (toInput) toInput.addEventListener("input", function () { renderGift(); });
  document.getElementById("phReset").addEventListener("click", function () {
    form.reset();
    syncSelected();
    if (hint) hint.hidden = true;
    var q0 = document.getElementById("phQ0");
    if (q0) q0.classList.remove("is-missing");
    result.hidden = true; last = null;
    var card = document.getElementById("phCard");
    if (card) card.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  document.getElementById("phCopyCard").addEventListener("click", function () {
    if (!last) return;
    copyText(cardText(), "요약 카드를 복사했습니다.");
    try { if (typeof window.gtag === "function") window.gtag("event", "tool_copy", { tool_name: "pillow_height", kind: "card" }); } catch (e) {}
  });
  document.getElementById("phCopyLink").addEventListener("click", function () {
    if (!last) return;
    copyText(last.shareUrl, "공유 링크를 복사했습니다.");
    try { if (typeof window.gtag === "function") window.gtag("event", "tool_copy", { tool_name: "pillow_height", kind: "link" }); } catch (e) {}
  });
  if (shareBtn) {
    shareBtn.addEventListener("click", function () {
      if (!last || !navigator.share) return;
      try {
        navigator.share({ title: "베개 높이 추천 카드", text: cardText(), url: last.shareUrl });
      } catch (e) {}
    });
  }
  var phShareCardBtn = document.getElementById("phShareCard");
  if (phShareCardBtn) {
    phShareCardBtn.addEventListener("click", function () {
      if (!last) return;
      if (!window.ShareCard || typeof window.ShareCard.share !== "function") { showToast("카드 기능을 불러오지 못했어요. 잠시 후 다시 시도해 주세요."); return; }
      try {
        window.ShareCard.share("pillow", { position: last.posKey, shoulder: last.shKey, mattress: last.matKey, range: last.rangeTxt }, { lang: "ko" }).then(function (res) {
          try { if (typeof window.gtag === "function") window.gtag("event", "tool_share_card", { tool_name: "pillow_height", method: (res && res.method) || "unknown" }); } catch (e) {}
        }, function () { showToast("카드 저장·공유를 열지 못했어요. 잠시 후 다시 시도해 주세요."); });
      } catch (e) { showToast("카드 저장·공유를 열지 못했어요. 잠시 후 다시 시도해 주세요."); }
    });
  }

  try {
    var q = String(window.location.search || "").replace(/^\\?/, "").split("&");
    var kv = {};
    for (var i = 0; i < q.length; i++) {
      var parts = q[i].split("=");
      if (parts[0]) kv[decodeURIComponent(parts[0])] = decodeURIComponent(parts[1] || "");
    }
    if (POS[kv.p]) {
      setRadio("phPos", kv.p);
      if (SH[kv.s]) setRadio("phSh", kv.s);
      if (MAT[kv.m]) setRadio("phMat", kv.m);
      syncSelected();
      compute(false);
    }
  } catch (e) {}
})();
</script>
'''

    body = (body
            .replace("{{DISCLOSURE}}", esc(disclosure))
            .replace("{{PILLOW_LINK}}", esc(pillow_link))
            .replace("{{PDF_LINE}}", pdf_download_line_html("../", "함께 받아 두면 좋은 겨울철 침실 셀프 체크리스트 PDF"))
            .replace("{{FAQ_HTML}}", tool_faq_html(faqs))
            .replace("{{RELATED_POSTS}}", related)
            .replace("{{CTA_BANNER}}", cta_banner_html("../", show_precheck=False))
            .replace("{{CTA_URL}}", esc(cta_url))
            .replace("{{CTA_LABEL}}", esc(cta_label))
            .replace("{{CTA_ASSURE}}", cta_assure_html())
            .replace("{{CTA_ACTIONS}}", cta_action_html("../")))

    description = (
        "베개 높이 찾기 3문항 도구. 주로 자는 자세(바로·옆으로·뒤척임), 어깨 넓이, 매트리스 경도만 고르면 "
        "머리를 올렸을 때 눌린 시작 높이 범위(cm)와 수건 1겹 1주 조절법, 부모님·가족 선물용 요약 카드(복사·공유 링크)를 알려줍니다."
    )
    jsonld = tool_page_jsonld(
        page_url=PILLOW_URL,
        name="베개 높이 찾기 (3문항)",
        description=description,
        faqs=faqs,
        breadcrumb_name="베개 높이 찾기",
    )
    html_doc = page_shell(
        title="베개 높이 찾기 — 자세·어깨 넓이·매트리스 경도 3문항 | " + SITE_TITLE,
        description=description,
        canonical=PILLOW_URL,
        root="../",
        active="index.html#tools",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="베개 높이 찾기 (3문항)">\n'
            '<link rel="stylesheet" href="../assets/tools.css">\n'
            + jsonld_script(jsonld)
        ),
        body_class="page-tool page-pillow-height",
    )
    out_dir = ROOT / "pillow-height"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# 무료 미니 도구 7탄 — 결로 방지용품 재단표 계산기 (/condensation-kit/)
# ---------------------------------------------------------------------------
KIT_FAQS = [
    {"q": "창 크기는 어떻게 추정하나요?",
     "a": "창문 유형별 기준 크기(작은방 5평 150×150cm, 거실 10평 300×200cm, 베란다 4평 250×210cm)에 방 평수의 제곱근 비율(위아래 0.85~1.2배로 제한)을 곱해 10cm 단위로 반올림합니다. 실측 가로·세로(cm)를 입력하면 추정 대신 그 값을 그대로 씁니다."},
    {"q": "뽁뽁이(단열시트) 장 수는 어떻게 계산하나요?",
     "a": "1장 100×180cm 기준으로 가로 100 방향과 회전(가로 180) 방향 중 장 수가 적은 쪽을 고릅니다. 창을 조각 수만큼 균등한 폭으로 나눠 재단합니다. 예를 들어 150×150cm 창은 75×150cm 2조각(2장), 300×200cm 창은 시트를 눕혀 150×100cm 4조각(4장)이 됩니다. 실제로는 창틀 안쪽에 맞춰 1~2cm 크게 재단하면 붙이기 쉽습니다."},
    {"q": "결로 방지 시트 롤 수는 어떻게 계산하나요?",
     "a": "1롤(100cm×2m)을 폭 10cm 띠로 재단하면 2m 띠 10장이 나옵니다. 창 아래 가로 길이에 양쪽 코너 10cm씩을 더한 길이를 2m 띠로 나눠 창당 필요한 띠 장수를 구하고, 전체 띠 장수를 10으로 나눠 롤 수를 올림합니다. 제품 규격이 다르면 상품 페이지의 규격으로 다시 계산해 주세요."},
    {"q": "문풍지는 얼마나 필요한가요?",
     "a": "창 둘레 2×(가로+세로)에 창 개수를 곱하고 여유 10%를 더한 길이입니다. 문풍지는 창틀 틈새에 붙이는 용도라 창틀 둘레를 줄자로 재서 같은 방식으로 계산하면 더 정확합니다."},
    {"q": "같은 평수인데 왜 창 크기가 다르다고 하나요?",
     "a": "같은 평형이라도 창틀(샤시) 구조·벽 두께·리모델링 이력에 따라 창 크기가 20~30% 차이 날 수 있습니다. 이 계산기는 표준 가정 추정치이므로 주문 전 줄자로 실측해 가로·세로를 입력해 주세요."},
    {"q": "뽁뽁이와 결로 방지 시트는 어떻게 다른가요?",
     "a": "뽁뽁이(기포 단열시트)는 창 유리 전체에 붙여 찬 공기가 닿는 면을 줄이는 용도이고, 결로 방지 시트(물 흡수 시트지)는 창 아래·창틀에 붙여 맺힌 물기를 흡수하는 용도입니다. 열선반사유리·진공·그물 유리 등 특수한 유리에는 붙이지 말고, 제품별 사용법은 상품 안내를 확인해 주세요."},
    {"q": "입력한 값은 저장되거나 전송되나요?",
     "a": "아니요. 모든 계산은 지금 보고 있는 브라우저 안에서만 이루어지며, 입력값과 결과는 어느 서버로도 전송·저장되지 않습니다. '조건 링크 복사'를 누르면 선택한 조건만 주소에 담겨, 그 링크를 연 사람이 같은 재단표를 바로 볼 수 있습니다."},
]


def build_condensation_kit(posts):
    """결로 방지용품 재단표 계산기 (/condensation-kit/index.html)."""
    cta_url = CTA.get("url", "") or "#"
    cta_label = CTA.get("button_label", "무료 방문 점검 신청하기 (30초)")
    faqs = KIT_FAQS
    by_slug = {p["slug"]: p for p in posts}
    picks = [by_slug[s] for s in (
        "hoeryong-parkview-january-movein-condensation-checklist",
        "uijeongbu-apartment-winter-condensation",
        "winter-heating-dry-bedroom-humidity-40-50",
    ) if s in by_slug][:3]
    related = "".join(post_card_html(p, "../") for p in picks)

    disclosure = CTA.get("affiliate_disclosure", "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.")
    sheet_link = CTA.get("coupang_condensation_sheet_url", "https://link.coupang.com/a/jLPPAbaxeC")
    hygro_link = CTA.get("coupang_hygrometer_url", "https://link.coupang.com/a/jO37vIyPsa")

    body = '''<div class="tool-page">
<nav class="container tool-breadcrumb" aria-label="breadcrumb">
<ol class="breadcrumb"><li><a href="../index.html">홈</a></li><li><a href="../index.html#tools">도구</a></li><li aria-current="page">결로 방지용품 재단표 계산기</li></ol>
</nav>

<div class="container tool-disclosure-wrap"><p class="affiliate-disclosure">{{DISCLOSURE}}</p></div>

<section class="page-hero tool-hero">
<div class="container tool-hero-grid">
<div class="tool-hero-copy">
<span class="eyebrow">FREE TOOL · 계산기 7탄</span>
<h1>결로 방지용품<br>재단표 계산기</h1>
<p class="lead">방 평수, 창문 유형(작은방·거실·베란다), 창 개수만 고르면 <strong>창문별 예상 가로×세로</strong>와 뽁뽁이·결로 방지 시트·문풍지의 <strong>롤 수 재단표</strong>, <strong>세트 체크리스트</strong>를 바로 만들어 드려요.</p>
<ul class="tool-facts"><li>3가지만 선택 · 약 15초</li><li>실측값 선택 입력</li><li>입력값은 브라우저 밖으로 나가지 않아요</li></ul>
<a class="btn btn-gold" href="#ckCard">재단표 만들기 ↓</a>
</div>
<div class="tool-hero-art">
<svg viewBox="0 0 360 280" role="img" aria-label="창문 격자와 단열 시트 재단, 롤을 표현한 일러스트">
<title>결로 방지용품 재단표 계산기 일러스트</title>
<rect x="0" y="0" width="360" height="280" rx="24" fill="var(--surface)" stroke="var(--line)"/>
<rect x="30" y="34" width="186" height="168" rx="10" fill="var(--ig-blue-soft)" stroke="var(--ig-blue)" stroke-width="2.5"/>
<line x1="92" y1="34" x2="92" y2="202" stroke="var(--ig-blue)" stroke-width="1.5" opacity=".55"/>
<line x1="154" y1="34" x2="154" y2="202" stroke="var(--ig-blue)" stroke-width="1.5" opacity=".55"/>
<line x1="30" y1="118" x2="216" y2="118" stroke="var(--ig-blue)" stroke-width="1.5" opacity=".55"/>
<text x="123" y="108" text-anchor="middle" font-size="12" font-weight="900" fill="var(--ig-blue)">150 × 150cm</text>
<text x="123" y="142" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--ink-3)">조각 75×150cm × 2장</text>
<rect x="238" y="34" width="92" height="168" rx="14" fill="var(--ig-accent-soft)" stroke="var(--ig-accent)" stroke-width="2"/>
<text x="284" y="56" text-anchor="middle" font-size="9.5" font-weight="800" fill="var(--ig-accent)">뽁뽁이 100×180</text>
<rect x="250" y="68" width="68" height="18" rx="6" fill="var(--surface)" stroke="var(--ig-accent)" stroke-width="1.2"/>
<text x="284" y="81" text-anchor="middle" font-size="8.5" fill="var(--ink-3)">1번 창</text>
<rect x="250" y="92" width="68" height="18" rx="6" fill="var(--surface)" stroke="var(--ig-accent)" stroke-width="1.2"/>
<text x="284" y="105" text-anchor="middle" font-size="8.5" fill="var(--ink-3)">2번 창</text>
<rect x="250" y="120" width="68" height="66" rx="8" fill="var(--surface)" stroke="var(--line-strong)" stroke-dasharray="4 3"/>
<text x="284" y="146" text-anchor="middle" font-size="8.5" fill="var(--ink-3)">문풍지</text>
<text x="284" y="164" text-anchor="middle" font-size="11" font-weight="900" fill="var(--ig-accent)">6.6m</text>
<rect x="30" y="220" width="300" height="38" rx="12" fill="var(--ig-accent-soft)"/>
<text x="180" y="244" text-anchor="middle" font-size="10.5" font-weight="800" fill="var(--ig-accent)">평수 · 창 유형 · 개수 → 창문별 재단표 + 세트 체크리스트</text>
</svg>
</div>
</div>
</section>

<section class="tool-section" id="calc">
<div class="container container--narrow">

<div class="tool-card" id="ckCard">
<div class="tool-card-top"><h2>방·창문 조건 입력</h2><span>CONDENSATION KIT · 15초</span></div>
<form id="ckForm" class="hc-form" novalidate>
<div class="hc-field">
<label for="ckPyeong">방 평수</label>
<div class="hc-input-wrap"><input id="ckPyeong" name="ckPyeong" type="number" inputmode="decimal" min="1" max="60" step="0.5" value="5"><span>평</span></div>
</div>
<div class="hc-field">
<label for="ckType">창문 유형</label>
<select id="ckType" name="ckType"><option value="small" selected>작은방(침실) — 기준 150×150cm</option><option value="living">거실 — 기준 300×200cm</option><option value="balcony">베란다 — 기준 250×210cm</option></select>
</div>
<div class="hc-field">
<label for="ckCount">창 개수</label>
<div class="hc-input-wrap"><input id="ckCount" name="ckCount" type="number" inputmode="numeric" min="1" max="6" step="1" value="1"><span>개</span></div>
</div>
<details class="ck-advanced">
<summary>실측 창 크기를 알고 있다면 (선택)</summary>
<div class="ck-measure-row">
<div class="hc-field"><label for="ckW">가로</label><div class="hc-input-wrap"><input id="ckW" name="ckW" type="number" inputmode="numeric" min="30" max="600" step="1" placeholder="예: 150"><span>cm</span></div></div>
<div class="hc-field"><label for="ckH">세로</label><div class="hc-input-wrap"><input id="ckH" name="ckH" type="number" inputmode="numeric" min="30" max="600" step="1" placeholder="예: 150"><span>cm</span></div></div>
</div>
<p class="tool-note">창문이 모두 같은 크기일 때 입력하세요. 비워 두면 유형·평수 기준 표준 가정으로 계산합니다.</p>
</details>
<div class="hc-actions"><button type="submit" class="btn btn-primary" id="ckCalcBtn">재단표 만들기</button><button type="button" class="btn btn-ghost btn-sm" id="ckReset">초기화</button></div>
</form>
<p class="rc-hint" id="ckHint" hidden></p>
<p class="tool-note">※ 입력값은 서버로 전송·저장되지 않고 지금 보는 브라우저에서만 계산됩니다. 표준 가정 추정치이므로 주문 전 줄자로 실측해 주세요.</p>
</div>

<div class="tool-result" id="ckResult" hidden aria-live="polite" data-level="kit">
<span class="eyebrow">창문별 재단표</span>
<div class="tool-result-badge-row"><span class="tool-badge" id="ckBadge">작은방 · 5평 · 창 1개</span><span class="tool-score">총 뽁뽁이 <strong id="ckTotalSheets">2장</strong></span></div>
<h2 id="ckTitle" tabindex="-1">결과</h2>
<p id="ckDesc"></p>
<p class="ck-note"><strong>오차 안내</strong> — 표준 창 크기 가정 추정치입니다. 같은 평형도 창틀(샤시) 두께·이중창 구조 등에 따라 <strong>20~30% 차이</strong>가 날 수 있으니 주문 전 줄자로 실측하고, 제품의 권장 사용법을 확인하세요. 필요량에는 여유 10%를 포함했습니다.</p>
<div class="hc-metrics">
<div class="hc-metric"><span>뽁뽁이</span><strong id="ckM1">2장</strong><small>100×180cm 1장 기준</small></div>
<div class="hc-metric"><span>결로 방지 시트</span><strong id="ckM2">1롤</strong><small id="ckM2Sub">100×2m 롤 · 2m 띠 1장 사용</small></div>
<div class="hc-metric"><span>문풍지</span><strong id="ckM3">6.6m</strong><small>창 둘레 × 여유 10%</small></div>
<div class="hc-metric"><span>창 1개당</span><strong id="ckM4">150×150cm</strong><small id="ckM4Sub">표준 가정 · 평수 보정 ×1.00</small></div>
</div>
<p class="hc-detail" id="ckDetail"></p>

<h3 class="tool-sub">창문별 재단표</h3>
<div class="ck-rows" id="ckRows"></div>

<h3 class="tool-sub">세트 체크리스트</h3>
<pre class="ck-checklist" id="ckCheck"></pre>
<div class="tool-result-actions">
<button type="button" class="btn btn-primary btn-sm" id="ckCopyCheck">세트 체크리스트 복사</button>
<button type="button" class="btn btn-ghost btn-sm" id="ckCopyPlan">재단표 복사</button>
<button type="button" class="btn btn-ghost btn-sm" id="ckCopyLink">조건 링크 복사</button>
<button type="button" class="btn btn-gold btn-sm btn-card-share" id="ckShareCard">진단 카드 이미지로 저장·공유</button>
</div>
<p class="tool-note">‘진단 카드 이미지로 저장·공유’를 누르면 지금 재단표를 1080×1080 정사각형 카드 PNG 1장으로 만들어 저장하거나 공유해요.</p>

<div class="tool-result-actions">
<a class="btn btn-ghost btn-sm" href="../diagnosis/index.html">30초 결로·곰팡이 자가진단으로 결로 위험 먼저 보기 →</a>
<a class="btn btn-ghost btn-sm" href="../humidity-calc/index.html">겨울 침실 습도·환기 계산기 →</a>
</div>
</div>

<p class="tool-checkline">우리 집 결로·습도 수치를 직접 측정·점검받고 싶다면 → <a href="{{CTA_URL}}" target="_blank" rel="noopener">무료 방문 점검 신청</a></p>

<aside class="affiliate-box" aria-label="함께 확인하면 좋은 생활 소품">
<p class="affiliate-box-title">재단표에 맞춰 비교해 볼 수 있는 제품</p>
<ul class="affiliate-list">
<li><a href="{{SHEET_LINK}}" target="_blank" rel="noopener sponsored">결로 방지 시트</a><span>창 아래·창틀에 붙이는 물 흡수 시트지 — 상품 페이지의 규격(cm·m)을 확인하세요.</span></li>
<li><a href="{{HYGRO_LINK}}" target="_blank" rel="noopener sponsored">디지털 온습도계</a><span>시공 전후 실내 습도를 45~55%로 확인할 때 씁니다.</span></li>
</ul>
<p class="affiliate-box-note">위 링크는 쿠팡 파트너스 제휴 링크입니다. 링크를 통한 활동에 따라 일정액의 수수료를 제공받습니다. 제품의 규격·용도·사용법은 상품 페이지에서 확인해 주세요.</p>
</aside>

<div class="tool-result tool-result--cta" aria-label="무료 수면·공간 정밀진단 안내">
<div>
<span class="cta-eyebrow">무료 수면·공간 정밀진단</span>
<h3>창문 단열을 해도 결로가 계속되면, 침실 습도와 통풍을 함께 확인해 보세요</h3>
<p>무료 방문 점검을 신청하기 전에 가장 많이 궁금해하시는 두 가지를 먼저 안내해 드립니다.</p>
{{CTA_ASSURE}}
</div>
{{CTA_ACTIONS}}
</div>

<div class="tool-guide">
<h2>이렇게 계산합니다</h2>
<div class="tool-formula">
<p><strong>1) 창 크기 추정:</strong> <code>유형별 기준 크기 × √(방 평수 ÷ 기준 평수)</code> — 작은방 5평 150×150cm · 거실 10평 300×200cm · 베란다 4평 250×210cm. 보정은 0.85~1.2배로 제한하고 10cm 단위로 반올림합니다. 실측 가로·세로를 입력하면 그 값을 그대로 씁니다.</p>
<p><strong>2) 뽁뽁이(1장 100×180cm):</strong> 가로 100 방향(세로 180 유지)과 회전 방향(가로 180·세로 100) 중 장 수가 적은 쪽을 고릅니다. <code>장 수 = ceil(가로 ÷ 시트 폭) × ceil(세로 ÷ 시트 높이)</code> · 창을 조각 수만큼 균등 폭으로 나눠 재단합니다.</p>
<p><strong>3) 결로 방지 시트(1롤 100cm×2m):</strong> 폭 10cm 띠로 재단하면 2m 띠 10장이 나옵니다. <code>창당 띠 장수 = ceil((가로 + 20cm 코너 여유) ÷ 2m)</code> · <code>롤 수 = ceil(전체 띠 장수 ÷ 10)</code>.</p>
<p><strong>4) 문풍지:</strong> <code>2 × (가로 + 세로) × 창 개수 × 1.1(여유 10%)</code> — 창틀 둘레에 붙이는 길이입니다.</p>
<p>※ 같은 평형도 창틀 구조·벽 두께에 따라 창 크기가 20~30% 차이 날 수 있습니다. 주문 전 실측을 권장하며, 특수 유리(열선반사·진공·그물 유리 등)에는 단열시트를 붙이지 마세요. 이 도구는 일반적인 참고 정보입니다.</p>
</div>
<div class="tool-guide-grid" style="margin-top:14px">
<a class="tool-guide-card" href="../diagnosis/index.html"><strong>30초 결로·곰팡이 위험도 자가진단</strong><span>결로·곰팡이 징후가 있다면 6문항으로 위험 등급과 실천 팁을 먼저 확인하세요.</span></a>
<a class="tool-guide-card" href="../humidity-calc/index.html"><strong>겨울 침실 적정 습도·환기 계산기</strong><span>실내·바깥 온도와 창 결로 여부로 목표 습도와 하루 환기 횟수를 계산해 보세요.</span></a>
<a class="tool-guide-card" href="../humidifier-dehumidifier-size/index.html"><strong>방 크기별 가습기·제습기 용량 계산기</strong><span>방 면적과 습도로 하루 필요 가습·제습량과 하루 가동시간을 계산해 보세요.</span></a>
</div>
</div>

{{PDF_LINE}}

<div class="tool-faq">
<h2>자주 묻는 질문</h2>
{{FAQ_HTML}}
</div>

<div class="tool-cta-wrap">{{CTA_BANNER}}</div>

<div class="tool-related">
<h2>함께 읽으면 좋은 인사이트</h2>
<div class="card-grid">{{RELATED_POSTS}}</div>
</div>

</div>
</section>
</div>

<script src="../assets/share-card.js"></script>
<script>
(function () {
  "use strict";
  var form = document.getElementById("ckForm");
  var result = document.getElementById("ckResult");
  if (!form || !result) return;
  var pyeongIn = document.getElementById("ckPyeong");
  var typeSel = document.getElementById("ckType");
  var countIn = document.getElementById("ckCount");
  var wIn = document.getElementById("ckW");
  var hIn = document.getElementById("ckH");
  var hint = document.getElementById("ckHint");
  var last = null;

  var BASE = {
    small: { label: "작은방(침실)", baseP: 5, w: 150, h: 150 },
    living: { label: "거실", baseP: 10, w: 300, h: 200 },
    balcony: { label: "베란다", baseP: 4, w: 250, h: 210 }
  };
  var SHEET_W = 100, SHEET_H = 180;
  var STRIP_LEN = 200, ROLL_STRIPS = 10, CORNER = 10;

  function num(v, d) { var n = parseFloat(v); return isFinite(n) ? n : d; }
  function clamp(n, a, b) { return Math.min(b, Math.max(a, n)); }
  function trim(n) { return String(Math.round(n * 10) / 10); }
  function fmt1(m) { return (Math.round(m * 10) / 10).toFixed(1); }
  function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;"); }
  function showToast(msg) {
    var t = document.getElementById("toast");
    if (!t) return;
    t.textContent = msg; t.classList.add("is-visible");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(function () { t.classList.remove("is-visible"); }, 2200);
  }
  function legacyCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "0";
    ta.style.left = "0";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }
  function copyText(text, okMsg) {
    var fail = function () { showToast("복사가 막혀 있어요. 화면을 길게 눌러 복사해 주세요."); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { showToast(okMsg); }, function () {
        if (legacyCopy(text)) { showToast(okMsg); } else { fail(); }
      });
    } else {
      if (legacyCopy(text)) { showToast(okMsg); } else { fail(); }
    }
  }
  function planSheets(W, H) {
    var a = { rot: false, cols: Math.ceil(W / SHEET_W), rows: Math.ceil(H / SHEET_H) };
    a.sheets = a.cols * a.rows;
    var b = { rot: true, cols: Math.ceil(W / SHEET_H), rows: Math.ceil(H / SHEET_W) };
    b.sheets = b.cols * b.rows;
    var best = (b.sheets < a.sheets) ? b : a;
    best.pieceW = Math.ceil(W / best.cols);
    best.pieceH = Math.ceil(H / best.rows);
    return best;
  }

  function checklistText() {
    var L = [];
    L.push("[결로 방지 세트 체크리스트]");
    L.push("· 조건: " + last.typeLabel + " · " + trim(last.pyeong) + "평 · 창 " + last.count + "개 · 창 1개당 " + last.W + "×" + last.H + "cm (" + (last.measured ? "실측 입력" : "표준 가정") + ")");
    L.push("□ 뽁뽁이(기포 단열시트 100×180cm) " + last.sheetTotal + "장");
    L.push("□ 결로 방지 시트(물 흡수 시트지 100×2m) " + last.rolls + "롤 — 2m 띠 " + last.stripTotal + "장 사용(폭 10cm)");
    L.push("□ 문풍지 " + fmt1(last.mouldTotal) + "m (창 둘레 × 여유 10% 포함)");
    L.push("□ 양면테이프 또는 물뿌리개(시트 부착용)");
    L.push("□ 가위 · 줄자");
    L.push("□ 디지털 온습도계 1개 (실내 45~55% 확인용)");
    L.push("□ 마른 행주 (아침 창틀 물기 닦기)");
    L.push("□ 시공 전: 창틀 먼지·유분 닦고 창문 닫힘 확인");
    L.push("□ 특수 유리(열선반사·진공·그물 유리)는 붙이지 않기");
    L.push("※ 표준 창 크기 가정 추정치예요. 주문 전 줄자로 실측하고 제품의 권장 사용법을 확인하세요.");
    return L.join("\\n");
  }
  function planText() {
    var L = [];
    L.push("[창문별 재단표] " + last.typeLabel + " · " + trim(last.pyeong) + "평 · 창 " + last.count + "개 · 창 1개당 " + last.W + "×" + last.H + "cm");
    for (var i = 1; i <= last.count; i++) {
      L.push(i + "번 창 → 뽁뽁이 " + last.pieceW + "×" + last.pieceH + "cm " + last.pieces + "조각(" + last.sheetsPerWin + "장) · 결로 방지 시트 2m 띠 " + last.stripsPerWin + "장 · 문풍지 " + fmt1(last.perimPerWin) + "m");
    }
    L.push("총 필요량: 뽁뽁이 " + last.sheetTotal + "장 · 결로 방지 시트 " + last.rolls + "롤 · 문풍지 " + fmt1(last.mouldTotal) + "m");
    return L.join("\\n");
  }

  function compute(scroll) {
    var pyeong = clamp(num(pyeongIn.value, 5), 1, 60);
    var typeKey = BASE[typeSel.value] ? typeSel.value : "small";
    var count = clamp(Math.round(num(countIn.value, 1)), 1, 6);
    var mw = parseFloat(wIn.value), mh = parseFloat(hIn.value);
    var wOk = isFinite(mw) && mw >= 30 && mw <= 600;
    var hOk = isFinite(mh) && mh >= 30 && mh <= 600;
    var measured = wOk && hOk;
    pyeongIn.value = trim(pyeong);
    countIn.value = String(count);
    if (wOk !== hOk) {
      if (hint) { hint.hidden = false; hint.textContent = "실측 가로·세로를 모두 입력해야 실측값으로 계산해요. 한쪽만 있으면 표준 가정으로 계산합니다."; }
    } else if (hint) {
      hint.hidden = true;
    }
    var b = BASE[typeKey];
    var rawScale = Math.sqrt(pyeong / b.baseP);
    var scale = clamp(rawScale, 0.85, 1.2);
    var W, H;
    if (measured) { W = Math.round(clamp(mw, 30, 600)); H = Math.round(clamp(mh, 30, 600)); }
    else { W = Math.round(b.w * scale / 10) * 10; H = Math.round(b.h * scale / 10) * 10; }
    var plan = planSheets(W, H);
    var sheetTotal = plan.sheets * count;
    var stripsPerWin = Math.ceil((W + CORNER * 2) / STRIP_LEN);
    var stripTotal = stripsPerWin * count;
    var rolls = Math.ceil(stripTotal / ROLL_STRIPS);
    var perimCm = 2 * (W + H) * 1.1;
    var perimPerWin = Math.round(perimCm) / 100;
    var mouldTotal = Math.round(perimCm * count) / 100;
    var pieces = plan.cols * plan.rows;

    document.getElementById("ckBadge").textContent = b.label + " · " + trim(pyeong) + "평 · 창 " + count + "개";
    document.getElementById("ckTotalSheets").textContent = sheetTotal + "장";
    document.getElementById("ckTitle").textContent = b.label + " " + trim(pyeong) + "평 · 창 " + count + "개 — 뽁뽁이 " + sheetTotal + "장 · 문풍지 " + fmt1(mouldTotal) + "m · 결로 방지 시트 " + rolls + "롤";
    document.getElementById("ckDesc").textContent = (measured
      ? "입력한 실측 크기 " + W + "×" + H + "cm를 모든 창에 적용했어요."
      : b.label + " " + trim(pyeong) + "평 기준 표준 가정으로 창 1개당 " + W + "×" + H + "cm를 잡았어요.") +
      " 뽁뽁이 100×180cm 1장 기준 " + plan.sheets + "장(조각 " + plan.pieceW + "×" + plan.pieceH + "cm " + pieces + "조각), 창 아래 결로 방지 시트 2m 띠 " + stripsPerWin + "장, 문풍지 " + fmt1(perimPerWin) + "m가 창 1개에 필요해요.";
    document.getElementById("ckM1").textContent = sheetTotal + "장";
    document.getElementById("ckM2").textContent = rolls + "롤";
    document.getElementById("ckM2Sub").textContent = "100×2m 롤 · 2m 띠 " + stripTotal + "장 사용";
    document.getElementById("ckM3").textContent = fmt1(mouldTotal) + "m";
    document.getElementById("ckM4").textContent = W + "×" + H + "cm";
    document.getElementById("ckM4Sub").textContent = measured ? "실측 입력값" : ("표준 가정 · 평수 보정 ×" + scale.toFixed(2));
    document.getElementById("ckDetail").textContent = (measured ? "실측 입력값 적용" : ("평수 보정 √(" + trim(pyeong) + "÷" + b.baseP + ") = ×" + rawScale.toFixed(2) + " → 0.85~1.2배 제한 ×" + scale.toFixed(2))) +
      " · 뽁뽁이: " + (plan.rot ? "시트를 눕혀(가로 180·세로 100)" : "시트를 세워(가로 100·세로 180)") + " " + plan.cols + "열 × " + plan.rows + "줄 = " + plan.sheets + "장" +
      " · 결로 방지 시트: 창 아래 " + (W + CORNER * 2) + "cm(코너 10cm×2 포함) ÷ 2m → 2m 띠 " + stripsPerWin + "장/창" +
      " · 문풍지: 둘레 " + (2 * (W + H)) + "cm × 여유 10% = " + fmt1(perimPerWin) + "m/창" +
      " · 창 " + count + "개 합계 · 여유 10% 포함.";

    var rowsHtml = "";
    for (var i = 1; i <= count; i++) {
      rowsHtml += '<div class="ck-row">' +
        '<div class="ck-row-head"><strong>' + i + '번 창</strong><span>' + W + '×' + H + 'cm</span></div>' +
        '<dl class="ck-row-grid">' +
        '<div><dt>뽁뽁이 재단</dt><dd>' + (plan.rot ? "눕혀서 " : "세워서 ") + plan.cols + '열 × ' + plan.rows + '줄 → ' + plan.pieceW + '×' + plan.pieceH + 'cm ' + pieces + '조각</dd></div>' +
        '<div><dt>뽁뽁이</dt><dd>' + plan.sheets + '장</dd></div>' +
        '<div><dt>결로 방지 시트 띠</dt><dd>2m 띠 ' + stripsPerWin + '장 (창 아래 ' + (W + CORNER * 2) + 'cm)</dd></div>' +
        '<div><dt>문풍지</dt><dd>' + fmt1(perimPerWin) + 'm</dd></div>' +
        '</dl></div>';
    }
    document.getElementById("ckRows").innerHTML = rowsHtml;

    last = {
      typeLabel: b.label, typeKey: typeKey, pyeong: pyeong, count: count, measured: measured,
      W: W, H: H, pieceW: plan.pieceW, pieceH: plan.pieceH, pieces: pieces,
      sheetsPerWin: plan.sheets, sheetTotal: sheetTotal,
      stripsPerWin: stripsPerWin, stripTotal: stripTotal, rolls: rolls,
      perimPerWin: perimPerWin, mouldTotal: mouldTotal,
      shareUrl: String(window.location.href).split("#")[0].split("?")[0] + "?py=" + encodeURIComponent(trim(pyeong)) + "&t=" + encodeURIComponent(typeKey) + "&c=" + encodeURIComponent(String(count)) + (measured ? ("&w=" + encodeURIComponent(String(W)) + "&h=" + encodeURIComponent(String(H))) : "")
    };
    document.getElementById("ckCheck").textContent = checklistText();
    result.hidden = false;
    if (scroll) {
      try { document.getElementById("ckTitle").focus({ preventScroll: true }); } catch (e) {}
      result.scrollIntoView({ behavior: "smooth", block: "start" });
      try { if (typeof window.gtag === "function") window.gtag("event", "tool_calculate", { tool_name: "condensation_kit", level: typeKey }); } catch (e) {}
    }
  }

  form.addEventListener("submit", function (e) { e.preventDefault(); compute(true); });
  typeSel.addEventListener("change", function () { if (!result.hidden) compute(false); });
  document.getElementById("ckReset").addEventListener("click", function () {
    form.reset();
    if (hint) hint.hidden = true;
    result.hidden = true; last = null;
    var card = document.getElementById("ckCard");
    if (card) card.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  document.getElementById("ckCopyCheck").addEventListener("click", function () {
    if (!last) return;
    copyText(checklistText(), "세트 체크리스트를 복사했습니다.");
    try { if (typeof window.gtag === "function") window.gtag("event", "tool_copy", { tool_name: "condensation_kit", kind: "checklist" }); } catch (e) {}
  });
  document.getElementById("ckCopyPlan").addEventListener("click", function () {
    if (!last) return;
    copyText(planText(), "재단표를 복사했습니다.");
    try { if (typeof window.gtag === "function") window.gtag("event", "tool_copy", { tool_name: "condensation_kit", kind: "plan" }); } catch (e) {}
  });
  document.getElementById("ckCopyLink").addEventListener("click", function () {
    if (!last) return;
    copyText(last.shareUrl, "조건 링크를 복사했습니다.");
    try { if (typeof window.gtag === "function") window.gtag("event", "tool_copy", { tool_name: "condensation_kit", kind: "link" }); } catch (e) {}
  });
  var ckShareCardBtn = document.getElementById("ckShareCard");
  if (ckShareCardBtn) {
    ckShareCardBtn.addEventListener("click", function () {
      if (!last) return;
      if (!window.ShareCard || typeof window.ShareCard.share !== "function") { showToast("카드 기능을 불러오지 못했어요. 잠시 후 다시 시도해 주세요."); return; }
      try {
        window.ShareCard.share("condensation", last, { lang: "ko" }).then(function (res) {
          try { if (typeof window.gtag === "function") window.gtag("event", "tool_share_card", { tool_name: "condensation_kit", method: (res && res.method) || "unknown" }); } catch (e) {}
        }, function () { showToast("카드 저장·공유를 열지 못했어요. 잠시 후 다시 시도해 주세요."); });
      } catch (e) { showToast("카드 저장·공유를 열지 못했어요. 잠시 후 다시 시도해 주세요."); }
    });
  }

  try {
    var q = String(window.location.search || "").replace(/^\\?/, "").split("&");
    var kv = {};
    for (var i = 0; i < q.length; i++) {
      var parts = q[i].split("=");
      if (parts[0]) kv[decodeURIComponent(parts[0])] = decodeURIComponent(parts[1] || "");
    }
    if (kv.py && isFinite(parseFloat(kv.py))) {
      pyeongIn.value = kv.py;
      if (BASE[kv.t]) typeSel.value = kv.t;
      if (kv.c && isFinite(parseFloat(kv.c))) countIn.value = kv.c;
      if (kv.w && kv.h) { wIn.value = kv.w; hIn.value = kv.h; }
      compute(false);
    }
  } catch (e) {}
})();
</script>
'''

    body = (body
            .replace("{{DISCLOSURE}}", esc(disclosure))
            .replace("{{SHEET_LINK}}", esc(sheet_link))
            .replace("{{HYGRO_LINK}}", esc(hygro_link))
            .replace("{{PDF_LINE}}", pdf_download_line_html("../", "함께 받아 두면 좋은 겨울철 침실 셀프 체크리스트 PDF"))
            .replace("{{FAQ_HTML}}", tool_faq_html(faqs))
            .replace("{{RELATED_POSTS}}", related)
            .replace("{{CTA_BANNER}}", cta_banner_html("../", show_precheck=False))
            .replace("{{CTA_URL}}", esc(cta_url))
            .replace("{{CTA_LABEL}}", esc(cta_label))
            .replace("{{CTA_ASSURE}}", cta_assure_html())
            .replace("{{CTA_ACTIONS}}", cta_action_html("../")))

    description = (
        "결로 방지용품 재단표 계산기. 방 평수·창문 유형(작은방·거실·베란다)·창 개수만 고르면 "
        "창문별 예상 가로×세로와 뽁뽁이·결로 방지 시트·문풍지의 필요량·롤 수 재단표, 세트 체크리스트를 만듭니다."
    )
    jsonld = tool_page_jsonld(
        page_url=KIT_URL,
        name="결로 방지용품 재단표 계산기",
        description=description,
        faqs=faqs,
        breadcrumb_name="결로 방지용품 재단표 계산기",
    )
    html_doc = page_shell(
        title="결로 방지용품 재단표 계산기 — 뽁뽁이·결로 방지 시트·문풍지 | " + SITE_TITLE,
        description=description,
        canonical=KIT_URL,
        root="../",
        active="index.html#tools",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="결로 방지용품 재단표 계산기">\n'
            '<link rel="stylesheet" href="../assets/tools.css">\n'
            '<style>.ck-advanced summary { padding: 11px 0; } .ck-advanced[open] summary { margin-bottom: 4px; }</style>\n'
            + jsonld_script(jsonld)
        ),
        body_class="page-tool page-condensation-kit",
    )
    out_dir = ROOT / "condensation-kit"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")


# ---------------------------------------------------------------------------
# 우리동네 입주 노트 (/movein-notes/) — 카테고리 허브
#   큐 데이터: projects/sleep-space-blog/data/movein_note_queue.json
#   (scripts/build_movein_note_queue.py 가 단지 풀을 4단계로 분류하고 품질 게이트·60일 간격까지 기록)
# ---------------------------------------------------------------------------
MOVEIN_NOTES_URL = SITE_URL + "/movein-notes/"
MOVEIN_NOTES_UPDATED = "2026-12-30"
MOVEIN_QUEUE_PATH = ROOT / "data" / "movein_note_queue.json"
MOVEIN_STAGE_ORDER = ("pre_0_3", "post_0_3", "presale_gt3", "post_3_12")
MOVEIN_STAGE_LABEL = {
    "pre_0_3": "입주 전 0~3개월",
    "post_0_3": "입주 0~3개월",
    "presale_gt3": "청약~입주 전 3개월",
    "post_3_12": "입주 3~12개월",
}
MOVEIN_STAGE_RANK = {
    "pre_0_3": "1순위 · 약 50%",
    "post_0_3": "2순위 · 약 30%",
    "presale_gt3": "3순위 · 약 20%",
    "post_3_12": "연계 시리즈",
}
MOVEIN_STAGE_WINDOW = {
    "pre_0_3": "D-90 ~ D-day",
    "post_0_3": "D-day ~ D+90",
    "presale_gt3": "청약 ~ D-90",
    "post_3_12": "D+90 ~ D+365",
}
MOVEIN_STAGE_DESC = {
    "pre_0_3": "안방 실측, 침대·프레임 사이즈, 배송 동선, 기존 침대 처분을 정리하는 골든타임입니다.",
    "post_0_3": "이사 직후 습기·환기, 안방 배치, 초기 점검을 보는 시기입니다.",
    "presale_gt3": "사전 관심층을 위한 씨앗 단계 — 평형과 입지, 앞으로 볼 항목을 미리 정리합니다.",
    "post_3_12": "첫 계절을 지나며 결로·습기, 침대 꺼짐, 마루 찍힘을 점검하는 후속 노트입니다.",
}
MOVEIN_STAGE_CHECKS = {
    "pre_0_3": ("안방 벽·붙박이장 간격 실측", "침대 프레임이 지나갈 동선(현관·엘리베이터·계단)", "기존 침대·매트리스 상태 점검"),
    "post_0_3": ("입주 초기 환기와 실내 습도 40~55%", "침대 위치와 창·벽 간격", "프레임 수평·볼트 재점검"),
    "presale_gt3": ("전용면적·평형별 안방 크기 가늠", "창 방향·일조·환기 동선", "입주 시기별 준비 순서"),
    "post_3_12": ("첫 겨울 창틀·벽면 결로 흔적", "매트리스 꺼짐·하부 통기", "계절별 환기·제습 루틴"),
}
MOVEIN_HUB_CSS = """
/* 우리동네 입주 노트 허브 — style.css 변수만 재사용 (360px 넘침 0) */
.page-movein-notes .mn-crumb { padding-top: 22px; }
.page-movein-notes .mn-facts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 20px; }
.page-movein-notes .mn-facts .chip { white-space: normal; }
.mn-stage-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
.mn-stage { background: var(--surface); border: 1px solid var(--line); border-radius: 20px; padding: 24px; box-shadow: var(--shadow-sm); display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.mn-stage-top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px 10px; }
.mn-stage-rank { display: inline-flex; align-items: center; padding: 4px 11px; border-radius: 999px; background: var(--accent-soft); color: var(--accent); font-size: .76rem; font-weight: 800; white-space: nowrap; }
.mn-stage-window { font-size: .79rem; font-weight: 700; color: var(--ink-3); letter-spacing: .02em; }
.mn-stage h3 { font-family: var(--font-serif); font-size: 1.32rem; margin: 0; letter-spacing: -.02em; line-height: 1.35; }
.mn-stage p { margin: 0; color: var(--ink-2); font-size: .9rem; line-height: 1.7; }
.mn-stage ul { margin: 0; padding-left: 18px; color: var(--ink-2); font-size: .87rem; line-height: 1.75; }
.mn-stage-count { margin-top: auto; padding-top: 8px; font-size: .82rem; color: var(--ink-3); font-weight: 700; }
.mn-count { font-size: .84rem; font-weight: 700; color: var(--accent); background: var(--accent-soft); padding: 6px 12px; border-radius: 999px; white-space: nowrap; }
.mn-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; }
.mn-card { display: flex; flex-direction: column; gap: 8px; background: var(--surface); border: 1px solid var(--line); border-radius: 20px; padding: 20px 20px 18px; text-decoration: none; color: inherit; box-shadow: var(--shadow-sm); min-width: 0; }
.mn-card[hidden] { display: none; }
a.mn-card { transition: transform .2s ease, border-color .2s ease; }
a.mn-card:hover { transform: translateY(-3px); border-color: var(--accent); color: inherit; }
.mn-card-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 8px; }
.mn-badge { display: inline-flex; align-items: center; padding: 4px 10px; border-radius: 999px; font-size: .74rem; font-weight: 800; background: var(--surface-2); color: var(--ink-2); border: 1px solid var(--line); white-space: nowrap; }
.mn-badge--pre_0_3 { background: var(--accent-soft); color: var(--accent); border-color: transparent; }
.mn-badge--post_0_3 { background: var(--gold-soft); color: var(--ink); border-color: transparent; }
.mn-badge--post_3_12 { background: var(--warm-soft); color: var(--warm); border-color: transparent; }
.mn-card-date { font-size: .78rem; font-weight: 700; color: var(--ink-3); }
.mn-card h3 { font-family: var(--font-serif); font-size: 1.1rem; line-height: 1.42; margin: 0; letter-spacing: -.015em; overflow-wrap: anywhere; word-break: keep-all; }
.mn-card-meta { margin: 0; font-size: .82rem; color: var(--ink-3); line-height: 1.6; overflow-wrap: anywhere; }
.mn-card-focus { margin: 0; font-size: .86rem; color: var(--ink-2); line-height: 1.65; word-break: keep-all; }
.mn-card-foot { margin-top: auto; padding-top: 6px; display: flex; align-items: center; gap: 8px; }
.mn-status { font-size: .8rem; font-weight: 700; color: var(--ink-3); }
.mn-card-foot .read-more { padding-top: 0; margin-top: 0; font-size: .86rem; }
.mn-note { margin: 14px 0 0; color: var(--ink-3); font-size: .84rem; line-height: 1.7; }
@media (max-width: 1020px) { .mn-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 760px) {
  .mn-stage-grid { grid-template-columns: 1fr; }
  .mn-grid { grid-template-columns: 1fr; }
  .mn-stage { padding: 20px; }
  .mn-card { padding: 18px; }
}
@media (max-width: 420px) {
  .mn-stage h3 { font-size: 1.18rem; }
  .mn-card h3 { font-size: 1.03rem; }
}
"""
MOVEIN_HUB_JS = """
(function () {
  var bar = document.getElementById('mnFilter');
  if (!bar) { return; }
  var cards = Array.prototype.slice.call(document.querySelectorAll('#mnGrid .mn-card'));
  var buttons = Array.prototype.slice.call(bar.querySelectorAll('[data-mn-filter]'));
  var countEl = document.getElementById('mnCount');
  var noteEl = document.getElementById('mnEmpty');
  function apply(stage) {
    var shown = 0;
    cards.forEach(function (card) {
      var ok = stage === 'all' || card.getAttribute('data-stage') === stage;
      if (ok) { card.removeAttribute('hidden'); shown += 1; } else { card.setAttribute('hidden', ''); }
    });
    if (countEl) { countEl.textContent = '단지 ' + shown + '곳'; }
    if (noteEl) { noteEl.classList.toggle('is-visible', shown === 0); }
    buttons.forEach(function (btn) {
      btn.setAttribute('aria-pressed', btn.getAttribute('data-mn-filter') === stage ? 'true' : 'false');
    });
  }
  buttons.forEach(function (btn) {
    btn.addEventListener('click', function () { apply(btn.getAttribute('data-mn-filter')); });
  });
  apply('all');
})();
"""


def _mn_short_dong(raw: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\([^)]*\)", " ", str(raw or ""))).strip()


def _mn_short_before_paren(raw: str) -> str:
    return re.split(r"[(（]", str(raw or ""))[0].strip()


def _mn_period(item: dict) -> str:
    s = item.get("movein_start")
    e = item.get("movein_end")
    if not s:
        return "입주 시기 확인 중"
    sy, sm = int(s[:4]), int(s[5:7])
    ey, em = (int(e[:4]), int(e[5:7])) if e else (sy, sm)
    if (sy, sm) == (ey, em):
        return "입주 %04d-%02d" % (sy, sm)
    return "입주 지정 %04d-%02d ~ %04d-%02d" % (sy, sm, ey, em)


def build_movein_notes(posts):
    """우리동네 입주 노트 카테고리 허브 (/movein-notes/index.html).

    - 큐(data/movein_note_queue.json)의 품질 게이트를 통과한 단지만 단지 카드로 노출한다.
    - 발행된 관련 글(카테고리 `우리동네 입주 노트` 또는 단지 별칭으로 연결된 글)은 자동으로 노출한다.
    - 시기별 필터(4단계)는 페이지 안 인라인 JS 로 동작한다.
    """
    queue = {}
    if MOVEIN_QUEUE_PATH.exists():
        try:
            queue = json.loads(MOVEIN_QUEUE_PATH.read_text(encoding="utf-8"))
        except Exception:
            queue = {}
    summary = queue.get("summary") or {}
    by_stage = summary.get("by_stage") or {}
    items = [x for x in (queue.get("items") or []) if x.get("hub_visible")]
    items.sort(key=lambda x: (int(x.get("stage_priority") or 9), x.get("movein_start") or "9999-99-99", x.get("id") or ""))
    as_of = queue.get("as_of") or MOVEIN_NOTES_UPDATED
    pilot_ids = {x.get("id") for x in (queue.get("pilot_first4") or [])}
    by_slug = {p["slug"]: p for p in posts}

    # 발행된 관련 글 — (1) 단지 별칭으로 연결(prior_posts) (2) 카테고리/태그가 우리동네 입주 노트인 글
    published = []
    seen = set()
    for it in items:
        for pr in it.get("prior_posts") or []:
            slug = pr.get("slug")
            if slug in by_slug and slug not in seen:
                seen.add(slug)
                published.append({"post": by_slug[slug], "stage": it.get("stage") or "pre_0_3", "complex": it.get("display_name") or ""})
    for p in posts:
        if p["slug"] in seen:
            continue
        stage_meta = str(p["meta"].get("movein_stage") or "")
        if p["category"] == "우리동네 입주 노트" or stage_meta in MOVEIN_STAGE_LABEL:
            seen.add(p["slug"])
            published.append({"post": p, "stage": stage_meta if stage_meta in MOVEIN_STAGE_LABEL else "pre_0_3",
                              "complex": str(p["meta"].get("movein_complex") or "")})
    published.sort(key=lambda x: x["post"]["date"], reverse=True)
    published_by_stage = {}
    for x in published:
        published_by_stage[x["stage"]] = published_by_stage.get(x["stage"], 0) + 1

    # 시기별 안내 카드 4장
    stage_cards = []
    for sk in MOVEIN_STAGE_ORDER:
        b = by_stage.get(sk) or {}
        checks = "".join("<li>%s</li>" % esc(c) for c in MOVEIN_STAGE_CHECKS[sk])
        stage_cards.append(
            '<article class="mn-stage" id="mn-stage-%s">'
            '<div class="mn-stage-top"><span class="mn-stage-rank">%s</span>'
            '<span class="mn-stage-window">%s</span></div>'
            '<h3>%s</h3><p>%s</p><ul>%s</ul>'
            '<p class="mn-stage-count">자료 확인 단지 %d곳 · 발행된 노트 %d편</p></article>'
            % (esc(sk), esc(MOVEIN_STAGE_RANK[sk]), esc(MOVEIN_STAGE_WINDOW[sk]), esc(MOVEIN_STAGE_LABEL[sk]),
               esc(MOVEIN_STAGE_DESC[sk]), checks, int(b.get("gate_passed") or 0), int(published_by_stage.get(sk, 0)))
        )

    # 단지 카드
    card_html = []
    for it in items:
        stage = it.get("stage") or ""
        meta_bits = [str(it.get("sgg") or "").strip(), _mn_short_dong(it.get("dong") or "")]
        hh = _mn_short_before_paren(it.get("households") or "")
        meta_line = " · ".join([x for x in meta_bits if x] + [x for x in (hh,) if x])
        post = None
        for pr in it.get("prior_posts") or []:
            if pr.get("slug") in by_slug:
                post = by_slug[pr["slug"]]
                break
        head = ('<div class="mn-card-head"><span class="mn-badge mn-badge--%s">%s</span>'
                '<span class="mn-card-date">%s</span></div>'
                % (esc(stage), esc(MOVEIN_STAGE_LABEL.get(stage, it.get("stage_label") or "")), esc(_mn_period(it))))
        inner = (head
                 + '<h3>%s</h3><p class="mn-card-meta">%s</p><p class="mn-card-focus">%s</p>'
                 % (esc(it.get("display_name") or it.get("name") or ""), esc(meta_line),
                    esc(MOVEIN_STAGE_DESC.get(stage, ""))))
        if post:
            card_html.append(
                '<a class="mn-card" data-stage="%s" href="../posts/%s.html">%s'
                '<div class="mn-card-foot"><span class="read-more">발행된 노트 보기 %s</span></div></a>'
                % (esc(stage), esc(post["slug"]), inner, ICON_ARROW)
            )
        else:
            status = "첫 발행 후보 · 노트 준비 중" if it.get("id") in pilot_ids else "노트 준비 중"
            card_html.append(
                '<article class="mn-card" data-stage="%s">%s'
                '<div class="mn-card-foot"><span class="mn-status">%s</span></div></article>'
                % (esc(stage), inner, esc(status))
            )
    filter_buttons = ['<button type="button" class="chip" data-mn-filter="all" aria-pressed="true">전체</button>']
    for sk in MOVEIN_STAGE_ORDER:
        filter_buttons.append('<button type="button" class="chip" data-mn-filter="%s" aria-pressed="false">%s</button>'
                              % (esc(sk), esc(MOVEIN_STAGE_LABEL[sk])))

    published_section = ""
    if published:
        pub_cards = "".join(post_card_html(x["post"], "../") for x in published)
        published_section = (
            '<section class="section" id="published"><div class="container">'
            '<div class="section-head"><div><span class="eyebrow">PUBLISHED</span><h2>발행된 입주 노트</h2>'
            '<p>단지 이름으로 연결된 입주·사전점검·안방 체크 글입니다. 새 노트가 올라오면 이 목록에 자동으로 모입니다.</p></div></div>'
            '<div class="card-grid">%s</div></div></section>' % pub_cards
        )

    tools_section = (
        '<section class="section section--alt" id="mn-tools"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">FREE TOOLS</span><h2>입주 준비, 무료 도구로 바로 확인</h2>'
        '<p>노트를 읽고 끝내지 말고, 지금 우리 집 수치로 바로 확인해 보세요. 설치·회원가입 없이 휴대폰에서 무료로 쓸 수 있습니다.</p></div></div>'
        '<div class="tool-promo-grid">'
        '<a class="tool-promo-card" href="../movein-bed-checklist/index.html">'
        '<span class="tool-promo-eyebrow">CHECKLIST · 저장형</span>'
        '<h3>이사·입주 D-day 침대 체크리스트</h3>'
        '<p>이사 날짜를 넣으면 D-7·D-1·입주 후 2주 단계별 점검 항목 15개(프레임 볼트·수평, 갈빗대, 매트리스 습기, 벽 간격 5cm+, 환기·습도)를 보여드립니다.</p>'
        '<span class="read-more">체크리스트 열기 %s</span></a>'
        '<a class="tool-promo-card" href="../diagnosis/index.html">'
        '<span class="tool-promo-eyebrow">30초 자가진단</span>'
        '<h3>침실 결로·곰팡이 위험도 자가진단</h3>'
        '<p>결로·겨울 습도·환기 빈도·매트리스 하단 통풍·벽면 곰팡이·침구 눅눅함 6개 문항으로 위험 등급과 맞춤 실천 팁 3가지를 알려드립니다.</p>'
        '<span class="read-more">자가진단 시작 %s</span></a>'
        '<a class="tool-promo-card" href="../north-gyeonggi-air/index.html">'
        '<span class="tool-promo-eyebrow">오늘 밤 · 매일 20:00 갱신</span>'
        '<h3>경기북부·서울북부 20개 지역 환기·결로 지수</h3>'
        '<p>오늘 밤 최저기온·습도·이슬점·풍속으로 우리 동네 침실 결로 위험도와 추천 환기 시간대를 계산합니다.</p>'
        '<span class="read-more">오늘 밤 지수 보기 %s</span></a>'
        '</div></div></section>'
        % (ICON_ARROW, ICON_ARROW, ICON_ARROW)
    )

    body = (
        '<div class="mn-page">'
        '<nav class="container mn-crumb" aria-label="breadcrumb">'
        '<ol class="breadcrumb"><li><a href="../index.html">홈</a></li><li aria-current="page">우리동네 입주 노트</li></ol></nav>'
        '<section class="page-hero mn-hero"><div class="container">'
        '<span class="eyebrow">MOVE-IN NOTES · 경기북부 6개 시군</span>'
        '<h1>우리동네 입주 노트</h1>'
        '<p class="lead">양주·의정부·포천·동두천·연천·철원 <strong>분양~입주 1년 아파트</strong>를 위한 안방·침실 생활 체크 노트입니다. '
        '입주 시기에 맞춰 무엇부터 확인하면 되는지 시기별로 정리했습니다.</p>'
        '<div class="mn-facts">'
        '<span class="chip">자료 확인 단지 %d곳</span><span class="chip">4단계 시기</span><span class="chip">기준일 %s</span>'
        '<a class="chip chip--accent" href="../movein-bed-checklist/index.html">이사·입주 침대 체크리스트 %s</a>'
        '</div></div></section>'
        '<section class="section" id="mn-stages"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">STAGE GUIDE</span><h2>시기별로 보기</h2>'
        '<p>같은 단지라도 입주 전과 입주 후에 볼 것이 다릅니다. 지금 우리 집 시기에 맞는 노트부터 보세요.</p></div></div>'
        '<div class="mn-stage-grid">%s</div></div></section>'
        '<section class="section section--alt" id="mn-notes"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">BY COMPLEX</span><h2>단지별 입주 노트</h2>'
        '<p>자료가 확인된 단지만 싣습니다(미확인 2개 이하 · 입지 사실 확인). 시기 버튼으로 걸러 보세요.</p></div>'
        '<span class="mn-count" id="mnCount">단지 %d곳</span></div>'
        '<div class="filter-bar" id="mnFilter" role="group" aria-label="시기로 거르기">%s</div>'
        '<div class="mn-grid" id="mnGrid">%s</div>'
        '<p class="empty-note" id="mnEmpty">이 시기의 노트는 아직 없습니다. 같은 단지의 후속 노트가 60일 간격으로 이어집니다.</p>'
        '<p class="mn-note">※ 노트는 입주 시기와 자료가 확인된 순서대로 올라갑니다. 단지 입주 시기·규모는 청약홈·부동산원 공고와 공개 자료를 기준으로 정리했으며, 실제 일정과 다를 수 있습니다.</p>'
        '</div></section>'
        '%s%s%s'
        '</div>'
        % (int(summary.get("gate_passed_total") or len(items)), esc(as_of), ICON_ARROW,
           "".join(stage_cards), len(items), "".join(filter_buttons), "".join(card_html),
           published_section, tools_section, cta_banner_html("../", show_precheck=False))
    )

    title = "우리동네 입주 노트 — 양주·의정부·포천·동두천·연천·철원 입주 아파트 안방·침실 체크 | " + SITE_TITLE
    description = (
        "양주·의정부·포천·동두천·연천·철원 6개 시군 분양~입주 1년 아파트를 입주 전 0~3개월·입주 0~3개월·"
        "청약~입주 전 3개월·입주 3~12개월 시기로 나눠, 안방·침실의 습도·결로·환기·침대 배치를 확인하는 생활 체크 노트."
    )
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": MOVEIN_NOTES_URL + "#page",
                "url": MOVEIN_NOTES_URL,
                "name": "우리동네 입주 노트 — " + SITE_TITLE,
                "description": description,
                "inLanguage": "ko",
                "isPartOf": {"@id": SITE_URL + "/#website"},
                "author": {"@type": "Person", "@id": SITE_URL + "/#person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
                "about": [{"@type": "Thing", "name": "아파트 입주·사전점검·안방 침실 환경"}],
                "hasPart": [
                    {
                        "@type": "BlogPosting",
                        "@id": x["post"]["url"] + "#article",
                        "headline": x["post"]["title"],
                        "url": x["post"]["url"],
                        "datePublished": x["post"]["date_iso"] + "T09:00:00+09:00",
                    }
                    for x in published
                ],
            },
            {
                "@type": "BreadcrumbList",
                "@id": MOVEIN_NOTES_URL + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "우리동네 입주 노트", "item": MOVEIN_NOTES_URL},
                ],
            },
        ],
    }
    html_doc = page_shell(
        title=title,
        description=description,
        canonical=MOVEIN_NOTES_URL,
        root="../",
        active="movein-notes/index.html",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="우리동네 입주 노트">\n'
            '<style>' + MOVEIN_HUB_CSS + '</style>\n'
            + jsonld_script(jsonld)
        ),
        scripts="<script>" + MOVEIN_HUB_JS + "</script>",
        body_class="page-movein-notes",
    )
    out_dir = ROOT / "movein-notes"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")
    return len(items), len(published)


# ---------------------------------------------------------------------------
# 수면 고민별 길잡이 허브 (/guide/) — 기존 글 전체를 고민별 4갈래로 묶는 정적 허브
#   새 원고 없이 load_posts() 결과만으로 카드 목록을 만든다(새 글 자동 반영).
# ---------------------------------------------------------------------------
GUIDE_URL = SITE_URL + "/guide/"
GUIDE_UPDATED = "2027-01-02"
GUIDE_GROUPS = (
    {
        "key": "bed", "no": "01", "label": "침대·매트리스", "icon": ICON_TOPIC_FRAME,
        "question": "아침마다 허리·어깨가 뻐근하거나, 침대가 가운데에서 꺼지고 삐걱거린다면",
        "desc": "프레임 수평과 통기성, 중앙 지지대와 하중 한계, 매트리스 경도와 토퍼·교체 시기까지 — 아침 통증과 침대 꺼짐을 침대 아래 구조부터 차례로 점검하는 글입니다.",
        "categories": ("침대 구조",),
    },
    {
        "key": "air", "no": "02", "label": "습도·결로·환기", "icon": ICON_TOPIC_AIR,
        "question": "창문에 물방울이 맺히거나, 침실 곰팡이·진드기·겨울 건조가 신경 쓰인다면",
        "desc": "침실 습도 45~55% 기준, 결로와 곰팡이 원인 차단, 집먼지진드기 번식 조건, 겨울 난방 건조 대응, 경기 북부 6개 시군 월간 결로·습도 지수까지.",
        "categories": ("침실 공기",),
    },
    {
        "key": "emf", "no": "03", "label": "전자파·침실 배치", "icon": ICON_TOPIC_EMF,
        "question": "돌침대·전기장판·Wi-Fi, 침대에서 얼마나 떼야 할지 궁금하다면",
        "desc": "스마트폰·Wi-Fi 공유기는 침대에서 1m, 충전기·전기장판 조절기는 30cm만 떼는 거리 기준과 돌침대·라돈 이야기를 정리했습니다.",
        "categories": ("전자파·배치",),
    },
    {
        "key": "movein", "no": "04", "label": "신규입주 체크리스트", "icon": ICON_TOPIC_MOVEIN,
        "question": "새 아파트 입주·이사를 앞두고 무엇부터 확인할지 막막하다면",
        "desc": "입주를 앞둔 단지의 기존 침대 옮기기 전 점검, 안방 실측·침대 반입 동선, 겨울 신축 결로·습기 관리 체크리스트.",
        "categories": ("우리동네 입주 노트",),
    },
)
# 카테고리와 별개로 '신규입주 체크리스트' 고민에 묶을 글(제목·내용이 입주 점검인 글)
GUIDE_SLUG_GROUP = {
    "hoeryong-parkview-january-movein-condensation-checklist": "movein",
}
GUIDE_HUB_CSS = """
/* 수면 고민별 길잡이 허브 — style.css 변수만 재사용 (375px 넘침 0) */
.page-guide .gd-crumb { padding-top: 22px; }
.page-guide .gd-facts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 20px; }
.page-guide .gd-facts .chip { white-space: normal; }
.gd-jump-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; }
.gd-jump-card { min-width: 0; }
.gd-jump-card .gd-jump-q { margin: 0; color: var(--ink-2); font-size: .86rem; line-height: 1.65; word-break: keep-all; }
.gd-count { font-size: .84rem; font-weight: 700; color: var(--accent); background: var(--accent-soft); padding: 6px 12px; border-radius: 999px; white-space: nowrap; }
.gd-group .section-head h2 { overflow-wrap: anywhere; }
.gd-question { margin: 0; color: var(--ink-3); font-size: .95rem; max-width: 44rem; line-height: 1.7; word-break: keep-all; }
.gd-question strong { display: block; color: var(--ink); font-size: 1.02rem; font-weight: 700; margin-bottom: 4px; }
.gd-note { margin: 14px 0 0; color: var(--ink-3); font-size: .84rem; line-height: 1.7; }
.gd-cta-wrap { padding: 0 0 26px; }
@media (max-width: 1020px) { .gd-jump-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 520px) { .gd-jump-grid { grid-template-columns: 1fr; } }
"""


def guide_groups_for(posts):
    """모든 글을 고민 그룹에 정확히 한 번씩 배정한다(분류 없는 새 카테고리 글은 'etc'로)."""
    buckets = {g["key"]: [] for g in GUIDE_GROUPS}
    etc = []
    for p in posts:
        key = GUIDE_SLUG_GROUP.get(p["slug"])
        if not key:
            key = next((g["key"] for g in GUIDE_GROUPS if p["category"] in g["categories"]), None)
        (buckets[key] if key in buckets else etc).append(p)

    def order_key(p):
        try:
            return (int(p["meta"].get("order", 999)), p["date"])
        except Exception:
            return (999, p["date"])

    groups = []
    for g in GUIDE_GROUPS:
        items = sorted(buckets[g["key"]], key=order_key)
        if items:
            groups.append(dict(g, posts=items))
    if etc:
        groups.append({
            "key": "etc", "no": "%02d" % (len(groups) + 1), "label": "그 밖의 침실 인사이트",
            "icon": ICON_TOPIC_FRAME,
            "question": "그 밖에 침실 환경과 수면에 관한 글",
            "desc": "새 주제로 추가된 글은 이곳에 자동으로 모입니다.",
            "posts": sorted(etc, key=order_key),
        })
    return groups


def build_guide(posts):
    """수면 고민별 길잡이 허브 (/guide/index.html) — 기존 글 전체를 고민별 4갈래로 연결."""
    groups = guide_groups_for(posts)
    total = sum(len(g["posts"]) for g in groups)

    crumb = (
        '<div class="container gd-crumb"><nav aria-label="breadcrumb"><ol class="breadcrumb">'
        '<li><a href="../index.html">홈</a></li><li aria-current="page">수면 고민별 길잡이</li>'
        '</ol></nav></div>'
    )
    hero = (
        '<section class="page-hero"><div class="container">'
        '<span class="eyebrow">SLEEP GUIDE · 수면 고민별 길잡이</span>'
        '<h1>수면 고민별 길잡이</h1>'
        '<p class="lead">침실 고민은 사람마다 다릅니다. 아래 %d가지 고민 중 지금 가장 가까운 갈래를 고르면, '
        '그 주제의 글 %d편을 차례대로 모아 두었습니다. 새 글이 올라오면 이 길잡이에도 자동으로 더해집니다.</p>'
        '<div class="gd-facts"><span class="chip chip--accent">글 %d편</span><span class="chip">%d가지 고민</span>'
        '<a class="chip chip--gold" href="../diagnosis/index.html">30초 결로·곰팡이 자가진단</a>'
        '<a class="chip chip--gold" href="../replace-check/index.html">매트리스·프레임 교체 시기 1분 체크</a></div>'
        '</div></section>'
        % (len(groups), total, total, len(groups))
    )

    jump_cards = []
    for g in groups:
        jump_cards.append(
            '<a class="topic-card gd-jump-card" href="#guide-%s">'
            '<span class="topic-icon">%s</span>'
            '<h3>%s. %s</h3>'
            '<p class="gd-jump-q">%s</p>'
            '<span class="topic-more">글 %d편 보기 %s</span></a>'
            % (esc(g["key"]), g["icon"], esc(g["no"]), esc(g["label"]), esc(g["question"]), len(g["posts"]), ICON_ARROW)
        )
    jump = (
        '<section class="section" id="guide-groups"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">FIND BY CONCERN</span><h2>고민으로 바로 찾기</h2>'
        '<p>지금 가장 가까운 고민 하나를 고르세요. 각 갈래의 글은 처음 볼 글부터 차례대로 놓았습니다.</p></div></div>'
        '<div class="gd-jump-grid">%s</div></div></section>' % "".join(jump_cards)
    )

    group_sections = []
    for i, g in enumerate(groups):
        cards = "".join(post_card_html(p, "../") for p in g["posts"])
        alt = " section--alt" if i % 2 == 1 else ""
        group_sections.append(
            '<section class="section gd-group%s" id="guide-%s"><div class="container">'
            '<div class="section-head"><div><span class="eyebrow">GUIDE %s · %s</span><h2>%s</h2>'
            '<p class="gd-question"><strong>%s</strong>%s</p></div>'
            '<span class="gd-count">글 %d편</span></div>'
            '<div class="card-grid">%s</div></div></section>'
            % (alt, esc(g["key"]), esc(g["no"]), esc(g["label"]), esc(g["label"]),
               esc(g["question"]), esc(g["desc"]), len(g["posts"]), cards)
        )
    note = (
        '<p class="gd-note container">※ 이 길잡이는 연구소에 발행된 글 전체를 고민별로 묶어 보여주는 목차입니다. '
        '각 글의 결론과 수치는 글 안에서 확인할 수 있습니다.</p>'
    )
    cta = '<div class="container gd-cta-wrap">%s</div>' % cta_banner_html("../", show_precheck=False)

    body = '<div class="gd-page">%s%s%s%s%s%s</div>' % (crumb, hero, jump, "".join(group_sections), note, cta)

    title = "수면 고민별 길잡이 — 침대·매트리스·결로·습도·전자파·입주 체크 | " + SITE_TITLE
    description = (
        "침대·매트리스, 습도·결로·환기, 전자파·침실 배치, 신규입주 체크리스트 — 수면 고민별로 기존 글 %d편을 "
        "4갈래로 묶은 길잡이입니다. 지금 가장 가까운 고민부터 차례로 읽어보세요." % total
    )
    all_posts = [p for g in groups for p in g["posts"]]
    jsonld = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "CollectionPage",
                "@id": GUIDE_URL + "#page",
                "url": GUIDE_URL,
                "name": "수면 고민별 길잡이 — " + SITE_TITLE,
                "description": description,
                "inLanguage": "ko",
                "isPartOf": {"@id": SITE_URL + "/#website"},
                "author": {"@type": "Person", "@id": SITE_URL + "/#person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
                "about": [{"@type": "Thing", "name": g["label"]} for g in groups],
                "numberOfItems": total,
                "hasPart": [
                    {
                        "@type": "BlogPosting",
                        "@id": p["url"] + "#article",
                        "headline": p["title"],
                        "url": p["url"],
                        "datePublished": p["date_iso"] + "T09:00:00+09:00",
                    }
                    for p in all_posts
                ],
            },
            {
                "@type": "BreadcrumbList",
                "@id": GUIDE_URL + "#breadcrumb",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "홈", "item": SITE_URL + "/"},
                    {"@type": "ListItem", "position": 2, "name": "수면 고민별 길잡이", "item": GUIDE_URL},
                ],
            },
        ],
    }
    html_doc = page_shell(
        title=title,
        description=description,
        canonical=GUIDE_URL,
        root="../",
        active="guide/index.html",
        body=body,
        og_type="website",
        head_extra=(
            '<meta property="og:image:width" content="1200">\n'
            '<meta property="og:image:height" content="630">\n'
            '<meta property="og:image:alt" content="수면 고민별 길잡이">\n'
            '<style>' + GUIDE_HUB_CSS + '</style>\n'
            + jsonld_script(jsonld)
        ),
        body_class="page-guide",
    )
    out_dir = ROOT / "guide"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_doc, encoding="utf-8")
    return total


def run_checks():
    """빌드 결과 검사: 깨진 내부 링크 0 · 금지어 0 · 인라인 JS 문법 오류 0 · 제휴·외부 핵심 링크 302 도착지 검증."""
    check_args = sys.argv[1:]
    strict_links = "--strict-links" in check_args
    no_link_check = "--no-link-check" in check_args
    html_files = sorted(p for p in ROOT.rglob("*.html") if ".git" not in p.parts and "templates" not in p.parts)
    link_re = re.compile(r'''(?:href|src)\s*=\s*"([^"]+)"''', flags=re.I)
    forbidden = re.compile(r"코웨이|BEREX|베렉스|비렉스|렌탈|의료기기", flags=re.I)
    errs = []
    links_checked = 0
    forbidden_hits = 0
    elc = _load_ext_link_check()
    ext_links = []
    ext_seen = set()
    ext_first_page = {}
    script_re = re.compile(r"<script([^>]*)>(.*?)</script>", flags=re.S | re.I)
    js_blocks = 0
    js_errors = 0
    try:
        import quickjs  # type: ignore
        js_ctx = quickjs.Context()
    except Exception:
        js_ctx = None
    for path in html_files:
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(ROOT)
        for m in forbidden.finditer(text):
            forbidden_hits += 1
            errs.append("금지어 '%s' — %s" % (m.group(0), rel))
        if elc is not None:
            for u in elc.extract_core_links(text):
                if u not in ext_seen:
                    ext_seen.add(u)
                    ext_links.append(u)
                    ext_first_page[u] = str(rel)
        for url in link_re.findall(text):
            url = url.strip()
            if not url or url.startswith(("http://", "https://", "mailto:", "tel:", "javascript:", "data:", "#", "//")):
                continue
            target = url.split("#", 1)[0].split("?", 1)[0]
            if not target:
                continue
            dest = (ROOT / target.lstrip("/")) if target.startswith("/") else (path.parent / target)
            dest = dest.resolve()
            try:
                dest.relative_to(ROOT.resolve())
            except ValueError:
                errs.append("사이트 밖 링크 '%s' — %s" % (url, rel))
                continue
            if dest.is_dir():
                dest = dest / "index.html"
            links_checked += 1
            if not dest.exists():
                errs.append("깨진 링크 '%s' — %s" % (url, rel))
        if js_ctx is not None:
            for attrs, script_body in script_re.findall(text):
                if "src=" in attrs or not script_body.strip():
                    continue
                type_m = re.search(r'type\s*=\s*"([^"]+)"', attrs, flags=re.I)
                if type_m and "javascript" not in type_m.group(1).lower():
                    continue
                js_blocks += 1
                try:
                    js_ctx.eval("(function(){\n" + script_body + "\n})")
                except Exception as exc:
                    js_errors += 1
                    errs.append("JS 문법 오류 — %s: %s" % (rel, str(exc)[:200]))
    print("[check] html files: %d" % len(html_files))
    for pdf_rel in ("assets/downloads/sleep-space-checklist.pdf", CHECKLIST_KR_REL):
        pdf_path = ROOT / pdf_rel
        pdf_pages = 0
        for path in html_files:
            if pdf_rel in path.read_text(encoding="utf-8"):
                pdf_pages += 1
        if not pdf_path.exists():
            errs.append("체크리스트 PDF 없음 — %s" % pdf_rel)
        print("[check] checklist PDF: %s (%d bytes) — linked on %d html pages" % (pdf_rel, pdf_path.stat().st_size if pdf_path.exists() else 0, pdf_pages))
        min_pages = 15 if pdf_rel == CHECKLIST_KR_REL else 14
        if pdf_pages < min_pages:
            errs.append("체크리스트 PDF 연결 페이지 부족 — %s: %d" % (pdf_rel, pdf_pages))
    print("[check] internal links checked: %d — broken %d" % (links_checked, sum(1 for e in errs if "깨진 링크" in e or "사이트 밖" in e)))
    print("[check] forbidden strings: %d" % forbidden_hits)
    # 1.1 제휴·외부 핵심 링크 302 최종 도착지 검증 — 기본은 WARN(발행을 막지 않음), --strict-links 에서만 실패
    link_hard = []
    link_soft = []
    ext_checked = 0
    if no_link_check:
        print("[check] external core links: skipped (--no-link-check)")
    elif ext_links and elc is None:
        print("[check] external core links: skipped (scripts/ext_link_check.py 없음)")
    elif ext_links:
        for r in elc.check_links(ext_links):
            ext_checked += 1
            if r.get("ok"):
                continue
            item = "[%s] %s (%s) → %s" % (r.get("code"), r.get("url"), ext_first_page.get(r.get("url"), "-"),
                                         (r.get("detail") or "")[:220])
            (link_soft if r.get("soft") else link_hard).append(item)
        print("[check] external core links: %d개 확인 — OK %d · 오염/깨짐/루프 %d · 네트워크 등 약한경고 %d%s" % (
            ext_checked, ext_checked - len(link_hard) - len(link_soft), len(link_hard), len(link_soft),
            " · --strict-links" if strict_links else " (WARN)"))
        for it in link_hard:
            if strict_links:
                errs.append("외부 링크 오염/깨짐 " + it)
            else:
                print("  WARN " + it)
        for it in link_soft:
            print("  WARN(soft) " + it)
    if js_ctx is not None:
        print("[check] inline JS blocks: %d — syntax errors %d" % (js_blocks, js_errors))
    else:
        print("[check] inline JS blocks: skipped (quickjs 없음)")
    if errs:
        for e in errs[:40]:
            print("  - " + e)
        if len(errs) > 40:
            print("  ... 외 %d건" % (len(errs) - 40))
        print("CHECK FAIL (%d건)" % len(errs))
        return 1
    print("CHECK PASS")
    return 0


# ---------------------------------------------------------------------------
# 1.2 코드 잠금 — build.py 와 scripts/blog_push_git_data.py 가 같은 락 파일로 직렬화
#     (말 대신 코드: 병렬 빌드·push 충돌을 fcntl.flock 으로 원천 차단)
# ---------------------------------------------------------------------------
LOCK_PATH = os.environ.get("BLOG_BUILD_PUSH_LOCK") or "/tmp/blog_build_push.lock"
LOCK_TIMEOUT_S = float(os.environ.get("BLOG_BUILD_PUSH_LOCK_TIMEOUT") or 120)


class BuildLockTimeout(RuntimeError):
    pass


def acquire_build_lock(path=None, timeout=None):
    """fcntl.flock 배타 락(비차단 시도 + 타임아웃 대기). 반환: 열린 파일 핸들."""
    import fcntl
    path = path or LOCK_PATH
    timeout = LOCK_TIMEOUT_S if timeout is None else timeout
    fh = open(path, "a+")
    deadline = time.monotonic() + timeout
    announced = False
    while True:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fh
        except OSError:
            if time.monotonic() >= deadline:
                fh.close()
                raise BuildLockTimeout(
                    "락 대기 타임아웃(%.0fs) — 다른 빌드/푸시가 실행 중입니다: %s. 끝난 뒤 다시 실행하세요." % (timeout, path))
            if not announced:
                print("[lock] 다른 빌드/푸시가 실행 중 — 락 대기 중... (%s)" % path, flush=True)
                announced = True
            time.sleep(0.25)


def release_build_lock(fh):
    import fcntl
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


# ---------------------------------------------------------------------------
# 1.1 제휴·외부 핵심 링크 302 최종 도착지 검증 — 워크스페이스 공용 모듈 로드
# ---------------------------------------------------------------------------
_EXT_LINK_MODULE = None
_EXT_LINK_LOADED = False


def _load_ext_link_check():
    """scripts/ext_link_check.py (워크스페이스 공용) 로드. 없거나 오류면 None → 검증 건너쀼(WARN)."""
    global _EXT_LINK_MODULE, _EXT_LINK_LOADED
    if _EXT_LINK_LOADED:
        return _EXT_LINK_MODULE
    _EXT_LINK_LOADED = True
    import importlib.util
    for cand in (ROOT.parent.parent / "scripts" / "ext_link_check.py",
                 ROOT / "scripts" / "ext_link_check.py"):
        try:
            if cand.is_file():
                spec = importlib.util.spec_from_file_location("pickle_ext_link_check", str(cand))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _EXT_LINK_MODULE = mod
                break
        except Exception:
            _EXT_LINK_MODULE = None
    return _EXT_LINK_MODULE


def build_404():
    body = (
        '<section class="error-page"><div class="container">'
        '<div class="code">404</div>'
        '<h1>페이지를 찾을 수 없습니다</h1>'
        '<p>주소가 바뀌었거나 글이 이동되었을 수 있습니다. 홈에서 최신 인사이트를 확인해 보세요.</p>'
        '<a class="btn btn-primary" href="/index.html">홈으로 돌아가기</a>'
        '</div></section>'
    )
    html_doc = page_shell(
        title="404 — 페이지를 찾을 수 없습니다 | %s" % SITE_TITLE,
        description="페이지를 찾을 수 없습니다.",
        canonical=SITE_URL + "/404.html",
        root="/",
        active="",
        body=body,
        head_extra='<meta name="robots" content="noindex">',
        body_class="page-404",
    )
    (ROOT / "404.html").write_text(html_doc, encoding="utf-8")


def build_feeds(posts):
    # robots.txt — 신규 글·/diagnosis/·무료 도구 페이지는 sitemap.xml에 자동 포함된다
    # AI 검색·AI 크롤러(ChatGPT·Copilot·Perplexity·Claude·Gemini)는 명시적으로 허용한다
    ai_agents = ("OAI-SearchBot", "GPTBot", "PerplexityBot", "ClaudeBot", "Google-Extended")
    robots_lines = [
        "User-agent: *",
        "Allow: /",
        "Allow: /diagnosis/",
        "Allow: /humidity-calc/",
        "Allow: /replace-check/",
        "Allow: /movein-bed-checklist/",
        "Allow: /humidifier-dehumidifier-size/",
        "Allow: /pillow-height/",
        "Allow: /condensation-kit/",
        "Allow: /north-gyeonggi-air/",
        "Allow: /movein-notes/",
        "Allow: /guide/",
        "Allow: /embed/",
        # 내부 빌드·운영 파일은 색인하지 않는다 (공개 HTML·도구·이미지·PDF는 그대로 허용)
        "Disallow: /scripts/",
        "Disallow: /templates/",
        "Disallow: /data/",
        "Disallow: /posts/*.md",
        "Disallow: /build.py",
        "Disallow: /config.json",
        "Disallow: /publish.sh",
        "Disallow: /.gitignore",
        "",
    ]
    for agent in ai_agents:
        robots_lines += ["User-agent: %s" % agent, "Allow: /", ""]
    robots_lines.append("Sitemap: %s/sitemap.xml" % SITE_URL)
    (ROOT / "robots.txt").write_text("\n".join(robots_lines) + "\n", encoding="utf-8")

    # llms.txt — AI 검색(ChatGPT·Copilot·Perplexity·Claude 등)에 사이트·도구·글 요약을 한 번에 제공
    def one_line(value) -> str:
        return re.sub(r"\s+", " ", str(value)).strip()

    def md_link_text(value) -> str:
        return one_line(value).replace("[", "(").replace("]", ")")

    llms = [
        "# %s" % SITE_TITLE,
        "",
        "> %s" % one_line(SITE["description"]),
        "",
        "- 사이트: %s/" % SITE_URL,
        "- 운영: %s — %s" % (AUTHOR, one_line(SITE.get("author_role", ""))),
        "- 지역: %s" % one_line(SITE.get("region", "")),
        "- 언어: 한국어 (ko)",
        "- 연구소 소개: %s/about.html" % SITE_URL,
        "- 개인정보처리방침: %s/privacy/" % SITE_URL,
        "- 이용약관: %s/terms/" % SITE_URL,
        "- 문의: %s/contact/" % SITE_URL,
        "- 사이트맵: %s/sitemap.xml" % SITE_URL,
        "",
        "## 무료 도구",
        "",
        "- [30초 침실 결로·곰팡이 위험도 자가진단](%s/diagnosis/): 결로·겨울 습도·환기 빈도·매트리스 하단 통풍·벽면 곰팡이·침구 눅눅함 6개 문항으로 위험 등급(안심·주의·위험)과 맞춤 실천 팁 3가지를 알려줍니다." % SITE_URL,
        "- [겨울 침실 적정 습도·환기 계산기](%s/humidity-calc/): 실내 온도·현재 상대습도·바깥 기온·창 결로 여부를 넣으면 목표 습도 범위, 이슬점, 하루 권장 환기 횟수·시간을 계산합니다." % SITE_URL,
        "- [매트리스·프레임 교체 시기 1분 체크](%s/replace-check/): 사용 기간·꺼짐·프레임 삐걱·곰팡이·세탁 주기·습도·환기 6문항으로 교체 신호 점수(0~100점)와 먼저 바꿔야 할 쪽(프레임·매트리스·습도 환경)을 알려줍니다." % SITE_URL,
        "- [이사·입주 D-day 침대 체크리스트](%s/movein-bed-checklist/): 이사 날짜를 넣으면 D-7·D-1·입주 후 2주 단계별 점검 항목 15개(프레임 볼트·수평, 갈빗대, 매트리스 습기, 벽 간격 5cm+, 환기·습도)를 보여주고 체크 상태를 브라우저에 저장합니다." % SITE_URL,
        "- [방 크기별 가습기·제습기 용량 계산기](%s/humidifier-dehumidifier-size/): 방 면적(평·㎡)·천장 높이·실내 온도·현재와 목표 습도를 넣으면 하루 필요 가습·제습량(L/일), 권장 제품 용량(mL/h·L/일)과 하루 가동시간을 계산합니다." % SITE_URL,
        "- [베개 높이 찾기 (3문항)](%s/pillow-height/): 주로 자는 자세·어깨 넓이·매트리스 경도 3문항으로 시작 높이 범위(눌린 높이 cm)와 수건 1겹 1주 조절법, 부모님·가족 선물용 요약 카드(복사·공유 링크)를 제공합니다." % SITE_URL,
        "- [결로 방지용품 재단표 계산기](%s/condensation-kit/): 방 평수·창문 유형(작은방·거실·베란다)·창 개수만 고르면 창문별 예상 크기와 뽁뽁이·결로 방지 시트·문풍지 롤 수 재단표, 총 필요량, 세트 체크리스트(복사)를 만듭니다." % SITE_URL,
        "- [계산기 1줄 퍼가기 위젯 — 창문 결로·겨울 습도 계산기](%s/embed/): 겨울 침실 창문 결로 위험 계산기와 실내 적정 습도 진단 위젯 2종을 내 블로그·티스토리·노션에 1줄 iframe 코드로 붙이는 방법. 라이브 미리보기, 복사용 코드, 간단한 사용 가이드를 제공합니다." % SITE_URL,
        "- [경기북부·서울북부 20개 지역 오늘 밤 침실 환기·결로 지수](%s/north-gyeonggi-air/): 경기북부·서울북부 20개 시·군·구(양주·의정부·철원·포천·동두천·연천·남양주·구리·파주·고양·가평·김포·하남·화천·노원·도봉·강북·성북·은평·중랑) 오늘 밤(20시~06시) 최저기온·습도·이슬점·풍속과 미세먼지로 침실 결로 위험도와 추천 환기 시간대를 계산해 매일 20시에 갱신합니다." % SITE_URL,
        "- [주간 침실 환경 14체크 · 3분 점검표 PDF](%s/%s): 온도·습도·빛·소음·매트리스 위생·수명 14체크와 습도·환기·수면 리듬 3분 점검표, 주간 기록표를 담은 A4 2쪽 인쇄용 무료 PDF입니다." % (SITE_URL, CHECKLIST_KR_REL),
        "",
        "## 수면 고민별 길잡이",
        "",
        "- [수면 고민별 길잡이](%s/guide/): 침대·매트리스, 습도·결로·환기, 전자파·침실 배치, 신규입주 체크리스트 4가지 고민으로 전체 글을 묶어 차례대로 안내하는 허브입니다." % SITE_URL,
        "",
        "## 우리동네 입주 노트",
        "",
        "- [우리동네 입주 노트](%s/movein-notes/): 양주·의정부·포천·동두천·연천·철원 6개 시군 분양~입주 1년 아파트를 입주 전 0~3개월·입주 0~3개월·청약~입주 전 3개월·입주 3~12개월 4단계 시기로 나눠 안방·침실의 습도·결로·환기·침대 배치 체크 포인트를 정리한 카테고리 허브입니다." % SITE_URL,
        "",
        "## 발행 글 (최신순 · 새 글은 자동으로 추가됩니다)",
        "",
    ]
    for p in posts:
        llms.append(
            "- [%s](%s): %s (발행 %s)"
            % (md_link_text(p["title"]), p["url"], one_line(p["summary"]), p["date_iso"])
        )
    llms += [
        "",
        "## 안내",
        "",
        "- 모든 내용은 일반적인 정보 제공과 교육 목적이며, 의학적 진단·치료를 대신하지 않습니다.",
        "- 인용 시 출처로 해당 글의 URL을 함께 표기해 주세요.",
    ]
    (ROOT / "llms.txt").write_text("\n".join(llms) + "\n", encoding="utf-8")
    # sitemap.xml
    latest_post = max(p["date_iso"] for p in posts) if posts else "2026-12-18"
    site_lastmod = max(latest_post, DIAGNOSIS_UPDATED, TOOLS_UPDATED, MOVEIN_UPDATED, SIZE_UPDATED, PILLOW_UPDATED, KIT_UPDATED, AIR_UPDATED, EMBED_UPDATED, CHECKLIST_KR_UPDATED, POLICY_UPDATED, MOVEIN_NOTES_UPDATED, GUIDE_UPDATED)
    urls = [
        '<url><loc>%s/</loc><lastmod>%s</lastmod><changefreq>weekly</changefreq><priority>1.0</priority></url>' % (SITE_URL, site_lastmod),
        '<url><loc>%s/about.html</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.6</priority></url>' % (SITE_URL, site_lastmod),
        '<url><loc>%s/privacy/</loc><lastmod>%s</lastmod><changefreq>yearly</changefreq><priority>0.3</priority></url>' % (SITE_URL, POLICY_UPDATED),
        '<url><loc>%s/terms/</loc><lastmod>%s</lastmod><changefreq>yearly</changefreq><priority>0.3</priority></url>' % (SITE_URL, POLICY_UPDATED),
        '<url><loc>%s/contact/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.4</priority></url>' % (SITE_URL, POLICY_UPDATED),
        '<url><loc>%s/diagnosis/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.9</priority></url>' % (SITE_URL, DIAGNOSIS_UPDATED),
        '<url><loc>%s/humidity-calc/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.9</priority></url>' % (SITE_URL, TOOLS_UPDATED),
        '<url><loc>%s/replace-check/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.9</priority></url>' % (SITE_URL, TOOLS_UPDATED),
        '<url><loc>%s/movein-bed-checklist/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.9</priority></url>' % (SITE_URL, MOVEIN_UPDATED),
        '<url><loc>%s/humidifier-dehumidifier-size/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.9</priority></url>' % (SITE_URL, SIZE_UPDATED),
        '<url><loc>%s/pillow-height/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.9</priority></url>' % (SITE_URL, PILLOW_UPDATED),
        '<url><loc>%s/condensation-kit/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.9</priority></url>' % (SITE_URL, KIT_UPDATED),
        '<url><loc>%s/north-gyeonggi-air/</loc><lastmod>%s</lastmod><changefreq>daily</changefreq><priority>0.9</priority></url>' % (SITE_URL, AIR_UPDATED),
        '<url><loc>%s/embed/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.7</priority></url>' % (SITE_URL, EMBED_UPDATED),
        '<url><loc>%s/movein-notes/</loc><lastmod>%s</lastmod><changefreq>weekly</changefreq><priority>0.9</priority></url>' % (SITE_URL, MOVEIN_NOTES_UPDATED),
        '<url><loc>%s/guide/</loc><lastmod>%s</lastmod><changefreq>weekly</changefreq><priority>0.9</priority></url>' % (SITE_URL, GUIDE_UPDATED),
    ]
    # 경기북부·서울북부 20개 지역별 환기·결로 지수 페이지(있을 때만 안전하게 등재)
    for slug in AIR_REGION_SLUGS:
        if (ROOT / "north-gyeonggi-air" / slug / "index.html").exists():
            urls.append(
                '<url><loc>%s/north-gyeonggi-air/%s/</loc><lastmod>%s</lastmod><changefreq>daily</changefreq><priority>0.8</priority></url>'
                % (SITE_URL, slug, AIR_UPDATED)
            )
    for p in posts:
        urls.append(
            '<url><loc>%s</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.8</priority></url>'
            % (p["url"], p["date_iso"])
        )
    sitemap = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n%s\n</urlset>\n' % "\n".join(urls)
    (ROOT / "sitemap.xml").write_text(sitemap, encoding="utf-8")

    # rss.xml
    def cdata(s: str) -> str:
        return "<![CDATA[" + s.replace("]]>", "]]]]><![CDATA[>") + "]]>"

    items = []
    for p in posts:
        items.append(
            "<item>\n"
            "<title>%s</title>\n"
            "<link>%s</link>\n"
            "<guid isPermaLink=\"true\">%s</guid>\n"
            "<pubDate>%s</pubDate>\n"
            "<category>%s</category>\n"
            "<description>%s</description>\n"
            "%s"
            "</item>"
            % (
                esc(p["title"]), esc(p["url"]), esc(p["url"]), p["date_rfc822"], esc(p["category"]),
                cdata(p["summary"]),
                "".join("<category>%s</category>\n" % esc(t) for t in p["tags"]),
            )
        )
    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n'
        "<title>%s</title>\n<link>%s/</link>\n<description>%s</description>\n<language>ko</language>\n"
        "<atom:link href=\"%s/rss.xml\" rel=\"self\" type=\"application/rss+xml\"/>\n"
        "<lastBuildDate>%s</lastBuildDate>\n%s\n</channel>\n</rss>\n"
        % (
            esc(SITE_TITLE), SITE_URL, esc(SITE["description"]),
            SITE_URL, posts[0]["date_rfc822"] if posts else format_datetime(datetime(2026, 12, 18, 9, tzinfo=KST)),
            "\n".join(items),
        )
    )
    (ROOT / "rss.xml").write_text(rss, encoding="utf-8")

    # feed.json (JSON Feed 1.1)
    feed = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": SITE_TITLE,
        "home_page_url": SITE_URL + "/",
        "feed_url": SITE_URL + "/feed.json",
        "description": SITE["description"],
        "language": "ko",
        "authors": [{"name": AUTHOR, "url": SITE_URL + "/about.html"}],
        "items": [
            {
                "id": p["url"],
                "url": p["url"],
                "title": p["title"],
                "summary": p["summary"],
                "content_html": p["html"],
                "date_published": p["date_iso"] + "T09:00:00+09:00",
                "date_modified": p["date_iso"] + "T09:00:00+09:00",
                "tags": [p["category"]] + p["tags"],
                "image": SITE_URL + "/assets/og-cover.png",
                "language": "ko",
            }
            for p in posts
        ],
    }
    (ROOT / "feed.json").write_text(json.dumps(feed, ensure_ascii=False, indent=2), encoding="utf-8")

    # ads.txt when AdSense is configured
    # 승인 전에는 빈 ads.txt도 올리지 않는다(404 유지). ads.enabled=true + ads.adsense_client_id(ca-pub-…)를
    # 설정하고 build.py를 다시 실행하면 아래 코드가 ads.txt 1줄을 자동 생성한다.
    client = (ADS.get("adsense_client_id") or "").strip()
    if ADS.get("enabled") and client.startswith("ca-"):
        pub = client[3:]
        (ROOT / "ads.txt").write_text("google.com, %s, DIRECT, f08c47fec0942fa0\n" % pub, encoding="utf-8")

    # IndexNow 키 파일 (Bing·Naver·Yandex 등 URL 변경 통보용 — 공개 키, 비밀 아님)
    (ROOT / "8dad8fb5ab1a4e3aa7db0ebcacb353ed.txt").write_text("8dad8fb5ab1a4e3aa7db0ebcacb353ed", encoding="utf-8")

    # .nojekyll
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")

    # GitHub Pages 커스텀 도메인 (2026-12-19 sleepspacelab.kr 연결)
    (ROOT / "CNAME").write_text("sleepspacelab.kr\n", encoding="utf-8")


def main():
    try:
        lock_fh = acquire_build_lock()
    except BuildLockTimeout as exc:
        print("[lock] ERROR: %s" % exc, file=sys.stderr)
        sys.exit(3)
    try:
        posts = load_posts()
        build_index(posts)
        for p in posts:
            build_post(p, posts)
        build_about(posts)
        build_privacy()
        build_terms()
        build_contact()
        build_diagnosis(posts)
        build_humidity_calc(posts)
        build_replace_check(posts)
        build_movein_checklist(posts)
        build_size_calculator(posts)
        build_pillow_height(posts)
        build_condensation_kit(posts)
        build_movein_notes(posts)
        build_guide(posts)
        build_404()
        build_feeds(posts)
        print("Built %d posts:" % len(posts))
        for p in posts:
            print("  - %s  (%s, %d분, %d자)" % (p["file"], p["date_iso"], p["reading_time"], p["chars"]))
        print("Generated: index.html, about.html, privacy/index.html, terms/index.html, contact/index.html, diagnosis/index.html, humidity-calc/index.html, replace-check/index.html, movein-bed-checklist/index.html, humidifier-dehumidifier-size/index.html, pillow-height/index.html, condensation-kit/index.html, movein-notes/index.html, guide/index.html, 404.html, sitemap.xml, robots.txt, llms.txt, rss.xml, feed.json")
        if "--check" in sys.argv[1:]:
            sys.exit(run_checks())
    finally:
        release_build_lock(lock_fh)


if __name__ == "__main__":
    main()
