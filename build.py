#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
박상면의 수면·공간환경 연구소 — static site generator (Python standard library only)

사용법:
    python3 build.py            # posts/*.md 를 읽어 정적 사이트 전체를 다시 생성
    python3 build.py --check    # 빌드 후 결과 파일 목록과 요약만 출력

자동화 흐름:
    1) posts/ 폴더에 새 마크다운 글을 추가 (front matter: title, date, category, tags, summary ...)
    2) python3 build.py
    3) git add -A && git commit -m "..." && git push   (또는 ./publish.sh "메시지")
"""

from __future__ import annotations

import html
import json
import math
import re
import sys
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
ADS = CONFIG.get("ads", {})
ABOUT = CONFIG.get("about", {})
FOOTER = CONFIG.get("footer", {})

SITE_URL = SITE["url"].rstrip("/")
SITE_TITLE = SITE["title"]
AUTHOR = SITE["author"]
KST = timezone(timedelta(hours=9))
BUILD_YEAR = 2026

# 카테고리별 커버(표지) 색상 — 새 카테고리를 추가하면 여기에 색을 지정하세요.
CATEGORY_STYLE = {
    "침대 구조": {"slug": "frame", "a": "#1f5b4f", "b": "#10332c", "glow": "rgba(120, 200, 170, .30)", "label": "FRAME & AIR"},
    "침실 공기": {"slug": "air", "a": "#35688a", "b": "#17364d", "glow": "rgba(140, 190, 230, .28)", "label": "AIR QUALITY"},
    "전자파·배치": {"slug": "emf", "a": "#8a5a2b", "b": "#422811", "glow": "rgba(240, 190, 120, .28)", "label": "EMF & LAYOUT"},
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

TOPIC_ICONS = {"침대 구조": ICON_TOPIC_FRAME, "침실 공기": ICON_TOPIC_AIR, "전자파·배치": ICON_TOPIC_EMF}
TOPIC_DESCRIPTIONS = {
    "침대 구조": "프레임 수평과 통기성, 갈빗대·저상형·통MDF 구조 비교, 매트리스 아래에서 벌어지는 일.",
    "침실 공기": "침실 습도 45~55%, 온도 20~22℃, TVOC·초미세먼지·집먼지진드기 관리의 숫자.",
    "전자파·배치": "전자파 인체보호기준 대비 측정값, 돌침대와 라돈, 전자기기를 베개에서 얼마나 멀리 둘까.",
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
        alt, url = m.group(1), m.group(2)
        return '<img src="%s" alt="%s" loading="lazy">' % (url, alt)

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
        text_only = plain_text(body)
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
        return "<!-- AdSense: config.json의 ads.enabled=true, ads.adsense_client_id 설정 시 자동 삽입됩니다 -->"
    return (
        '<meta name="google-adsense-account" content="%s">\n'
        '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=%s" crossorigin="anonymous"></script>'
        % (esc(client), esc(client))
    )


def ad_slot(position: str) -> str:
    client = (ADS.get("adsense_client_id") or "").strip()
    if not ADS.get("enabled") or not client:
        return "<!-- ad-slot:%s — config.json ads.enabled=true / ads.adsense_client_id 설정 시 자동 활성화 -->" % position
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
    if email:
        partner_link = '<a href="mailto:%s">광고·제휴 문의</a>' % esc(email)
    else:
        partner_link = '<button type="button" class="linklike" data-cta-open="partner">광고·제휴 문의</button>'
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
        '<li><a href="%sabout.html">연구소 소개</a></li>'
        '</ul></div>'
        '<div class="footer-col"><h3>구독 · 문의</h3><ul>'
        '<li><a href="%srss.xml">RSS 구독</a></li>'
        '<li><a href="%sfeed.json">JSON Feed</a></li>'
        '<li><a href="%ssitemap.xml">사이트맵</a></li>'
        '%s'
        '<li>%s</li>'
        '</ul></div>'
        '</div>'
        '<div class="container footer-bottom">'
        '<p>%s</p>'
        '<p class="copyright">© %d %s. All rights reserved.</p>'
        '</div></footer>'
        % (
            root, ICON_BRAND, esc(SITE_TITLE), esc(SITE["tagline"]), esc(SITE["description"]),
            esc(SITE.get("region", "")),
            root, root, root, root,
            root, root, root,
            ("<li>%s</li>" % cta_link) if cta_link else "",
            partner_link,
            esc(FOOTER.get("disclaimer", "")), year, esc(FOOTER.get("copyright", SITE_TITLE)),
        )
    )


def cta_dialog_html() -> str:
    pending = CTA.get("pending_message", "신청 페이지를 준비하고 있습니다.")
    hint = CTA.get("pending_hint", "")
    partner_text = "광고·제휴 문의 채널을 준비하고 있습니다. 곧 이메일 또는 문의 폼이 연결됩니다."
    return (
        '<dialog id="ctaDialog" class="cta-dialog">'
        '<div class="cta-dialog-inner">'
        '<button type="button" class="dialog-close" data-dialog-close aria-label="닫기">×</button>'
        '<div data-dialog-panel="cta">'
        '<span class="eyebrow">준비 중</span>'
        '<h2>%s</h2>'
        '<p>%s</p>'
        '<p class="small">%s</p>'
        '%s'
        '</div>'
        '<div data-dialog-panel="partner" hidden>'
        '<span class="eyebrow">광고 · 제휴</span>'
        '<h2>광고·제휴 문의</h2>'
        '<p>%s</p>'
        '</div>'
        '<div class="dialog-actions"><button type="button" class="btn btn-ghost btn-sm" data-dialog-close>확인</button></div>'
        '</div></dialog>'
        % (
            esc(CTA.get("title", "")), esc(pending), esc(CTA.get("note", "")),
            ('<p class="dialog-hint">%s</p>' % esc(hint)) if hint else "",
            esc(partner_text),
        )
    )


def cta_banner_html() -> str:
    if not CTA.get("enabled", True):
        return ""
    label = esc(CTA.get("button_label", "상담·무료 정밀진단 문의"))
    if CTA.get("url"):
        action = '<a class="btn btn-cta" href="%s" target="_blank" rel="noopener">%s %s</a>' % (esc(CTA["url"]), label, ICON_ARROW)
        sub = "새 창에서 신청서가 열립니다"
    else:
        action = '<button type="button" class="btn btn-cta" data-cta-open="cta">%s %s</button>' % (label, ICON_ARROW)
        sub = "곧 온라인 신청서가 연결됩니다"
    return (
        '<section class="cta-banner" aria-label="%s">'
        '<div class="cta-inner">'
        '<div class="cta-copy">'
        '<span class="cta-eyebrow">%s</span>'
        '<h2>%s</h2>'
        '<p>%s</p>'
        '<p class="cta-note">%s</p>'
        '</div>'
        '<div class="cta-action">%s<span class="cta-sub">%s</span></div>'
        '</div></section>'
        % (
            esc(CTA.get("eyebrow", "무료 수면·공간 정밀진단")), esc(CTA.get("eyebrow", "")), esc(CTA.get("title", "")),
            esc(CTA.get("body", "")), esc(CTA.get("note", "")), action, esc(sub),
        )
    )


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
        "body_class": esc(body_class),
    }
    return fill_template(render_template("base.html"), mapping)


def jsonld_script(data: dict) -> str:
    return '<script type="application/ld+json">%s</script>' % json.dumps(data, ensure_ascii=False, indent=2)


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

    hero = (
        '<section class="hero">'
        '<div class="container hero-inner">'
        '<div class="hero-copy">'
        '<span class="eyebrow">수면 환경 · 공간 컨설팅 인사이트</span>'
        '<h1>잠은 침대가 아니라<br><em>공간</em>에서 결정됩니다</h1>'
        '<p class="lead">%s</p>'
        '<div class="hero-actions">'
        '<a class="btn btn-primary" href="#posts">최신 인사이트 읽기 %s</a>'
        '<button type="button" class="btn btn-ghost" data-cta-open="cta">무료 정밀진단 문의</button>'
        '</div>'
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
            esc(SITE["description"]), ICON_ARROW,
            ICON_PIN, esc(SITE.get("region", "")), ICON_CAL, "%s 기준" % BUILD_YEAR, ICON_CLOCK, "글 3편 · 무료 정밀진단",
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
        '<section class="section" id="posts"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">INSIGHTS</span><h2>최신 수면·공간 인사이트</h2>'
        '<p>매트리스보다 먼저 봐야 할 프레임, 아이 방의 습도와 공기질, 침실 전자파 배치까지 — 측정 기준과 함께 정리했습니다.</p></div></div>'
        '%s'
        '<div class="filter-bar" id="tagFilter" role="group" aria-label="주제·태그로 글 거르기">%s</div>'
        '<div class="card-grid%s" id="postGrid">%s</div>'
        '<p class="empty-note" id="emptyNote">선택한 주제의 글이 아직 없습니다. 다른 주제를 눌러 보세요.</p>'
        '</div></section>'
        '<section class="section section--alt" id="topics"><div class="container">'
        '<div class="section-head"><div><span class="eyebrow">TOPICS</span><h2>주제별로 찾아보기</h2>'
        '<p>수면 환경을 구성하는 세 가지 축 — 침대 구조, 침실 공기, 전자파와 배치.</p></div></div>'
        '<div class="topic-grid">%s</div>'
        '</div></section>'
        '<section class="section" id="about"><div class="container about-preview">'
        '<div><span class="eyebrow">ABOUT THE LAB</span><h2>%s</h2><p>%s</p><p>%s</p>'
        '<a class="read-more" href="about.html">연구소 소개 자세히 보기 %s</a></div>'
        '<div class="principle-list">%s</div>'
        '</div></section>'
        '<section class="section section--alt"><div class="container container--narrow">%s</div></section>'
        % (
            featured_card_html(featured) if featured else "",
            "".join(chips), " card-grid--two" if len(rest) <= 2 else "", cards, "".join(topic_cards),
            esc(ABOUT.get("title", "")), esc(ABOUT.get("lead", "")), esc((ABOUT.get("paragraphs") or [""])[0]),
            ICON_ARROW, principles, cta_banner_html(),
        )
    )

    jsonld = {
        "@context": "https://schema.org",
        "@type": "Blog",
        "name": SITE_TITLE,
        "description": SITE["description"],
        "url": SITE_URL + "/",
        "inLanguage": "ko",
        "author": {"@type": "Person", "name": AUTHOR},
        "publisher": {"@type": "Organization", "name": SITE_TITLE, "logo": {"@type": "ImageObject", "url": SITE_URL + "/assets/favicon.svg"}},
        "blogPost": [
            {"@type": "BlogPosting", "headline": p["title"], "url": p["url"], "datePublished": p["date_iso"], "author": {"@type": "Person", "name": AUTHOR}}
            for p in posts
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
        head_extra=jsonld_script(jsonld),
        body_class="page-home",
    )
    (ROOT / "index.html").write_text(html_doc, encoding="utf-8")
    return featured, rest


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

    content = post["html"].replace("<!--AD_SLOT:in_article-->", ad_slot("in_article")).replace("<!--AD_SLOT:below_post-->", "")
    content = content.replace("<!--AD_SLOT:below_post-->", "")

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

    related_posts = [p for p in posts if p["slug"] != post["slug"]][:2]
    related = ""
    if related_posts:
        related = (
            '<section class="related"><h2>이어서 읽을 인사이트</h2><div class="card-grid">%s</div></section>'
            % "".join(post_card_html(p, root) for p in related_posts)
        )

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
        '%s%s%s%s%s'
        '</div>'
        '<aside class="toc-aside">%s</aside>'
        '</div></div></div>'
        % (
            breadcrumb, header, toc_mobile, content,
            post_tags_html(post, root, as_links=True),
            share_row,
            cta_banner_html(),
            ad_slot("below_post"),
            author_box,
            prev_next,
            related,
            toc_aside,
        )
    )

    jsonld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "mainEntityOfPage": {"@type": "WebPage", "@id": post["url"]},
        "headline": post["title"],
        "description": post["summary"],
        "datePublished": post["date_iso"] + "T09:00:00+09:00",
        "dateModified": post["date_iso"] + "T09:00:00+09:00",
        "inLanguage": "ko",
        "articleSection": post["category"],
        "keywords": ", ".join(post["tags"]),
        "wordCount": post["chars"],
        "author": {"@type": "Person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
        "publisher": {"@type": "Organization", "name": SITE_TITLE, "logo": {"@type": "ImageObject", "url": SITE_URL + "/assets/favicon.svg"}},
        "image": SITE_URL + "/assets/og-cover.png",
    }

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
            % (post["date_iso"], esc(post["category"]),
               "".join('<meta property="article:tag" content="%s">\n' % esc(t) for t in post["tags"]))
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
        '<section class="section section--alt" style="padding-top:0;border-top:none"><div class="container container--narrow">%s</div></section>'
        % (
            esc(ABOUT.get("eyebrow", "ABOUT")), esc(ABOUT.get("title", "")), esc(ABOUT.get("lead", "")),
            paragraphs, principles, esc(AUTHOR[0]), esc(AUTHOR), esc(SITE.get("author_role", "")), esc(SITE.get("region", "")),
            cta_banner_html(),
        )
    )
    jsonld = {
        "@context": "https://schema.org", "@type": "AboutPage",
        "name": "연구소 소개 — " + SITE_TITLE, "url": SITE_URL + "/about.html",
        "inLanguage": "ko", "mainEntity": {"@type": "Person", "name": AUTHOR, "url": SITE_URL + "/about.html"},
    }
    html_doc = page_shell(
        title="연구소 소개 | %s" % SITE_TITLE,
        description=ABOUT.get("lead", SITE["description"]),
        canonical=SITE_URL + "/about.html",
        root="",
        active="about.html",
        body=body,
        head_extra=jsonld_script(jsonld),
        body_class="page-about",
    )
    (ROOT / "about.html").write_text(html_doc, encoding="utf-8")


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
    # robots.txt
    (ROOT / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % SITE_URL, encoding="utf-8"
    )
    # sitemap.xml
    urls = [
        '<url><loc>%s/</loc><lastmod>%s</lastmod><changefreq>weekly</changefreq><priority>1.0</priority></url>' % (SITE_URL, max(p["date_iso"] for p in posts) if posts else "2026-12-18"),
        '<url><loc>%s/about.html</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq><priority>0.6</priority></url>' % (SITE_URL, max(p["date_iso"] for p in posts) if posts else "2026-12-18"),
    ]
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
    client = (ADS.get("adsense_client_id") or "").strip()
    if ADS.get("enabled") and client.startswith("ca-"):
        pub = client[3:]
        (ROOT / "ads.txt").write_text("google.com, %s, DIRECT, f08c47fec0942fa0\n" % pub, encoding="utf-8")

    # .nojekyll
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")


def main():
    posts = load_posts()
    build_index(posts)
    for p in posts:
        build_post(p, posts)
    build_about(posts)
    build_404()
    build_feeds(posts)
    print("Built %d posts:" % len(posts))
    for p in posts:
        print("  - %s  (%s, %d분, %d자)" % (p["file"], p["date_iso"], p["reading_time"], p["chars"]))
    print("Generated: index.html, about.html, 404.html, sitemap.xml, robots.txt, rss.xml, feed.json")


if __name__ == "__main__":
    main()
