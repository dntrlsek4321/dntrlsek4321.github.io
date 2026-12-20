# 박상면의 수면·공간환경 연구소

> 습도·전자파·수평·프레임·슬립테크 인사이트 — GitHub Pages 정적 블로그

- **라이브 주소:** https://sleepspacelab.kr/
- **리포지토리:** https://github.com/dntrlsek4321/dntrlsek4321.github.io
- **운영:** 박상면 (경기 북부 의정부·양주·포천 수면·공간환경 진단)

Jekyll이나 별도 프레임워크 없이 **Python 표준 라이브러리만으로 동작하는 정적 사이트 생성기(`build.py`)** 로 만든 블로그입니다. `posts/*.md` 에 글을 추가하고 `python3 build.py` 를 실행하면 정적 HTML, RSS, 사이트맵, JSON 피드가 한 번에 생성됩니다.

---

## 폴더 구조

```
.
├── config.json          # 사이트·CTA(구글폼)·광고 슬롯 설정 (한 곳에서 관리)
├── build.py             # 정적 사이트 빌더 (외부 패키지 불필요)
├── publish.sh           # 빌드 + 커밋 + 푸시 한 번에
├── posts/
│   ├── *.md             # 글 원본 (마크다운 + front matter)
│   └── *.html           # build.py 가 생성하는 결과물 (직접 수정하지 않음)
├── templates/base.html  # 공통 HTML 껍데기
├── assets/              # style.css, app.js, favicon.svg, og-cover.png
├── scripts/make_og.py   # OG 대표 이미지 생성 스크립트 (선택)
├── index.html           # 홈 (생성물)
├── about.html           # 연구소 소개 (생성물)
├── 404.html             # 404 페이지 (생성물)
├── sitemap.xml, robots.txt, llms.txt, rss.xml, feed.json   # 생성물 (llms.txt = AI 검색용 사이트·도구·글 요약, 새 글마다 자동 갱신)
└── .nojekyll            # GitHub Pages Jekyll 비활성화
```

## 새 글 발행하기 (3단계)

1. `posts/` 에 `YYYY-MM-DD-영문슬러그.md` 파일을 만든다. (예: `posts/2026-12-20-bedroom-light.md`)
2. 파일 맨 위에 front matter를 적고, 본문을 마크다운으로 쓴다.

```markdown
---
title: "글 제목"
date: 2026-12-20
category: "침실 공기"        # "침대 구조" / "침실 공기" / "전자파·배치" 중 선택 (새 카테고리는 build.py의 CATEGORY_STYLE에 추가)
tags: ["습도", "환기", "아이 방"]
summary: "목록·검색·SNS에 보이는 한두 문장 요약."
featured: false              # true면 홈 대표 글로 노출
cover_no: "04"
cover_word: "환기와 습도"     # 홈 카드 표지 문구
order: 4                     # 같은 날짜 글의 정렬 순서 (클수록 먼저)
---

> [!NOTE] 이 글에서 다루는 것
> 요약 콜아웃.

본문 마크다운...
```

3. 빌드하고 배포한다.

```bash
python3 build.py
./publish.sh "post: 새 글 제목"
```

`publish.sh` 는 `build.py` 실행 → `git add -A` → 커밋 → `git push` 까지 한 번에 처리합니다. 평소에는 `python3 build.py` 로 충분합니다.

### 마크다운 문법 요약 (build.py 지원 범위)

- 제목 `##`, `###`, `####` — 자동으로 목차(TOC)와 `id` 가 생성됩니다.
- **굵게** `**텍스트**`, *기울임* `*텍스트*`, ==형광펜== `==텍스트==`, `코드`, [링크](https://…)
- 목록 `- 항목`, 번호 목록 `1. 항목`, 체크리스트 `- [ ] 항목` / `1. [ ] 항목` (`.checklist` 스타일)
- 표: 표준 마크다운 표 (`| 제목 | … |` + `| --- |`)
- 콜아웃: `> [!NOTE] 제목`, `> [!TIP]`, `> [!WARN]`, `> [!CHECK]`
- 인포그래픽 등 HTML: `<figure class="infographic"><svg …>…</svg><figcaption>…</figcaption></figure>`, `<div class="stat-grid">`, `<div class="faq">` — **빈 줄 없이 한 덩어리로** 적습니다.
- 광고 슬롯 위치 지정: 본문에 `<!--AD_SLOT:in_article-->` 한 줄 (설정 활성화 시 자동 치환)
- SVG 색상은 CSS 변수(`var(--ig-accent)`, `var(--ig-warm)` 등)를 사용하면 다크 모드에서도 자동으로 맞춰집니다.

## config.json — 자주 바꾸는 설정

| 키 | 설명 |
| --- | --- |
| `site.*` | 블로그 이름, 부제, 소개, 주소, 작성자, 지역 |
| `cta.url` | 모든 CTA 버튼이 연결되는 신청 링크. **현재 실제 구글폼 URL이 연결되어 있습니다.** 링크를 바꾸면 `python3 build.py` 후 전체 페이지에 반영됩니다. |
| `cta.button_label` | CTA 버튼 문구 |
| `cta.title` / `cta.body` / `cta.note` | CTA 배너 문구 |
| `ads.enabled` | `true` + 아래 `adsense_client_id` 설정 시 AdSense 자동 삽입 |
| `ads.adsense_client_id` | 예: `ca-pub-1234567890123456` |
| `ads.slots.in_article` / `below_post` / `sidebar` | AdSense 광고 단위 슬롯 ID |

### Google AdSense 나중에 켜는 법

1. `config.json` 의 `ads.enabled` 를 `true`, `ads.adsense_client_id` 에 `ca-pub-…` 를 넣습니다.
2. `ads.slots` 에 광고 단위 슬롯 번호를 넣습니다.
3. `python3 build.py` → `./publish.sh "ads: AdSense 슬롯 활성화"`

`build.py` 가 모든 페이지 `<head>` 에 AdSense 스크립트를 자동 삽입하고, `ads.txt` 도 생성합니다. 슬롯 설정 전에는 HTML 주석(`<!-- ad-slot:… -->`)만 남고 화면에는 아무것도 보이지 않습니다.

## 콘텐츠 원칙

- **개인정보 0:** 고객 실명·연락처·차량번호·주소 등 고객 정보는 절대 넣지 않습니다.
- **브랜드 리스크 0:** 특정 회사의 영업·할인·렌탈 판매 문구, 렌탈·구매 비교나 금액·비용·가격 언급, 브랜드 사칭은 넣지 않습니다. 일반적인 수면 환경·공간 컨설팅 인사이트로 씁니다.
- **과장·단정 금지:** 의학적 진단·치료를 대신하지 않는다는 안내를 유지하고, 수치는 기준과 출처를 함께 적습니다.

## GitHub Pages

- 저장소 Settings → Pages: `main` 브랜치 `/ (root)` 배포
- `.nojekyll` 이 있어 Jekyll 빌드를 거치지 않고 정적 파일을 그대로 서빙합니다.
- 한글 경로/파일명 없이 ASCII 슬러그를 사용합니다.

## 트러블슈팅

- **빌드 오류:** `python3 build.py` 를 실행해 메시지를 확인합니다. front matter의 따옴표(`"…"`)가 빠지지 않았는지 봅니다.
- **글 순서:** 같은 날짜 글이면 front matter의 `order` 값이 클수록 먼저 노출됩니다.
- **목차가 이상할 때:** 제목에 `**` 같은 마크다운 기호를 쓰면 목차에서 제거됩니다.
- **푸시 권한:** `gh auth status` 로 GitHub 연결 상태를 확인합니다.
