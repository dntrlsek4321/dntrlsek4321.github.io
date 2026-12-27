/*!
 * ShareCard Kit v1.0.0
 * 공유용 진단 카드 1장 — 1080×1080 PNG, 순수 브라우저 Canvas.
 *
 * - 서버 0 · 외부 CDN 0 · 외부 요청 0 (폰트도 시스템 폰트만 사용)
 * - 템플릿 5종: pillow(베개 높이) · condensation(결로 재단표) · shift(휴무일 달력) · humidity(EN/JA 습도·환기) · nightair(경기 북부 밤 환기·결로 지수)
 * - navigator.share({files}) 지원 시 네이티브 공유 → 미지원/실패 시 <a download> PNG 저장
 *   → iOS/인앱 웹뷰에서는 "길게 눌러 저장" 안내 모달
 *
 * 사용법
 *   <script src="./share-card.js"></script>
 *   ShareCard.share('pillow', { position:'side', shoulder:'mid', mattress:'mid' }, { lang:'ko' });
 *   var r = ShareCard.render('pillow', {...}, { lang:'ko' }); // { canvas, model, layout }
 *   var url = ShareCard.toDataURL('humidity', { indoorC:20, rh:55, outdoorC:5 }, { lang:'en' });
 *
 * 전역: window.ShareCard (CommonJS 환경에서는 module.exports)
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ShareCard = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var VERSION = '1.0.0';
  var SIZE = 1080;
  var PAD = 72;
  var CONTENT_W = SIZE - PAD * 2; // 936

  var TEMPLATES = ['pillow', 'condensation', 'shift', 'humidity', 'nightair'];
  var TEMPLATE_LANGS = {
    pillow: ['ko'],
    condensation: ['ko'],
    shift: ['ko'],
    humidity: ['en', 'ja'],
    nightair: ['ko']
  };

  /* ======================================================================
   * 1. 작은 유틸
   * ==================================================================== */

  function assign(target) {
    for (var i = 1; i < arguments.length; i++) {
      var src = arguments[i];
      if (!src) continue;
      for (var k in src) if (Object.prototype.hasOwnProperty.call(src, k)) target[k] = src[k];
    }
    return target;
  }

  function clamp(v, min, max) { return Math.min(max, Math.max(min, v)); }

  function round1(n) { return Math.round(Number(n) * 10) / 10; }

  function numOr(v, fallback) {
    var n = Number(v);
    return (v === '' || v == null || !isFinite(n)) ? fallback : n;
  }

  /** 숫자를 부호와 함께 표시: +1.2 / −1.2 / ±0 (+는 U+002B, −는 U+2212) — 도구와 같이 toFixed 반올림 */
  function fmtSigned(n, digits) {
    var d = digits == null ? 1 : digits;
    var v = Number(n);
    if (!isFinite(v)) v = 0;
    var abs = Math.abs(v).toFixed(d);
    if (Number(abs) === 0) return '±' + abs;
    return (v > 0 ? '+' : '−') + abs;
  }

  /** 온도 표시: -3 → '−3°C', 20 → '20°C' (JA는 '℃' 단일 글자) — 도구의 toFixed(1) 표기와 동일 */
  function fmtTempC(c, unit) {
    var v = Number(c);
    if (!isFinite(v)) v = 0;
    var neg = v < 0;
    var s = Math.abs(v).toFixed(1);
    if (Number(s) === 0) neg = false;
    s = s.replace(/\.0$/, '');
    return (neg ? '−' : '') + s + (unit || '°C');
  }

  /** 소수 한 자리(정수면 정수로): 6.6 → '6.6', 7 → '7' */
  function fmt1(n) {
    var r = round1(n);
    return Math.abs(r - Math.round(r)) < 1e-9 ? String(Math.round(r)) : r.toFixed(1);
  }

  function hexToRgba(hex, alpha) {
    if (!hex) return 'rgba(0,0,0,' + (alpha == null ? 1 : alpha) + ')';
    var h = String(hex).replace('#', '');
    if (h.length === 3) h = h.charAt(0) + h.charAt(0) + h.charAt(1) + h.charAt(1) + h.charAt(2) + h.charAt(2);
    var n = parseInt(h, 16);
    if (!isFinite(n)) return hex;
    return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + (alpha == null ? 1 : alpha) + ')';
  }

  function sanitizeFilename(name) {
    var s = String(name || 'share-card.png').replace(/[\\/:*?"<>|\s]+/g, '-').replace(/-+/g, '-');
    if (!/\.png$/i.test(s)) s += '.png';
    return s;
  }

  /* ======================================================================
   * 2. 폰트·테마·색
   * ==================================================================== */

  // 외부 폰트 요청 없이 OS 기본 폰트만 사용한다.
  var FONTS = {
    koSans: '"Pretendard","Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic","Noto Sans CJK KR",system-ui,sans-serif',
    koSerif: '"Noto Serif KR","Nanum Myeongjo","Noto Serif CJK KR","Apple SD Gothic Neo",serif',
    // 라틴 문자는 시스템 라틴 폰트로 먼저, 한글/일문 글자만 CJK 폰트로 폴백
    enSans: '-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,"Liberation Sans","Noto Sans",sans-serif',
    jaSans: '-apple-system,BlinkMacSystemFont,"Helvetica Neue","Segoe UI",Roboto,Arial,"Liberation Sans","Hiragino Sans","Hiragino Kaku Gothic ProN","Noto Sans JP","Yu Gothic",Meiryo,"Noto Sans CJK JP","IPAGothic",sans-serif'
  };

  var GLOBAL_THEME = {
    bg: '#f2f5fb',
    grid: '#e6ebf6',
    panel: '#ffffff',
    line: '#dde4f2',
    ink: '#131a33',
    ink2: '#47536f',
    ink3: '#6b7794',
    accent: '#4f46e5',
    accent2: '#0e8a85',
    soft: '#e4e4fc',
    track: '#e1e7f3',
    shadow: 'rgba(19,26,51,0.10)',
    brandName: 'SLEEP MICRO TOOLS',
    domain: 'sleepmicrotools.github.io'
  };

  var THEMES = {
    ko: {
      bg: '#f5f0e6',
      grid: '#e8e0d1',
      panel: '#fffdf8',
      line: '#e1d8c8',
      ink: '#1e1b16',
      ink2: '#4a443a',
      ink3: '#7b7264',
      accent: '#1f5b4f',
      accent2: '#2e7d6b',
      soft: '#d5e8e1',
      track: '#ebe4d6',
      shadow: 'rgba(30,27,22,0.10)',
      brandName: 'SLEEP & SPACE LAB',
      brandSub: '박상면의 수면·공간환경 연구소',
      domain: 'sleepspacelab.kr'
    },
    en: assign({}, GLOBAL_THEME, { brandSub: 'Free in-browser sleep tools' }),
    ja: assign({}, GLOBAL_THEME, { brandSub: 'ブラウザだけで使える無料ツール' })
  };

  var ACCENTS = {
    pillow: { accent: '#1f5b4f', accent2: '#2e7d6b', soft: '#d5e8e1' },
    condensation: { accent: '#35688a', accent2: '#4b82a8', soft: '#d9e6f2' },
    shift: { accent: '#166534', accent2: '#2c8a52', soft: '#d8efdf' },
    humidity: { accent: '#4f46e5', accent2: '#0e8a85', soft: '#e4e4fc' },
    nightair: { accent: '#1f5b4f', accent2: '#2e7d6b', soft: '#dcebe5' }
  };

  // 습도 리스크 색 (sleep-micro-tools --ok / --warn / --bad 계열)
  var RISK = {
    low: { ink: '#157a45', soft: '#dff5e8' },
    moderate: { ink: '#8a5a00', soft: '#fdecc4' },
    high: { ink: '#b3261e', soft: '#fbe2e0' }
  };

  /* ======================================================================
   * 3. 텍스트 줄바꿈·맞춤 엔진 (한글·영문·일문 공용)
   * ==================================================================== */

  function setFont(ctx, weight, size, family) {
    ctx.font = String(weight || 400) + ' ' + size + 'px ' + family;
  }

  // 줄 첫머리에 오면 안 되는 문자(닫는 괄호·구두점·구분 대시)
  var NO_START = ['、', '。', '，', '．', '・', '：', '；', '？', '！', '）', '」', '』', '】', '〕', '〉', '》', '”', '’', ')', ']', '}', ',', '.', ';', ':', '!', '?', '%', '—', '…'];
  // 줄 끝에 오면 안 되는 문자(여는 괄호)
  var NO_END = ['（', '「', '『', '【', '〔', '〈', '《', '“', '‘', '(', '[', '{'];

  var RE_WORD_START = /[A-Za-z0-9+\-−–]/;
  var RE_WORD_CONT = /[A-Za-z0-9.,%°~+\-−–×℃/:]/;

  /** 원시 토큰화: 영문/숫자+단위 덩어리는 한 덩어리로, CJK·기타 문자는 글자 단위로 */
  function rawTokens(text) {
    var out = [];
    var i = 0, n = text.length, gap = false;
    while (i < n) {
      var ch = text.charAt(i);
      if (/\s/.test(ch)) { gap = true; i++; continue; }
      var j = i;
      if (RE_WORD_START.test(ch)) {
        j = i + 1;
        while (j < n && RE_WORD_CONT.test(text.charAt(j))) j++;
      } else if (ch === '—' || ch === '…') {
        j = i + 1;
      } else {
        j = i + 1;
      }
      out.push({ t: text.slice(i, j), gap: gap });
      gap = false;
      i = j;
    }
    return out;
  }

  /** 금칙 처리까지 끝낸 줄바꿈 단위 토큰 */
  function tokenize(text) {
    var raw = rawTokens(text), a = [], i, k;
    for (i = 0; i < raw.length; i++) {
      var tk = raw[i];
      // 닫는 괄호·구두점·대시는 앞 토큰에 붙인다
      if (a.length && !tk.gap && NO_START.indexOf(tk.t) >= 0) {
        a[a.length - 1].t += tk.t;
        continue;
      }
      if (a.length && tk.t === '—') {
        a[a.length - 1].t += ' ' + tk.t;
        continue;
      }
      a.push({ t: tk.t, gap: tk.gap });
    }
    // 여는 괄호로 끝나는 토큰은 다음 토큰과 붙인다
    var res = [];
    for (k = 0; k < a.length; k++) {
      var cur = a[k];
      var last = cur.t.charAt(cur.t.length - 1);
      while (NO_END.indexOf(last) >= 0 && k + 1 < a.length && !a[k + 1].gap) {
        cur = { t: cur.t + a[k + 1].t, gap: cur.gap };
        k++;
        last = cur.t.charAt(cur.t.length - 1);
      }
      res.push(cur);
    }
    return res;
  }

  /** 한 토큰이 maxWidth보다 길 때 글자 단위로 강제 분할 */
  function hardSplit(ctx, token, maxWidth) {
    var chars = Array.from ? Array.from(token) : token.split('');
    var parts = [], line = '';
    for (var i = 0; i < chars.length; i++) {
      var cand = line + chars[i];
      if (line && ctx.measureText(cand).width > maxWidth) {
        parts.push(line);
        line = chars[i];
      } else {
        line = cand;
      }
    }
    if (line) parts.push(line);
    return parts.length ? parts : [''];
  }

  /**
   * 텍스트를 maxWidth 안에서 줄바꿈한 줄 배열로 반환.
   * - 명시적 \n 은 문단 구분으로 유지한다.
   * - 한글/일문은 글자 단위, 영문/숫자는 단어(단위 포함) 단위로 자른다.
   */
  function wrapText(ctx, text, maxWidth) {
    var paragraphs = String(text == null ? '' : text).split('\n');
    var lines = [];
    for (var p = 0; p < paragraphs.length; p++) {
      var para = paragraphs[p];
      if (!para) { if (paragraphs.length > 1) lines.push(''); continue; }
      var units = tokenize(para);
      var line = '';
      for (var i = 0; i < units.length; i++) {
        var u = units[i];
        var cand = line ? (line + (u.gap ? ' ' : '') + u.t) : u.t;
        if (ctx.measureText(cand).width <= maxWidth) { line = cand; continue; }
        if (!line) {
          // 첫 토큰부터 너무 길면 글자 단위로 강제 분할
          var parts = hardSplit(ctx, u.t, maxWidth);
          for (var q = 0; q < parts.length - 1; q++) lines.push(parts[q]);
          line = parts[parts.length - 1];
        } else {
          lines.push(line);
          if (ctx.measureText(u.t).width > maxWidth) {
            var parts2 = hardSplit(ctx, u.t, maxWidth);
            for (var q2 = 0; q2 < parts2.length - 1; q2++) lines.push(parts2[q2]);
            line = parts2[parts2.length - 1];
          } else {
            line = u.t;
          }
        }
      }
      if (line) lines.push(line);
    }
    return lines;
  }

  function ellipsize(ctx, text, maxWidth) {
    var s = String(text);
    if (ctx.measureText(s).width <= maxWidth) return s;
    var ell = '…';
    var chars = Array.from ? Array.from(s) : s.split('');
    var lo = 0, hi = chars.length;
    while (lo < hi) {
      var mid = Math.ceil((lo + hi) / 2);
      var cand = chars.slice(0, mid).join('').replace(/\s+$/, '') + ell;
      if (ctx.measureText(cand).width <= maxWidth) lo = mid; else hi = mid - 1;
    }
    return chars.slice(0, lo).join('').replace(/\s+$/, '') + ell;
  }

  /**
   * 여러 줄 블록 맞춤: maxSize부터 step씩 줄여 maxLines 안에 들어오게 한다.
   * 최소 크기에서도 넘치면 마지막 줄을 말줄임 처리하고 truncated=true.
   */
  function fitText(ctx, text, o) {
    var maxSize = o.maxSize;
    var minSize = o.minSize || 16;
    var step = o.step || 2;
    var size = maxSize;
    var lines = [];
    setFont(ctx, o.weight, size, o.family);
    lines = wrapText(ctx, text, o.maxWidth);
    while (lines.length > o.maxLines && size - step >= minSize) {
      size -= step;
      setFont(ctx, o.weight, size, o.family);
      lines = wrapText(ctx, text, o.maxWidth);
    }
    var truncated = false;
    if (lines.length > o.maxLines) {
      lines = lines.slice(0, o.maxLines);
      lines[o.maxLines - 1] = ellipsize(ctx, lines[o.maxLines - 1], o.maxWidth);
      truncated = true;
    }
    var lineHeight = Math.round(size * (o.lineHeight || 1.2));
    return {
      size: size,
      lines: lines,
      lineHeight: lineHeight,
      height: lines.length * lineHeight,
      truncated: truncated
    };
  }

  /** 한 줄 맞춤: 크기를 줄여 maxWidth 안에 넣고, 그래도 넘치면 말줄임 */
  function fitSingleLine(ctx, text, o) {
    var s = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
    var size = o.maxSize;
    var minSize = o.minSize || 14;
    var step = o.step || 1;
    setFont(ctx, o.weight, size, o.family);
    var w = ctx.measureText(s).width;
    while (w > o.maxWidth && size - step >= minSize) {
      size -= step;
      setFont(ctx, o.weight, size, o.family);
      w = ctx.measureText(s).width;
    }
    var truncated = false;
    var out = s;
    if (w > o.maxWidth) {
      out = ellipsize(ctx, s, o.maxWidth);
      w = ctx.measureText(out).width;
      truncated = true;
    }
    return { text: out, size: size, width: w, truncated: truncated, lines: [out] };
  }

  /* ======================================================================
   * 4. 템플릿 데이터 빌더
   * ==================================================================== */

  /* ---------- ① pillow : 베개 높이 ---------- */

  var PILLOW_POS = {
    back: { label: '바로 누움', adjLabel: '바로 누운 자세', lo: 6, hi: 8, cap: 9 },
    side: { label: '옆으로 누움', adjLabel: '옆으로 누운 자세', lo: 10, hi: 12, cap: 15 },
    combo: { label: '뒤척임이 많음', adjLabel: '뒤척임이 많은 자세', lo: 8, hi: 10, cap: 12 }
  };
  var PILLOW_SH = { narrow: { label: '좁음', d: -1 }, mid: { label: '보통', d: 0 }, wide: { label: '넓음', d: 1 } };
  var PILLOW_MAT = { soft: { label: '푹신한 편', d: -1 }, mid: { label: '보통', d: 0 }, firm: { label: '단단한 편', d: 1 } };

  function buildPillow(data, lang) {
    var posKey = data.position || data.pos;
    if (!PILLOW_POS[posKey]) posKey = 'side';
    var shKey = data.shoulder || data.sh;
    if (!PILLOW_SH[shKey]) shKey = 'mid';
    var matKey = data.mattress || data.mat;
    if (!PILLOW_MAT[matKey]) matKey = 'mid';

    var p = PILLOW_POS[posKey], s = PILLOW_SH[shKey], m = PILLOW_MAT[matKey];
    var shoulderD = posKey === 'back' ? 0 : s.d;
    var adj = (data.adj != null && isFinite(Number(data.adj))) ? Number(data.adj) : shoulderD + m.d;

    // pillow-height 도구와 같은 계산식
    var lo = p.lo + adj, hi = p.hi + adj;
    if (hi > p.cap) hi = p.cap;
    if (lo > hi) lo = hi;
    if (lo < 4) lo = 4;
    if (hi > 15) hi = 15;
    if (hi < lo + 1) hi = Math.min(15, lo + 1);
    if (lo > hi) lo = hi;

    var range = data.range ? String(data.range) : (lo + '~' + hi + 'cm');
    var subject = data.subject || (p.label + ' · 어깨 ' + (posKey === 'back' ? '보정 없음' : s.label) + ' · 매트리스 ' + m.label);
    var actions = (data.actions && data.actions.length) ? data.actions.slice(0, 3) : [
      '수건 1겹(약 1cm)부터 한 겹씩만 더하거나 빼기',
      '1~2일 적응 뒤 5~7일 동안 아침 목 상태로 확정',
      '바로 누우면 낮게, 옆으로 누우면 어깨만큼 높게'
    ];

    return {
      chip: '베개 높이',
      kicker: 'TOOL RESULT · 베개 높이 찾기',
      title: data.title || (p.adjLabel + '\n베개 높이는 이만큼'),
      subject: subject,
      value: range,
      valueLabel: data.valueLabel || '머리를 올렸을 때 눌린 높이 기준',
      valueMaxSize: 156,
      heroHeight: 244,
      metrics: [
        { label: '수건 1겹', value: '약 1cm' },
        { label: '조절 기간', value: '1주' },
        { label: '어깨·매트리스 보정', value: fmtSigned(adj, 0) + 'cm' }
      ],
      actionsLabel: '이렇게 해보세요',
      actions: actions,
      footerNote: data.footerNote || '의학적 조언이 아닌 일반 참고 정보',
      watermark: { domain: 'sleepspacelab.kr', path: '/pillow-height' },
      url: 'https://sleepspacelab.kr/pillow-height/',
      visual: { type: 'pillow', w: 232, h: 184 },
      shareTitle: '베개 높이 진단 카드 · ' + range,
      shareText: p.label + ' 기준 베개 시작 높이 ' + range + ' · sleepspacelab.kr/pillow-height',
      filename: 'sleepspacelab-pillow-' + range.replace(/~/g, '-').replace(/[^0-9A-Za-z.\-]/g, '') + '.png'
    };
  }

  /* ---------- ② condensation : 결로 방지용품 재단표 ---------- */

  var COND_ROOMS = { small: '작은방(침실)', living: '거실', balcony: '베란다' };

  function buildCondensation(data, lang) {
    var typeLabel = data.roomLabel || data.typeLabel || COND_ROOMS[data.roomType] || COND_ROOMS[data.type] || '작은방(침실)';
    var pyeong = data.pyeong != null ? data.pyeong : 5;
    var count = data.count != null ? Number(data.count) : 1;
    var W = data.W != null ? Number(data.W) : (data.windowW != null ? Number(data.windowW) : 150);
    var H = data.H != null ? Number(data.H) : (data.windowH != null ? Number(data.windowH) : 150);
    var sheets = data.sheetTotal != null ? Number(data.sheetTotal) : (data.sheets != null ? Number(data.sheets) : 2);
    var rolls = data.rolls != null ? Number(data.rolls) : (data.sheetRolls != null ? Number(data.sheetRolls) : 1);
    var pieceW = data.pieceW != null ? Number(data.pieceW) : 75;
    var pieceH = data.pieceH != null ? Number(data.pieceH) : H;
    var pieces = data.pieces != null ? Number(data.pieces) : 2;
    var cut = data.cut || (pieceW + '×' + pieceH + 'cm ' + pieces + '조각');

    var mould;
    if (data.mouldTotal != null) mould = fmt1(data.mouldTotal) + 'm';
    else if (data.weatherstrip != null) {
      var ws = String(data.weatherstrip).trim();
      mould = /m$/.test(ws) ? ws : (ws + 'm');
    } else mould = '6.6m';

    var subject = data.subject || (typeLabel + ' ' + pyeong + '평 · 창 ' + count + '개 · 창 1개당 ' + W + '×' + H + 'cm');
    var value = data.value || ('뽁뽁이 ' + sheets + '장');
    var valueLabel = data.valueLabel || ('100×180cm 1장 기준 · ' + cut);
    var actions = (data.actions && data.actions.length) ? data.actions.slice(0, 3) : [
      '창틀 안쪽보다 가로·세로 1~2cm 크게 재단해 붙이기',
      '뽁뽁이는 유리 전체, 방지 시트는 창 아래 물기 자리',
      '주문 전 줄자로 창 가로·세로를 한 번 더 재 보기'
    ];

    return {
      chip: '결로 재단표',
      kicker: 'TOOL RESULT · 결로 방지용품 재단표',
      title: data.title || '뽁뽁이·결로 방지 시트\n이만큼 사면 돼요',
      subject: subject,
      value: value,
      valueLabel: valueLabel,
      valueMaxSize: 114,
      heroHeight: 244,
      metrics: [
        { label: '결로 방지 시트', value: rolls + '롤' },
        { label: '문풍지', value: mould },
        { label: '창 1개당', value: W + '×' + H + 'cm' }
      ],
      actionsLabel: '이렇게 해보세요',
      actions: actions,
      footerNote: data.footerNote || '표준 가정 추정치 · 실측 후 주문 권장',
      watermark: { domain: 'sleepspacelab.kr', path: '/condensation-kit' },
      url: 'https://sleepspacelab.kr/condensation-kit/',
      visual: { type: 'window', w: 196, h: 196 },
      shareTitle: '결로 방지용품 재단표 · ' + typeLabel + ' ' + pyeong + '평',
      shareText: '뽁뽁이 ' + sheets + '장 · 결로 방지 시트 ' + rolls + '롤 · 문풍지 ' + mould + ' · sleepspacelab.kr/condensation-kit',
      filename: 'sleepspacelab-condensation-' + pyeong + 'py-' + count + 'win.png'
    };
  }

  /* ---------- ③ shift : 휴무일 달력 요약 ---------- */

  var WEEK_KR = ['일', '월', '화', '수', '목', '금', '토'];
  var SHIFT_TYPES = {
    2: { label: '격일(1일 휴무)', short: '격일' },
    3: { label: '2근1휴', short: '2근1휴' },
    4: { label: '3근1휴', short: '3근1휴' },
    6: { label: '4근2휴', short: '4근2휴' }
  };

  function buildShift(data, lang) {
    var now = new Date();
    var year = parseInt(data.year, 10) || now.getFullYear();
    var month = parseInt(data.month, 10) || (now.getMonth() + 1);
    month = clamp(month, 1, 12);

    var typeKey = parseInt(data.type, 10) || 2;
    var cycle = SHIFT_TYPES[typeKey] || SHIFT_TYPES[2];
    var ruleThisMonth = data.ruleThisMonth || data.rule || '홀수일 휴무';

    var daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
    var firstWeekday = new Date(Date.UTC(year, month - 1, 1)).getUTCDay();

    var offDays;
    if (Object.prototype.toString.call(data.offDays) === '[object Array]') {
      offDays = data.offDays.map(Number).filter(function (d) { return d >= 1 && d <= daysInMonth; });
    } else if (/홀수/.test(ruleThisMonth)) {
      offDays = [];
      for (var d1 = 1; d1 <= daysInMonth; d1 += 2) offDays.push(d1);
    } else if (/짝수/.test(ruleThisMonth)) {
      offDays = [];
      for (var d2 = 2; d2 <= daysInMonth; d2 += 2) offDays.push(d2);
    } else {
      offDays = [];
    }
    var offMap = {};
    for (var oi = 0; oi < offDays.length; oi++) offMap[offDays[oi]] = true;

    var todayDate = parseInt(data.todayDate, 10);
    if (!(todayDate >= 1 && todayDate <= daysInMonth)) todayDate = null;

    var label = data.label ? String(data.label).slice(0, 12) : '';
    var typeLabel = data.typeLabel || cycle.label;
    var cycleShort = data.cycleLabel || cycle.short;

    var todayText = data.todayText;
    if (!todayText && todayDate) {
      todayText = month + '월 ' + todayDate + '일 (' + WEEK_KR[new Date(Date.UTC(year, month - 1, todayDate)).getUTCDay()] + ')';
    }
    var todayOff = data.todayOff;
    if (todayOff == null && todayDate) todayOff = !!offMap[todayDate];
    var pill = null;
    if (todayText && todayOff != null) {
      pill = { text: '오늘 ' + todayText + ' · ' + (todayOff ? '휴무' : '근무') };
    }

    var nextOff = data.nextOff ? String(data.nextOff) : '';
    var ruleNextMonth = data.ruleNextMonth ? String(data.ruleNextMonth) : '';
    var nextRuleShort = ruleNextMonth ? ruleNextMonth.replace(/\s*\(.*?\)\s*/g, '').trim() : '';
    var nextShort = '–';
    if (data.nextOffShort) nextShort = data.nextOffShort;
    else if (nextOff) {
      var mm = nextOff.match(/^(.*?일)/);
      nextShort = mm ? mm[1] : nextOff.slice(0, 9);
    }

    var subject = data.subject || ((label ? label + ' · ' : '') + typeLabel + ' · ' + year + '년 ' + month + '월');
    var actions = (data.actions && data.actions.length) ? data.actions.slice(0, 3) : [
      nextOff ? ('다음 휴무: ' + nextOff) : '다음 휴무는 달력에서 확인해 보세요',
      ruleNextMonth ? ('다음 달은 ' + ruleNextMonth) : '다음 달 규칙도 달력에서 이어져요',
      '약속 잡을 땐 이 달력을 캡처해 가족에게 보내기'
    ];

    return {
      chip: '휴무 달력',
      kicker: 'TOOL RESULT · 휴무일 달력',
      title: data.title || (month + '월 휴무일,\n한눈에 정리했어요'),
      subject: subject,
      pill: pill,
      value: data.value || ('휴무 ' + offDays.length + '일'),
      valueLabel: data.valueLabel || (year + '년 ' + month + '월 · ' + ruleThisMonth),
      valueMaxSize: 96,
      heroHeight: 244,
      metrics: [
        { label: '다음 휴무', value: nextShort },
        { label: '다음 달 규칙', value: nextRuleShort || '–' },
        { label: '휴무 주기', value: cycleShort }
      ],
      actionsLabel: '이렇게 해보세요',
      actions: actions,
      footerNote: data.footerNote || '가족 링크로 같은 달력 공유 가능',
      watermark: { domain: 'sleepspacelab.kr', path: '/shift-off-calc' },
      url: 'https://sleepspacelab.kr/shift-off-calc/',
      visual: {
        type: 'calendar', w: 252, h: 222,
        calendar: {
          year: year, month: month, daysInMonth: daysInMonth, firstWeekday: firstWeekday,
          offMap: offMap, todayDate: todayDate
        }
      },
      shareTitle: month + '월 휴무일 달력' + (label ? ' · ' + label : ''),
      shareText: month + '월 휴무 ' + offDays.length + '일' + (nextOff ? ' · 다음 휴무 ' + nextOff : '') + ' · sleepspacelab.kr/shift-off-calc',
      filename: 'sleepspacelab-shift-' + year + (month < 10 ? '0' + month : month) + '.png'
    };
  }

  /* ---------- ④ humidity : 습도·환기 지수 (EN/JA) ---------- */

  function dewPointC(tempC, rhPercent) {
    var r = clamp(Number(rhPercent), 0.1, 100);
    var g = Math.log(r / 100) + (17.625 * tempC) / (243.04 + tempC);
    return (243.04 * g) / (17.625 - g);
  }

  function glassTempC(indoorC, outdoorC) {
    return outdoorC + 0.55 * (indoorC - outdoorC);
  }

  function riskRank(level) { return level === 'high' ? 2 : level === 'moderate' ? 1 : 0; }

  /** humidity-calc 도구와 같은 판정식 */
  function assessHumidity(indoorC, rhPercent, outdoorC) {
    var dew = dewPointC(indoorC, rhPercent);
    var glass = glassTempC(indoorC, outdoorC);
    var margin = glass - dew;
    var condensation = margin <= 0 ? 'high' : margin <= 2.5 ? 'moderate' : 'low';
    var mold = rhPercent >= 65 ? 'high' : rhPercent >= 55 ? 'moderate' : 'low';
    var overall = riskRank(mold) >= riskRank(condensation) ? mold : condensation;
    return {
      dewC: dew, glassC: glass, marginC: margin,
      condensation: condensation, mold: mold, overall: overall
    };
  }

  var HUM_COPY = {
    en: {
      chip: 'HUMIDITY',
      kicker: 'TOOL RESULT · BEDROOM HUMIDITY',
      title: 'Is your bedroom air\nmold-friendly tonight?',
      riskLabel: 'Mold & condensation risk',
      levels: { low: 'Low', moderate: 'Moderate', high: 'High' },
      subject: function (inC, rh, outC, deg) { return 'Indoor ' + fmtTempC(inC, deg) + ' · RH ' + rh + '% · Outdoor ' + fmtTempC(outC, deg); },
      metrics: function (dew, glass, margin, deg) {
        return [
          { label: 'Dew point', value: fmtTempC(dew, deg) },
          { label: 'Window glass (est.)', value: fmtTempC(glass, deg) },
          { label: 'Glass vs dew point', value: fmtSigned(margin, 1) + deg }
        ];
      },
      ringSub: 'RH',
      actionsLabel: 'WHAT TO DO NEXT',
      actions: {
        low: [
          'Keep RH at 40–50% — a quick daily airing keeps it there.',
          'Wipe window-frame condensation before it drips.',
          'Aim for glass at least 3°C above the dew point.'
        ],
        moderate: {
          mold: [
            'Air the room out for 5–10 min to bring RH back to 40–50%.',
            'Wipe window frames and check corners for damp.',
            'Run a dehumidifier if indoor RH stays above 55%.'
          ],
          condensation: [
            'Air the room out for 5–10 min — windows are close to fogging.',
            'Wipe condensation on frames and sills before it drips.',
            'Keep RH at 40–50% and warm the room slightly.'
          ],
          both: [
            "Air the room out for 5–10 min — it's close to the dew point.",
            'Aim for 40–50% RH and wipe frames and corners.',
            'Run a dehumidifier if RH stays above 55%.'
          ]
        },
        high: {
          mold: [
            'Ventilate or dehumidify now — RH is in mold-friendly range.',
            'Wipe damp corners and window frames today.',
            'Bring indoor RH down to 40–50%.'
          ],
          condensation: [
            'Condensation is likely — ventilate briefly and run a dehumidifier.',
            'Wipe wet glass and frames before water drips.',
            'Keep RH at 40–50% and warm the room slightly.'
          ],
          both: [
            'Ventilate and dehumidify now — high humidity and condensation risk.',
            'Wipe wet glass and frames before water drips.',
            'Bring RH down to 40–50% today.'
          ]
        }
      },
      footer: 'General reference only — not medical advice'
    },
    ja: {
      chip: '湿度・換気',
      kicker: 'ツール結果 · 寝室の湿度・換気',
      title: '今夜の寝室の空気、\n結露・カビは大丈夫？',
      riskLabel: '結露・カビの総合リスク',
      levels: { low: '低い', moderate: 'やや高め', high: '高い' },
      subject: function (inC, rh, outC, deg) { return '室温 ' + fmtTempC(inC, deg) + ' · 湿度 ' + rh + '% · 外気 ' + fmtTempC(outC, deg); },
      metrics: function (dew, glass, margin, deg) {
        return [
          { label: '露点温度', value: fmtTempC(dew, deg) },
          { label: '窓ガラス（推定）', value: fmtTempC(glass, deg) },
          { label: '露点との差', value: fmtSigned(margin, 1) + deg }
        ];
      },
      ringSub: '湿度',
      actionsLabel: 'おすすめアクション',
      actions: {
        low: [
          '湿度は40〜50%をキープ。毎日5分の換気で十分。',
          '窓枠の結露は垂れる前に拭き取る。',
          'ガラス温度は露点より3℃以上高く保つ。'
        ],
        moderate: {
          mold: [
            '5〜10分の換気で湿度を40〜50%に戻しましょう。',
            '窓枠の結露を拭き、部屋の隅の湿気をチェック。',
            '湿度が55%を超える日は除湿器を運転。'
          ],
          condensation: [
            '5〜10分の換気を。窓のふちが曇りやすい状態です。',
            '窓枠・サッシの結露は垂れる前に拭き取る。',
            '湿度40〜50%を保ち、室温を少し上げる。'
          ],
          both: [
            '5〜10分の換気を。露点にも近づいています。',
            '湿度40〜50%を目指し、窓枠の湿気を拭く。',
            '湿度が55%を超える日は除湿器を運転。'
          ]
        },
        high: {
          mold: [
            '今すぐ換気・除湿を。カビが育ちやすい湿度です。',
            '部屋の隅や窓枠の湿気を今日中に拭き取る。',
            '湿度を40〜50%まで下げましょう。'
          ],
          condensation: [
            '窓の結露が起きやすい状態。短い換気と除湿を。',
            '濡れたガラス・窓枠は垂れる前に拭き取る。',
            '湿度40〜50%を保ち、室温を少し上げる。'
          ],
          both: [
            '湿度も結露も高リスク。今すぐ換気・除湿を。',
            '部屋の隅や窓枠の湿気を今日中に拭き取る。',
            '湿度を40〜50%まで下げましょう。'
          ]
        }
      },
      footer: '一般的な参考情報です（医療アドバイスではありません）'
    }
  };

  function buildHumidity(data, lang) {
    var ja = lang === 'ja';
    var C = HUM_COPY[ja ? 'ja' : 'en'];

    var indoor = numOr(data.indoorC != null ? data.indoorC : data.indoor, 20);
    var outdoor = numOr(data.outdoorC != null ? data.outdoorC : data.outdoor, -3);
    var rh = Math.round(clamp(numOr(data.rh, 55), 20, 95));

    var auto = assessHumidity(indoor, rh, outdoor);
    var dew = data.dewC != null && isFinite(Number(data.dewC)) ? Number(data.dewC) : auto.dewC;
    var glass = data.glassC != null && isFinite(Number(data.glassC)) ? Number(data.glassC) : auto.glassC;
    var margin = glass - dew;
    var condLv = data.condensation && riskRank(data.condensation) >= 0 ? data.condensation : auto.condensation;
    var moldLv = data.mold && riskRank(data.mold) >= 0 ? data.mold : auto.mold;
    var overall = data.overall && riskRank(data.overall) >= 0 ? data.overall : (riskRank(moldLv) >= riskRank(condLv) ? moldLv : condLv);
    if (data.overall) {
      // 호출자가 overall만 직접 지정한 경우 드라이버를 다시 계산
      condLv = auto.condensation; moldLv = auto.mold;
      if (overall === 'low') { condLv = 'low'; moldLv = 'low'; }
    }
    var driver = '';
    if (overall !== 'low') {
      var mHit = moldLv === overall, cHit = condLv === overall;
      driver = mHit && cHit ? 'both' : (mHit ? 'mold' : 'condensation');
    }

    var table = C.actions[overall];
    var actions = (data.actions && data.actions.length)
      ? data.actions.slice(0, 3)
      : ((Object.prototype.toString.call(table) === '[object Array]') ? table : (table[driver] || table.both));

    var risk = RISK[overall] || RISK.low;
    var level = C.levels[overall] || C.levels.low;
    var deg = ja ? '℃' : '°C';

    return {
      chip: C.chip,
      kicker: C.kicker,
      title: data.title || C.title,
      subject: data.subject || C.subject(indoor, rh, outdoor, deg),
      value: data.value || level,
      valueLabel: data.valueLabel || C.riskLabel,
      valueMaxSize: 118,
      heroHeight: 244,
      valueColor: risk.ink,
      heroSoft: risk.soft,
      metricAccent: '#4f46e5',
      metrics: data.metrics || C.metrics(dew, glass, margin, deg),
      actionsLabel: C.actionsLabel,
      actions: actions,
      footerNote: data.footerNote || C.footer,
      watermark: { domain: 'sleepmicrotools.github.io', path: '' },
      url: 'https://sleepmicrotools.github.io/sleep-micro-tools/' + (ja ? 'ja' : 'en') + '/humidity-calc.html',
      visual: {
        type: 'ring', w: 196, h: 196,
        rh: rh, min: 20, max: 95, zoneMin: 40, zoneMax: 50,
        riskColor: risk.ink, subLabel: C.ringSub
      },
      shareTitle: (ja ? '寝室の湿度チェック · ' : 'Bedroom humidity check · ') + level,
      shareText: ja
        ? '寝室の湿度 ' + rh + '% → 露点 ' + fmtTempC(dew, deg) + '・リスク' + level + ' · sleepmicrotools.github.io'
        : 'Bedroom humidity ' + rh + '% RH → dew point ' + fmtTempC(dew) + ' · risk: ' + level + ' · sleepmicrotools.github.io',
      filename: 'sleepmicrotools-humidity-' + (ja ? 'ja' : 'en') + '-' + overall + '.png'
    };
  }

  /* ---------- ⑤ nightair : 경기 북부 밤 환기·결로 지수 (ko) ---------- */

  // 결로 위험도 4단계 — north-gyeonggi-air 페이지(--high-ink / --danger-ink 계열)와 같은 색
  var AIR_LEVELS = {
    low: { key: 'low', label: '낮음', ink: '#157a45', soft: '#dff5e8' },
    caution: { key: 'caution', label: '주의', ink: '#8a5a00', soft: '#fdecc4' },
    high: { key: 'high', label: '높음', ink: '#9a4220', soft: '#f6e0d4' },
    very_high: { key: 'very_high', label: '매우 높음', ink: '#8f2f1f', soft: '#f4d6cf' }
  };
  var AIR_LEVEL_BY_KO = { '낮음': 'low', '주의': 'caution', '높음': 'high', '매우 높음': 'very_high' };
  var AIR_REGION_SLUG = { '양주': 'yangju', '양주시': 'yangju', '의정부': 'uijeongbu', '의정부시': 'uijeongbu', '철원': 'cheorwon', '철원군': 'cheorwon' };

  function airLevelOf(data) {
    var lk = String(data.levelKey || data.level_key || '').toLowerCase().replace(/[\s-]+/g, '_');
    if (lk === 'moderate') lk = 'caution';
    if (!AIR_LEVELS[lk]) {
      var ko = String(data.level || '').trim();
      lk = AIR_LEVEL_BY_KO[ko] || 'low';
    }
    return AIR_LEVELS[lk];
  }

  function buildNightair(data, lang) {
    var region = String(data.region || data.regionName || data.name || '경기 북부').slice(0, 16);
    var lv = airLevelOf(data);
    var lowC = numOr(data.lowC != null ? data.lowC : data.tempC, -5);
    var rh = Math.round(clamp(numOr(data.humidityPct != null ? data.humidityPct : data.rh, 60), 0, 100));
    var dewC = numOr(data.dewC != null ? data.dewC : data.dewPointC, lowC - 1);
    var lowHour = data.lowHour ? String(data.lowHour) : '';
    var ventWindow = data.ventWindow ? String(data.ventWindow) : '';
    var ventMinutes = numOr(data.ventMinutes, 0);
    var windowLabel = data.windowLabel ? String(data.windowLabel) : '오늘 밤';
    var updatedLabel = data.updatedLabel ? String(data.updatedLabel) : '';
    var rhOld = numOr(data.rhCeilingOldPct, 0);
    var staleNote = data.stale ? ' (직전값)' : '';

    var ventLabel = '';
    if (ventWindow) {
      var vd = data.ventDay && data.ventDay !== '오늘' ? String(data.ventDay) + ' ' : '';
      ventLabel = vd + ventWindow;
    }
    if (data.ventLabel) ventLabel = String(data.ventLabel);

    var subject = data.subject || (region + (updatedLabel ? ' · 업데이트 ' + updatedLabel + staleNote : ''));
    var actions = (data.actions && data.actions.length) ? data.actions.slice(0, 3) : [
      ventLabel ? ('추천 환기 ' + ventLabel + (ventMinutes ? ' (' + ventMinutes + '분)' : '')) : '추천 환기 시간은 페이지에서 확인',
      rhOld ? ('노후 창호는 실내 습도 ' + rhOld + '% 아래로 유지') : '실내 습도는 40~50%로 유지',
      '아침에 창틀·창 유리·커튼 뒤 물기 닦기'
    ];
    var slug = String(data.regionKey || data.key || AIR_REGION_SLUG[region] || 'north-gyeonggi').replace(/[^0-9A-Za-z_\-]/g, '') || 'north-gyeonggi';
    var deg = '℃';

    return {
      chip: '환기·결로 지수',
      kicker: 'TOOL RESULT · 경기 북부 밤 환기·결로 지수',
      title: data.title || (region + ' 오늘 밤\n결로 위험은'),
      subject: subject,
      pill: { text: windowLabel },
      value: data.value || lv.label,
      valueLabel: data.valueLabel || '결로 위험도 · 노후 창호 기준',
      valueMaxSize: 100,
      heroHeight: 244,
      valueColor: lv.ink,
      heroSoft: lv.soft,
      metricAccent: '#1f5b4f',
      metrics: data.metrics || [
        { label: lowHour ? ('밤 최저 ' + lowHour) : '밤 최저 기온', value: fmtTempC(lowC, deg) },
        { label: '습도', value: rh + '%' },
        { label: '이슬점', value: fmtTempC(dewC, deg) }
      ],
      actionsLabel: '이렇게 해보세요',
      actions: actions,
      footerNote: data.footerNote || '일반 환경 정보 · 추정치 포함',
      watermark: { domain: 'sleepspacelab.kr', path: '/north-gyeonggi-air' },
      url: 'https://sleepspacelab.kr/north-gyeonggi-air/',
      visual: { type: 'window', w: 196, h: 196 },
      shareTitle: region + ' 오늘 밤 결로 위험 · ' + lv.label,
      shareText: region + ' 결로 위험 ' + lv.label + ' · 밤 최저 ' + fmtTempC(lowC, deg) + ' · 습도 ' + rh + '% · 이슬점 ' + fmtTempC(dewC, deg) +
        (ventLabel ? ' · 추천 환기 ' + ventLabel : '') + ' · sleepspacelab.kr/north-gyeonggi-air',
      filename: 'sleepspacelab-air-' + slug + '-' + lv.key + '.png'
    };
  }

  var BUILDERS = {
    pillow: buildPillow,
    condensation: buildCondensation,
    shift: buildShift,
    humidity: buildHumidity,
    nightair: buildNightair
  };

  function resolveLang(template, lang) {
    var allowed = TEMPLATE_LANGS[template] || ['ko'];
    var l = String(lang || allowed[0]).toLowerCase();
    if (l === 'kr' || l === 'korean') l = 'ko';
    if (l === 'jp' || l === 'japanese') l = 'ja';
    return allowed.indexOf(l) >= 0 ? l : allowed[0];
  }

  function buildModel(template, data, opts) {
    opts = opts || {};
    data = data || {};
    if (!BUILDERS[template]) {
      throw new Error('ShareCard: unknown template "' + template + '" — use one of: ' + TEMPLATES.join(', '));
    }
    var lang = resolveLang(template, opts.lang || data.lang);
    var model = BUILDERS[template](data, lang, opts);

    var theme = {}, k;
    var base = THEMES[lang], ac = ACCENTS[template] || {};
    for (k in base) if (Object.prototype.hasOwnProperty.call(base, k)) theme[k] = base[k];
    for (k in ac) if (Object.prototype.hasOwnProperty.call(ac, k)) theme[k] = ac[k];
    if (model.themeOverride) for (k in model.themeOverride) theme[k] = model.themeOverride[k];

    model.theme = theme;
    model.lang = lang;
    model.template = template;
    return model;
  }

  /* ======================================================================
   * 5. 그리기 도구
   * ==================================================================== */

  function rr(ctx, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  /** 자간을 준 텍스트 그리기 (textBaseline='middle'). 전체 폭 반환 */
  function drawTracked(ctx, text, x, centerY, o) {
    setFont(ctx, o.weight || 800, o.size || 22, o.family);
    ctx.fillStyle = o.color;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    var tracking = o.tracking || 0;
    var cx = x;
    var chars = Array.from ? Array.from(String(text)) : String(text).split('');
    for (var i = 0; i < chars.length; i++) {
      ctx.fillText(chars[i], cx, centerY);
      cx += ctx.measureText(chars[i]).width + tracking;
    }
    return cx - x - tracking;
  }

  /** 여러 줄을 각 줄 상자 가운데 기준으로 그리기 */
  function drawLinesMiddle(ctx, lines, x, topY, lineHeight, o) {
    setFont(ctx, o.weight || 600, o.size, o.family);
    ctx.fillStyle = o.color;
    ctx.textAlign = o.align || 'left';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    for (var i = 0; i < lines.length; i++) {
      var cy = topY + lineHeight * (i + 0.5);
      if (o.stroke) {
        ctx.strokeStyle = o.color;
        ctx.lineWidth = o.stroke;
        ctx.strokeText(lines[i], x, cy);
      }
      ctx.fillText(lines[i], x, cy);
    }
  }

  /** 브랜드 마크: 연구소(달+침대 라인) / 글로벌(달+별) */
  function drawBrandMark(ctx, x, y, t, lang) {
    if (lang === 'ko') {
      rr(ctx, x, y, 46, 46, 13);
      ctx.fillStyle = t.accent;
      ctx.fill();
      ctx.beginPath();
      ctx.arc(x + 22, y + 23, 11, 0, Math.PI * 2);
      ctx.fillStyle = t.panel;
      ctx.fill();
      ctx.beginPath();
      ctx.arc(x + 29, y + 19, 9.5, 0, Math.PI * 2);
      ctx.fillStyle = t.accent;
      ctx.fill();
      ctx.strokeStyle = t.panel;
      ctx.lineWidth = 3.5;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(x + 11, y + 37);
      ctx.lineTo(x + 37, y + 37);
      ctx.stroke();
      ctx.lineCap = 'butt';
    } else {
      rr(ctx, x, y, 46, 46, 14);
      ctx.fillStyle = t.accent;
      ctx.fill();
      ctx.beginPath();
      ctx.arc(x + 22, y + 26, 11.5, 0, Math.PI * 2);
      ctx.fillStyle = '#ffffff';
      ctx.fill();
      ctx.beginPath();
      ctx.arc(x + 31, y + 19, 9, 0, Math.PI * 2);
      ctx.fillStyle = t.accent;
      ctx.fill();
      ctx.beginPath();
      ctx.arc(x + 35, y + 15, 3.2, 0, Math.PI * 2);
      ctx.fillStyle = '#fde047';
      ctx.fill();
    }
  }

  /* ---------- 템플릿별 일러스트 ---------- */

  function drawPillowVisual(ctx, x, y, w, h, t) {
    var bedY = y + h - 12;
    var pw = w - 82;
    var ph = 86;
    var py = bedY - ph;
    var px = x + 4;

    // 매트리스 라인
    ctx.strokeStyle = t.accent;
    ctx.lineWidth = 6;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(x + 2, bedY);
    ctx.lineTo(x + w - 2, bedY);
    ctx.stroke();
    // 매트리스 밑 짧은 다리
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(x + 28, bedY + 12);
    ctx.lineTo(x + 28, bedY + 20);
    ctx.moveTo(x + w - 30, bedY + 12);
    ctx.lineTo(x + w - 30, bedY + 20);
    ctx.stroke();

    // 베개
    rr(ctx, px, py, pw, ph, 28);
    ctx.fillStyle = t.soft;
    ctx.fill();
    ctx.strokeStyle = t.accent;
    ctx.lineWidth = 6;
    ctx.stroke();
    // 베개 가운데 주름
    ctx.strokeStyle = hexToRgba(t.accent, 0.45);
    ctx.lineWidth = 3.5;
    ctx.beginPath();
    ctx.moveTo(px + 24, py + ph * 0.44);
    ctx.quadraticCurveTo(px + pw / 2, py + ph * 0.62, px + pw - 24, py + ph * 0.44);
    ctx.stroke();

    // 높이 화살표 (베개 윗면 ↔ 매트리스)
    var ax = x + w - 32;
    var topY = py + 2;
    var botY = bedY - 4;
    ctx.strokeStyle = t.accent2;
    ctx.lineWidth = 4.5;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(ax, topY + 14);
    ctx.lineTo(ax, botY - 14);
    ctx.stroke();
    // 화살촉 (위·아래)
    ctx.beginPath();
    ctx.moveTo(ax - 11, topY + 15);
    ctx.lineTo(ax, topY + 2);
    ctx.lineTo(ax + 11, topY + 15);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(ax - 11, botY - 15);
    ctx.lineTo(ax, botY - 2);
    ctx.lineTo(ax + 11, botY - 15);
    ctx.stroke();
    // 기준 눈금
    ctx.beginPath();
    ctx.moveTo(ax - 15, bedY);
    ctx.lineTo(ax + 15, bedY);
    ctx.stroke();
    ctx.lineCap = 'butt';
  }

  function drawWindowVisual(ctx, x, y, w, h, t) {
    // 창틀
    rr(ctx, x + 2, y + 2, w - 4, h - 4, 20);
    ctx.fillStyle = t.soft;
    ctx.fill();
    // 유리 반사
    ctx.save();
    rr(ctx, x + 2, y + 2, w - 4, h - 4, 20);
    ctx.clip();
    ctx.strokeStyle = 'rgba(255,255,255,0.75)';
    ctx.lineWidth = 7;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(x + 26, y + 64);
    ctx.lineTo(x + 64, y + 26);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(x + 34, y + 84);
    ctx.lineTo(x + 86, y + 32);
    ctx.stroke();
    ctx.restore();
    // 창틀 테두리
    rr(ctx, x + 2, y + 2, w - 4, h - 4, 20);
    ctx.strokeStyle = t.accent;
    ctx.lineWidth = 7;
    ctx.stroke();
    // 창살
    ctx.beginPath();
    ctx.moveTo(x + w / 2, y + 4);
    ctx.lineTo(x + w / 2, y + h - 4);
    ctx.moveTo(x + 4, y + h * 0.42);
    ctx.lineTo(x + w - 4, y + h * 0.42);
    ctx.stroke();
    // 창 아래 물방울 (결로)
    var drops = [[x + 44, y + h - 52, 8], [x + 68, y + h - 30, 5.5], [x + w - 52, y + h - 62, 6.5], [x + w - 32, y + h - 36, 4.5]];
    ctx.fillStyle = t.accent2;
    for (var i = 0; i < drops.length; i++) {
      ctx.beginPath();
      ctx.arc(drops[i][0], drops[i][1], drops[i][2], 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function drawCalendarVisual(ctx, x, y, w, h, t, famText, cal) {
    var cols = 7, gapX = 3;
    var cellW = (w - gapX * (cols - 1)) / cols;
    var rowsUsed = Math.ceil((cal.firstWeekday + cal.daysInMonth) / 7);
    var rowStep = 31.5;
    var gridH = rowsUsed * rowStep;
    var totalH = 26 + gridH;
    var top = y + Math.max(0, (h - totalH) / 2);

    // 요일 머리
    setFont(ctx, 800, 17, famText);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (var c = 0; c < cols; c++) {
      var cx = x + c * (cellW + gapX) + cellW / 2;
      ctx.fillStyle = c === 0 ? '#b3261e' : (c === 6 ? '#35688a' : t.ink3);
      ctx.fillText(WEEK_KR[c], cx, top + 12);
    }

    // 날짜
    var r, d, col, row, ccx, ccy;
    for (d = 1; d <= cal.daysInMonth; d++) {
      var idx = cal.firstWeekday + d - 1;
      col = idx % 7;
      row = Math.floor(idx / 7);
      ccx = x + col * (cellW + gapX) + cellW / 2;
      ccy = top + 26 + row * rowStep + rowStep / 2;
      var off = !!cal.offMap[d];
      if (off) {
        ctx.beginPath();
        ctx.arc(ccx, ccy, 14, 0, Math.PI * 2);
        ctx.fillStyle = t.accent;
        ctx.fill();
      }
      setFont(ctx, off ? 800 : 600, 19, famText);
      ctx.fillStyle = off ? '#ffffff' : (col === 0 ? '#a33a32' : (col === 6 ? '#3f7090' : t.ink2));
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(d), ccx, ccy + 1);
      if (cal.todayDate === d) {
        ctx.beginPath();
        ctx.arc(ccx, ccy, 16.8, 0, Math.PI * 2);
        ctx.strokeStyle = '#c98a1b';
        ctx.lineWidth = 3.5;
        ctx.stroke();
      }
    }
  }

  function drawRingVisual(ctx, x, y, w, h, t, ring) {
    var cx = x + w / 2, cy = y + h / 2;
    var r = 76;
    var lw = 17;
    var a0 = Math.PI * 0.75;
    var sweep = Math.PI * 1.5;
    var span = ring.max - ring.min;
    function ang(v) { return a0 + sweep * clamp((v - ring.min) / span, 0, 1); }

    ctx.lineCap = 'round';
    // 트랙
    ctx.beginPath();
    ctx.arc(cx, cy, r, a0, a0 + sweep);
    ctx.strokeStyle = t.track;
    ctx.lineWidth = lw;
    ctx.stroke();
    // 현재 값 호
    ctx.lineCap = 'butt';
    ctx.beginPath();
    ctx.arc(cx, cy, r, a0, ang(ring.rh));
    ctx.strokeStyle = ring.riskColor;
    ctx.lineWidth = lw;
    ctx.stroke();
    // 목표 구간 (40–50%) — 값 호 위에 덧그려 항상 보이게
    ctx.beginPath();
    ctx.arc(cx, cy, r, ang(ring.zoneMin), ang(ring.zoneMax));
    ctx.strokeStyle = '#2f9e63';
    ctx.lineWidth = lw;
    ctx.stroke();
    ctx.lineCap = 'round';
    // 손잡이 점
    var pa = ang(ring.rh);
    var px = cx + Math.cos(pa) * r;
    var py = cy + Math.sin(pa) * r;
    ctx.beginPath();
    ctx.arc(px, py, 12, 0, Math.PI * 2);
    ctx.fillStyle = t.panel;
    ctx.fill();
    ctx.strokeStyle = ring.riskColor;
    ctx.lineWidth = 5.5;
    ctx.stroke();
    ctx.lineCap = 'butt';

    // 가운데 글자
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    setFont(ctx, 800, 42, t._famText);
    ctx.fillStyle = t.ink;
    ctx.fillText(ring.rh + '%', cx, cy - 8);
    setFont(ctx, 700, 17, t._famText);
    ctx.fillStyle = t.ink3;
    ctx.fillText(ring.subLabel, cx, cy + 25);
  }

  function drawVisual(ctx, model, x, y, t) {
    var v = model.visual;
    var famText = t._famText;
    ctx.save();
    if (v.type === 'pillow') drawPillowVisual(ctx, x, y, v.w, v.h, t);
    else if (v.type === 'window') drawWindowVisual(ctx, x, y, v.w, v.h, t);
    else if (v.type === 'calendar') drawCalendarVisual(ctx, x, y, v.w, v.h, t, famText, v.calendar);
    else if (v.type === 'ring') drawRingVisual(ctx, x, y, v.w, v.h, t, v);
    ctx.restore();
  }

  /* ======================================================================
   * 6. 카드 레이아웃 (1080×1080)
   * ==================================================================== */

  function drawCard(ctx, model) {
    var W = SIZE, H = SIZE, M = PAD;
    var t = model.theme;
    var lang = model.lang;
    var famText = lang === 'ko' ? FONTS.koSans : (lang === 'ja' ? FONTS.jaSans : FONTS.enSans);
    var famTitle = lang === 'ko' ? FONTS.koSerif : famText;
    var famValue = lang === 'ko' ? FONTS.koSerif : famText;
    var contentW = CONTENT_W;
    t._famText = famText;

    var layout = { size: SIZE, blocks: [], texts: [], warnings: [] };
    function block(name, x, y, w, h) {
      layout.blocks.push({ name: name, x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h) });
    }
    function textInfo(name, info, maxWidth) {
      layout.texts.push({
        name: name,
        lines: info.lines || [info.text],
        size: info.size,
        truncated: !!info.truncated,
        maxWidth: Math.round(maxWidth)
      });
    }

    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';

    /* ---------- 배경: 모눈 + 상단 우측 소프트 원 ---------- */
    ctx.fillStyle = t.bg;
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = t.grid;
    ctx.lineWidth = 1.5;
    var g;
    for (g = 0; g <= W; g += 60) { ctx.beginPath(); ctx.moveTo(g, 0); ctx.lineTo(g, H); ctx.stroke(); }
    for (g = 0; g <= H; g += 60) { ctx.beginPath(); ctx.moveTo(0, g); ctx.lineTo(W, g); ctx.stroke(); }
    ctx.beginPath();
    ctx.arc(W - 108, 42, 238, 0, Math.PI * 2);
    ctx.fillStyle = t.soft;
    ctx.fill();
    ctx.beginPath();
    ctx.arc(W - 108, 42, 190, 0, Math.PI * 2);
    ctx.strokeStyle = hexToRgba(t.accent, 0.5);
    ctx.lineWidth = 2.5;
    ctx.stroke();

    /* ---------- 헤더: 브랜드 마크 + 이름 + 우측 칩 ---------- */
    drawBrandMark(ctx, M, 58, t, lang);
    drawTracked(ctx, t.brandName, M + 62, 71, { weight: 800, size: 22, family: famText, color: t.accent, tracking: 2.2 });
    setFont(ctx, 500, 20, famText);
    ctx.fillStyle = t.ink3;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(t.brandSub, M + 62, 99);
    block('header', M, 56, contentW, 52);

    // 우측 칩
    var chipFont = '800 24px ' + famText;
    setFont(ctx, 800, 24, famText);
    var chipText = String(model.chip || '');
    var chipW = Math.min(300, ctx.measureText(chipText).width + 48);
    var chipX = W - M - chipW;
    rr(ctx, chipX, 62, chipW, 50, 25);
    ctx.fillStyle = t.accent;
    ctx.fill();
    setFont(ctx, 800, 24, famText);
    ctx.fillStyle = '#ffffff';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(chipText, chipX + chipW / 2, 88);
    block('chip', chipX, 62, chipW, 50);
    ctx.textAlign = 'left';

    /* ---------- 키커 ---------- */
    var y = 152;
    var kickerW = drawTracked(ctx, model.kicker, M, y + 13, { weight: 800, size: 22, family: famText, color: t.accent2, tracking: 1.5 });
    if (kickerW > contentW) layout.warnings.push('kicker too wide: ' + Math.round(kickerW));
    block('kicker', M, y, Math.min(contentW, kickerW), 26);

    /* ---------- 제목 (최대 2줄, 자동 축소) ---------- */
    y = 192;
    var title = fitText(ctx, model.title, {
      weight: 800, family: famTitle, maxWidth: contentW, maxLines: 2,
      maxSize: lang === 'ko' ? 74 : 68, minSize: 48, step: 2, lineHeight: 1.16
    });
    var titleStroke = lang === 'ko' ? Math.max(1.1, title.size * 0.02) : 0;
    drawLinesMiddle(ctx, title.lines, M, y, title.lineHeight, {
      weight: 800, size: title.size, family: famTitle, color: t.ink, stroke: titleStroke
    });
    block('title', M, y, contentW, title.height);
    textInfo('title', title, contentW);
    y += title.height + 8;

    /* ---------- 조건 한 줄 ---------- */
    var subj = fitSingleLine(ctx, model.subject, {
      weight: 600, family: famText, maxSize: 30, minSize: 21, step: 1, maxWidth: contentW
    });
    setFont(ctx, 600, subj.size, famText);
    ctx.fillStyle = t.ink2;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(subj.text, M, y + 19);
    block('subject', M, y, contentW, 38);
    textInfo('subject', subj, contentW);
    y += 38 + 12;

    /* ---------- 히어로 패널: 핵심 수치 ---------- */
    var heroH = model.heroHeight || 244;
    var hero = { x: M, y: y, w: contentW, h: heroH };
    ctx.save();
    ctx.shadowColor = t.shadow;
    ctx.shadowBlur = 28;
    ctx.shadowOffsetY = 12;
    rr(ctx, hero.x, hero.y, hero.w, hero.h, 34);
    ctx.fillStyle = t.panel;
    ctx.fill();
    ctx.restore();
    // 소프트 워시
    ctx.save();
    rr(ctx, hero.x, hero.y, hero.w, hero.h, 34);
    ctx.clip();
    var wash = ctx.createLinearGradient(0, hero.y, 0, hero.y + hero.h);
    var heroSoft = model.heroSoft || t.soft;
    wash.addColorStop(0, hexToRgba(heroSoft, 0.9));
    wash.addColorStop(0.62, hexToRgba(heroSoft, 0));
    ctx.fillStyle = wash;
    ctx.fillRect(hero.x, hero.y, hero.w, hero.h);
    ctx.restore();
    rr(ctx, hero.x, hero.y, hero.w, hero.h, 34);
    ctx.strokeStyle = t.line;
    ctx.lineWidth = 2;
    ctx.stroke();
    block('hero', hero.x, hero.y, hero.w, hero.h);

    var innerX = hero.x + 46;
    var innerRight = hero.x + hero.w - 46;
    var vis = model.visual || null;
    var visGap = vis ? 28 : 0;
    var innerMaxW = innerRight - innerX - (vis ? vis.w + visGap : 0);

    // 선택 배지 (예: 오늘 휴무)
    var pillH = 0;
    if (model.pill) {
      var pillText = String(model.pill.text);
      var pf = fitSingleLine(ctx, pillText, { weight: 800, family: famText, maxSize: 24, minSize: 18, step: 1, maxWidth: innerMaxW - 44 });
      pillH = 44;
      rr(ctx, innerX, hero.y + 20, pf.width + 44, pillH, 22);
      ctx.fillStyle = hexToRgba(t.accent, 0.13);
      ctx.fill();
      setFont(ctx, 800, pf.size, famText);
      ctx.fillStyle = t.accent;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(pf.text, innerX + 22, hero.y + 20 + pillH / 2);
      block('pill', innerX, hero.y + 20, pf.width + 44, pillH);
      textInfo('pill', pf, innerMaxW - 44);
    }

    // 값 (히어로 큰 글씨)
    var labelBandH = 38;
    var labelCenterY = hero.y + hero.h - 42;
    var valueTop = model.pill ? hero.y + 20 + pillH + 8 : hero.y + 14;
    var valueBottom = labelCenterY - 24;
    var valueCenterY = (valueTop + valueBottom) / 2;
    var val = fitSingleLine(ctx, String(model.value), {
      weight: 900, family: famValue, maxSize: model.valueMaxSize || 150, minSize: 54, step: 2, maxWidth: innerMaxW
    });
    var valStroke = lang === 'ko' ? Math.max(1.4, val.size * 0.022) : 0;
    drawLinesMiddle(ctx, [val.text], innerX, valueCenterY - val.size * 0.62, val.size * 1.24, {
      weight: 900, size: val.size, family: famValue, color: model.valueColor || t.accent, stroke: valStroke
    });
    block('value', innerX, valueCenterY - val.size * 0.55, val.width, val.size * 1.1);
    textInfo('value', val, innerMaxW);

    // 값 설명
    var lab = fitSingleLine(ctx, model.valueLabel, {
      weight: 600, family: famText, maxSize: 30, minSize: 20, step: 1, maxWidth: innerMaxW
    });
    setFont(ctx, 600, lab.size, famText);
    ctx.fillStyle = t.ink2;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(lab.text, innerX, labelCenterY);
    block('valueLabel', innerX, labelCenterY - labelBandH / 2, innerMaxW, labelBandH);
    textInfo('valueLabel', lab, innerMaxW);

    // 일러스트
    if (vis) {
      var vx = innerRight - vis.w;
      var vy = hero.y + (hero.h - vis.h) / 2;
      drawVisual(ctx, model, vx, vy, t);
      block('visual', vx, vy, vis.w, vis.h);
    }

    y = hero.y + hero.h + 14;

    /* ---------- 지표 3칸 ---------- */
    var metricH = 96, metricGap = 16;
    var metricW = (contentW - metricGap * 2) / 3;
    var metricAccent = model.metricAccent || t.accent;
    var mTextW = metricW - 42 - 20;
    var mi;
    for (mi = 0; mi < 3; mi++) {
      var m = model.metrics[mi] || { label: '', value: '' };
      var mx = M + mi * (metricW + metricGap);
      rr(ctx, mx, y, metricW, metricH, 22);
      ctx.fillStyle = t.panel;
      ctx.fill();
      ctx.strokeStyle = t.line;
      ctx.lineWidth = 2;
      ctx.stroke();
      rr(ctx, mx + 16, y + 20, 10, metricH - 40, 5);
      ctx.fillStyle = metricAccent;
      ctx.fill();

      var mlab = fitSingleLine(ctx, m.label, { weight: 600, family: famText, maxSize: 21, minSize: 15, step: 1, maxWidth: mTextW });
      setFont(ctx, 600, mlab.size, famText);
      ctx.fillStyle = t.ink3;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(mlab.text, mx + 42, y + 25);

      var mval = fitSingleLine(ctx, m.value, { weight: 800, family: famValue, maxSize: 36, minSize: 21, step: 2, maxWidth: mTextW });
      var mvStroke = lang === 'ko' ? Math.max(0.8, mval.size * 0.02) : 0;
      drawLinesMiddle(ctx, [mval.text], mx + 42, y + 64 - mval.size * 0.6, mval.size * 1.2, {
        weight: 800, size: mval.size, family: famValue, color: metricAccent, stroke: mvStroke
      });
      block('metric' + mi, mx, y, metricW, metricH);
      textInfo('metric' + mi + '.label', mlab, mTextW);
      textInfo('metric' + mi + '.value', mval, mTextW);
    }
    block('metrics', M, y, contentW, metricH);
    y += metricH + 22;

    /* ---------- 추천 액션 2~3줄 ---------- */
    var alW = drawTracked(ctx, model.actionsLabel, M, y + 11, { weight: 800, size: 21, family: famText, color: t.accent2, tracking: 1.3 });
    ctx.strokeStyle = t.line;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(M + Math.min(alW, contentW - 60) + 16, y + 12);
    ctx.lineTo(W - M, y + 12);
    ctx.stroke();
    block('actionsLabel', M, y, contentW, 24);
    y += 26;
    var actionsTop = y;

    var acts = (model.actions || []).slice(0, 3);
    var textX = M + 48;
    var textMaxW = contentW - 48;
    var fits = [];
    var i, totalH = 0;
    for (i = 0; i < acts.length; i++) {
      var fit = fitText(ctx, String(acts[i]), {
        weight: 600, family: famText, maxWidth: textMaxW, maxLines: 1,
        maxSize: 30, minSize: 23, step: 1, lineHeight: 1.28
      });
      if (fit.truncated) {
        fit = fitText(ctx, String(acts[i]), {
          weight: 600, family: famText, maxWidth: textMaxW, maxLines: 2,
          maxSize: 27, minSize: 21, step: 1, lineHeight: 1.26
        });
      }
      fits.push(fit);
      totalH += Math.max(42, fit.height + 4);
    }

    var divY = 974;
    // 액션 블록이 푸터 구분선을 넘으면 압축 모드로 다시 맞춤
    if (y + totalH > divY - 8) {
      totalH = 0;
      for (i = 0; i < acts.length; i++) {
        var fitC = fitText(ctx, String(acts[i]), {
          weight: 600, family: famText, maxWidth: textMaxW, maxLines: 1,
          maxSize: 27, minSize: 21, step: 1, lineHeight: 1.24
        });
        fits[i] = fitC;
        totalH += Math.max(37, fitC.height + 2);
      }
    }
    var rowHBase = (y + totalH > divY - 8) ? 37 : 42;

    for (i = 0; i < fits.length; i++) {
      var f = fits[i];
      var rowTop = y;
      var rowH = Math.max(rowHBase, f.height + (rowHBase === 42 ? 4 : 2));
      var cy = rowTop + rowHBase / 2 - 1;
      // 번호 배지
      ctx.beginPath();
      ctx.arc(M + 17, cy, 16, 0, Math.PI * 2);
      ctx.fillStyle = t.soft;
      ctx.fill();
      setFont(ctx, 800, 20, famText);
      ctx.fillStyle = t.accent;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(String(i + 1), M + 17, cy + 1);
      // 액션 문장
      drawLinesMiddle(ctx, f.lines, textX, rowTop + 2, f.lineHeight, {
        weight: 600, size: f.size, family: famText, color: t.ink
      });
      block('action' + i, M, rowTop, contentW, rowH);
      textInfo('action' + i, f, textMaxW);
      y = rowTop + rowH;
    }
    block('actions', M, actionsTop, contentW, y - actionsTop);

    if (y > divY - 6) layout.warnings.push('actions overflow past divider: bottom=' + Math.round(y) + ', divider=' + divY);

    /* ---------- 푸터: 구분선 + 안내문 + 워터마크 ---------- */
    ctx.strokeStyle = t.line;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(M, divY);
    ctx.lineTo(W - M, divY);
    ctx.stroke();
    ctx.strokeStyle = t.accent;
    ctx.lineWidth = 5;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(M + 3, divY);
    ctx.lineTo(M + 86, divY);
    ctx.stroke();
    ctx.lineCap = 'butt';
    block('divider', M, divY - 3, contentW, 6);

    var wmCenterY = 1014;
    var wmDomain = (model.watermark && model.watermark.domain) || t.domain;
    var wmPath = (model.watermark && model.watermark.path) || '';
    var famDomain = lang === 'ko' ? famTitle : famText;
    setFont(ctx, 800, 28, famDomain);
    var domainW = ctx.measureText(wmDomain).width;
    var pathW = 0;
    if (wmPath) {
      setFont(ctx, 600, 24, famText);
      pathW = ctx.measureText(wmPath).width;
    }
    var wmTotalW = domainW + pathW;
    var wmX = W - M - wmTotalW;
    setFont(ctx, 800, 28, famDomain);
    ctx.fillStyle = t.ink;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    if (lang === 'ko') {
      ctx.strokeStyle = t.ink;
      ctx.lineWidth = 0.7;
      ctx.strokeText(wmDomain, wmX, wmCenterY);
    }
    ctx.fillText(wmDomain, wmX, wmCenterY);
    if (wmPath) {
      setFont(ctx, 600, 24, famText);
      ctx.fillStyle = t.ink3;
      ctx.fillText(wmPath, wmX + domainW + 2, wmCenterY + 1);
    }
    block('watermark', wmX, wmCenterY - 18, wmTotalW, 36);

    var noteMaxW = wmX - M - 34;
    var note = fitSingleLine(ctx, model.footerNote, {
      weight: 600, family: famText, maxSize: 24, minSize: 15, step: 1, maxWidth: noteMaxW
    });
    if (note.truncated) layout.warnings.push('footerNote truncated');
    setFont(ctx, 600, note.size, famText);
    ctx.fillStyle = t.ink3;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(note.text, M, wmCenterY + 1);
    block('footerNote', M, wmCenterY - 16, noteMaxW, 32);
    textInfo('footerNote', note, noteMaxW);

    // 텍스트 잘림 경고
    for (var ti = 0; ti < layout.texts.length; ti++) {
      if (layout.texts[ti].truncated) layout.warnings.push('text truncated: ' + layout.texts[ti].name);
    }

    ctx.restore();
    delete t._famText;
    return layout;
  }

  /* ======================================================================
   * 7. 공개 API — 렌더
   * ==================================================================== */

  function createCanvas() {
    var c = document.createElement('canvas');
    c.width = SIZE;
    c.height = SIZE;
    return c;
  }

  function renderInto(canvasEl, template, data, opts) {
    if (!canvasEl || typeof canvasEl.getContext !== 'function') {
      throw new Error('ShareCard.renderInto: canvas element required');
    }
    var model = buildModel(template, data, opts);
    if (canvasEl.width !== SIZE) canvasEl.width = SIZE;
    if (canvasEl.height !== SIZE) canvasEl.height = SIZE;
    var ctx = canvasEl.getContext('2d');
    var layout = drawCard(ctx, model);
    return { canvas: canvasEl, model: model, layout: layout };
  }

  function render(template, data, opts) {
    var canvas = createCanvas();
    return renderInto(canvas, template, data, opts);
  }

  function toDataURL(template, data, opts) {
    return render(template, data, opts).canvas.toDataURL('image/png');
  }

  function canvasToBlob(canvas) {
    return new Promise(function (resolve, reject) {
      if (canvas.toBlob) {
        canvas.toBlob(function (b) {
          if (b) resolve(b);
          else reject(new Error('ShareCard: canvas.toBlob returned null'));
        }, 'image/png');
        return;
      }
      try {
        var parts = canvas.toDataURL('image/png').split(',');
        var bin = atob(parts[1]);
        var arr = new Uint8Array(bin.length);
        for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
        resolve(new Blob([arr], { type: 'image/png' }));
      } catch (e) { reject(e); }
    });
  }

  function toBlob(template, data, opts) {
    return ready().then(function () {
      var r = render(template, data, opts);
      var filename = sanitizeFilename((opts && opts.filename) || r.model.filename);
      return canvasToBlob(r.canvas).then(function (blob) {
        return { blob: blob, filename: filename, canvas: r.canvas, model: r.model, layout: r.layout };
      });
    });
  }

  /* ======================================================================
   * 8. 공유·다운로드·길게 저장 안내 모달
   * ==================================================================== */

  var STYLE_ID = 'sharecard-kit-style';

  function uaString() {
    try { return (typeof navigator !== 'undefined' && navigator.userAgent) || ''; } catch (e) { return ''; }
  }

  function isIOS() {
    var u = uaString();
    if (/iPad|iPhone|iPod/.test(u)) return true;
    try {
      if (/Macintosh/.test(u) && typeof document !== 'undefined' && 'ontouchend' in document) return true;
    } catch (e) {}
    return false;
  }

  /** 카카오톡·인스타·네이버·라인·앱 내장 웹뷰 감지 */
  function isInAppWebView() {
    var u = uaString();
    if (/KAKAOTALK|NAVER\(inapp|Instagram|FBAN|FBAV|FBIOS|Line\/|DaumApps|Daum\(inapp|everytime|TikTok|Twitter|Snapchat|MicroMessenger|; wv\)|WebView|GSA\//i.test(u)) return true;
    if (isIOS() && !/Safari\//.test(u) && !/CriOS|FxiOS/.test(u)) return true;
    return false;
  }

  function triggerDownload(blob, filename) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.rel = 'noopener';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () {
      try { document.body.removeChild(a); } catch (e) {}
      try { URL.revokeObjectURL(url); } catch (e) {}
    }, 1500);
  }

  var GUIDE_COPY = {
    ko: {
      title: '이미지 저장 방법',
      desc: '아래 이미지를 <b>길게 눌러(터치 앤 홀드)</b> <b>‘사진에 저장’</b>을 선택하세요.',
      sub: '인스타·카톡 같은 앱 안에서는 길게 저장이 가장 확실해요.',
      download: '대신 다운로드',
      close: '닫기',
      imgAlt: '저장할 진단 카드 이미지'
    },
    en: {
      title: 'Save the image',
      desc: 'Touch and hold (long-press) the image below, then choose <b>“Save Image”</b>.',
      sub: 'Inside in-app browsers, long-press is the most reliable way to save.',
      download: 'Download instead',
      close: 'Close',
      imgAlt: 'Share card image to save'
    },
    ja: {
      title: '画像を保存',
      desc: '下の画像を長押しして<b>「写真に保存」</b>を選んでください。',
      sub: 'アプリ内ブラウザでは長押し保存が確実です。',
      download: 'ダウンロード',
      close: '閉じる',
      imgAlt: '保存する診断カード画像'
    }
  };

  function ensureGuideStyle() {
    if (typeof document === 'undefined' || document.getElementById(STYLE_ID)) return;
    var css = [
      '.scg-overlay{position:fixed;inset:0;z-index:2147483000;background:rgba(12,16,24,.62);display:flex;align-items:center;justify-content:center;padding:16px;box-sizing:border-box;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Apple SD Gothic Neo","Noto Sans KR","Noto Sans JP",sans-serif;}',
      '.scg-panel{width:100%;max-width:420px;max-height:94vh;overflow:auto;background:#ffffff;border-radius:22px;padding:16px 18px 14px;box-shadow:0 24px 60px rgba(0,0,0,.35);color:#1e1b16;box-sizing:border-box;}',
      '.scg-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 8px;}',
      '.scg-title{margin:0;font-size:18px;font-weight:800;letter-spacing:-.01em;line-height:1.3;}',
      '.scg-x{appearance:none;border:0;background:#f1ece2;color:#4a443a;font-weight:800;font-size:15px;line-height:1;border-radius:999px;width:34px;height:34px;cursor:pointer;flex:none;}',
      '.scg-desc{margin:0 0 10px;font-size:14.5px;line-height:1.55;color:#3d382f;}',
      '.scg-desc b{color:#1e1b16;}',
      '.scg-img{display:block;width:100%;height:auto;max-height:56vh;object-fit:contain;border-radius:14px;border:1px solid #e6dfd2;margin:0 auto 10px;-webkit-touch-callout:default;user-select:auto;-webkit-user-select:auto;}',
      '.scg-sub{margin:0 0 12px;font-size:12.5px;line-height:1.5;color:#7b7264;}',
      '.scg-actions{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;}',
      '.scg-btn{appearance:none;border:0;border-radius:12px;padding:11px 16px;font-size:14.5px;font-weight:800;cursor:pointer;font-family:inherit;}',
      '.scg-btn-primary{background:#1f5b4f;color:#ffffff;}',
      '.scg-btn-ghost{background:#f1ece2;color:#3d382f;}'
    ].join('');
    var el = document.createElement('style');
    el.id = STYLE_ID;
    el.textContent = css;
    document.head.appendChild(el);
  }

  function hideGuide() {
    if (typeof document === 'undefined') return;
    var el = document.getElementById('sharecard-guide-overlay');
    if (el) {
      if (el._scOnKey) document.removeEventListener('keydown', el._scOnKey);
      if (el.parentNode) el.parentNode.removeChild(el);
    }
  }

  /**
   * "길게 눌러 저장" 안내 모달.
   * opts: { lang, filename, blob, dataUrl, onDownload, onClose }
   */
  function showGuide(dataUrlOrOpts, maybeOpts) {
    if (typeof document === 'undefined') return null;
    var opts;
    var dataUrl;
    if (typeof dataUrlOrOpts === 'string') {
      dataUrl = dataUrlOrOpts;
      opts = maybeOpts || {};
    } else {
      opts = dataUrlOrOpts || {};
      dataUrl = opts.dataUrl || '';
    }
    ensureGuideStyle();
    hideGuide();

    var lang = GUIDE_COPY[opts.lang] ? opts.lang : 'ko';
    var C = GUIDE_COPY[lang];
    var filename = sanitizeFilename(opts.filename || 'share-card.png');

    var overlay = document.createElement('div');
    overlay.className = 'scg-overlay';
    overlay.id = 'sharecard-guide-overlay';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-label', C.title);

    var panel = document.createElement('div');
    panel.className = 'scg-panel';

    var head = document.createElement('div');
    head.className = 'scg-head';
    var h = document.createElement('h2');
    h.className = 'scg-title';
    h.textContent = C.title;
    var xBtn = document.createElement('button');
    xBtn.type = 'button';
    xBtn.className = 'scg-x';
    xBtn.setAttribute('aria-label', C.close);
    xBtn.textContent = '✕';
    head.appendChild(h);
    head.appendChild(xBtn);

    var desc = document.createElement('p');
    desc.className = 'scg-desc';
    desc.innerHTML = C.desc;

    var img = document.createElement('img');
    img.className = 'scg-img';
    img.alt = C.imgAlt;
    img.src = dataUrl || '';

    var sub = document.createElement('p');
    sub.className = 'scg-sub';
    sub.textContent = C.sub;

    var actions = document.createElement('div');
    actions.className = 'scg-actions';
    var dl = document.createElement('button');
    dl.type = 'button';
    dl.className = 'scg-btn scg-btn-primary';
    dl.textContent = C.download;
    dl.addEventListener('click', function () {
      if (typeof opts.onDownload === 'function') { opts.onDownload(); return; }
      if (opts.blob) {
        triggerDownload(opts.blob, filename);
      } else if (dataUrl) {
        var a = document.createElement('a');
        a.href = dataUrl;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
      }
    });
    var closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'scg-btn scg-btn-ghost';
    closeBtn.textContent = C.close;
    actions.appendChild(dl);
    actions.appendChild(closeBtn);

    panel.appendChild(head);
    panel.appendChild(desc);
    panel.appendChild(img);
    panel.appendChild(sub);
    panel.appendChild(actions);
    overlay.appendChild(panel);

    function close() {
      hideGuide();
      if (typeof opts.onClose === 'function') opts.onClose();
    }
    xBtn.addEventListener('click', close);
    closeBtn.addEventListener('click', close);
    overlay.addEventListener('click', function (ev) { if (ev.target === overlay) close(); });
    overlay._scOnKey = function (ev) { if (ev.key === 'Escape') close(); };
    document.addEventListener('keydown', overlay._scOnKey);
    document.body.appendChild(overlay);
    return overlay;
  }

  /**
   * PNG 생성 후 공유 흐름 실행.
   * mode: 'auto'(기본) | 'share' | 'download' | 'guide'
   * 반환: Promise<{ method: 'share'|'download'|'guide', aborted?, filename, blob, canvas, model }>
   */
  function share(template, data, opts) {
    opts = opts || {};
    return ready().then(function () {
      var r = render(template, data, opts);
      var model = r.model;
      var filename = sanitizeFilename(opts.filename || model.filename || (template + '.png'));
      var title = opts.title || model.shareTitle || '';
      var text = opts.text != null ? opts.text : (model.shareText || '');
      var mode = opts.mode || 'auto';

      return canvasToBlob(r.canvas).then(function (blob) {
        var env = { ios: isIOS(), webview: isInAppWebView(), canShare: false };
        var file = null;
        try {
          if (typeof File === 'function') file = new File([blob], filename, { type: 'image/png' });
          env.canShare = !!(file
            && typeof navigator !== 'undefined'
            && typeof navigator.share === 'function'
            && typeof navigator.canShare === 'function'
            && navigator.canShare({ files: [file] }));
        } catch (e) { env.canShare = false; }

        function done(res) {
          res.filename = filename;
          res.blob = blob;
          res.canvas = r.canvas;
          res.model = r.model;
          res.env = env;
          if (typeof opts.onResult === 'function') { try { opts.onResult(res); } catch (e) {} }
          return res;
        }
        function guide() {
          var dataUrl = r.canvas.toDataURL('image/png');
          showGuide(dataUrl, { lang: model.lang, filename: filename, blob: blob, onClose: opts.onClose });
          return done({ method: 'guide' });
        }
        function download() {
          triggerDownload(blob, filename);
          return done({ method: 'download' });
        }

        if (mode === 'guide') return guide();
        if (mode === 'download') return download();
        if (mode !== 'share' && env.webview) return guide();

        if (mode === 'share' || mode === 'auto') {
          if (env.canShare && file) {
            var payload = { files: [file], title: title };
            if (text) payload.text = text;
            return Promise.resolve()
              .then(function () { return navigator.share(payload); })
              .then(function () { return done({ method: 'share' }); })
              .catch(function (err) {
                if (err && err.name === 'AbortError') return done({ method: 'share', aborted: true });
                // 실패: iOS/인앱 웹뷰는 길게 저장 안내, 그 외는 다운로드
                return (env.ios || env.webview) ? guide() : download();
              });
          }
          return (env.ios || env.webview) ? guide() : download();
        }
        return done({ method: 'none' });
      });
    });
  }

  /** 버튼에 공유 핸들러 연결. dataOrFn은 객체 또는 () => 데이터 함수 */
  function bind(el, template, dataOrFn, opts) {
    if (!el || !el.addEventListener) return null;
    opts = opts || {};
    var busy = false;
    function onClick(ev) {
      if (ev && ev.preventDefault) ev.preventDefault();
      if (busy) return;
      busy = true;
      var data = typeof dataOrFn === 'function' ? dataOrFn() : dataOrFn;
      share(template, data, opts).then(function (res) {
        if (typeof opts.onDone === 'function') opts.onDone(res);
      }, function (err) {
        if (typeof opts.onError === 'function') opts.onError(err);
      }).then(function () { busy = false; });
    }
    el.addEventListener('click', onClick);
    return function unbind() { el.removeEventListener('click', onClick); };
  }

  function ready() {
    try {
      if (typeof document !== 'undefined' && document.fonts && document.fonts.ready) {
        return document.fonts.ready.then(function () {}, function () {});
      }
    } catch (e) {}
    return Promise.resolve();
  }

  function capabilities() {
    var hasShare = false, hasCanShare = false;
    try {
      hasShare = typeof navigator !== 'undefined' && typeof navigator.share === 'function';
      hasCanShare = typeof navigator !== 'undefined' && typeof navigator.canShare === 'function';
    } catch (e) {}
    return {
      shareApi: hasShare,
      canShareApi: hasCanShare,
      ios: isIOS(),
      webview: isInAppWebView(),
      userAgent: uaString()
    };
  }

  /* ======================================================================
   * 9. 샘플 데이터
   * ==================================================================== */

  function shiftSampleOffDays(year, month, type, startDay) {
    // 격일(2일 주기) 기준: startDay가 휴무일일 때의 휴무일 목록
    var days = new Date(Date.UTC(year, month, 0)).getUTCDate();
    var out = [];
    var start = Date.UTC(year, month - 1, startDay);
    for (var d = 1; d <= days; d++) {
      var diff = Math.round((Date.UTC(year, month - 1, d) - start) / 86400000);
      if (((diff % 2) + 2) % 2 === 0) out.push(d);
    }
    return out;
  }

  var SAMPLES = {
    pillow: { position: 'side', shoulder: 'mid', mattress: 'mid' },
    condensation: { roomType: 'small', pyeong: 5, count: 1, W: 150, H: 150, sheetTotal: 2, rolls: 1, mouldTotal: 6.6, pieceW: 75, pieceH: 150, pieces: 2 },
    shift: {
      label: '아버지', type: 2, year: 2026, month: 12,
      ruleThisMonth: '홀수일 휴무', ruleNextMonth: '짝수일 휴무 (1월 2일 토)',
      todayDate: 27, todayOff: true,
      nextOff: '12월 29일 (화) · 2일 뒤',
      offDays: shiftSampleOffDays(2026, 12, 2, 27)
    },
    humidity: { indoorC: 20, rh: 55, outdoorC: 5 },
    'humidity:ja': { indoorC: 20, rh: 68, outdoorC: -3 },
    nightair: {
      region: '양주시', regionKey: 'yangju', level: '높음', levelKey: 'high',
      lowC: -4.9, lowHour: '22시', humidityPct: 99, dewC: -5.1, windKmh: 8.6,
      ventWindow: '21:00~21:15', ventMinutes: 15, ventDay: '오늘', ventLabel: '21:00~21:15',
      rhCeilingOldPct: 41, windowLabel: '오늘 20시 ~ 내일 06시',
      updatedLabel: '12월 27일(일) 20:34 KST'
    }
  };

  function sample(template, lang) {
    var key = (template === 'humidity' && lang === 'ja') ? 'humidity:ja' : template;
    var src = SAMPLES[key] || {};
    var out = {};
    for (var k in src) {
      if (Object.prototype.toString.call(src[k]) === '[object Array]') out[k] = src[k].slice();
      else if (src[k] && typeof src[k] === 'object') out[k] = assign({}, src[k]);
      else out[k] = src[k];
    }
    return out;
  }

  /* ======================================================================
   * 내보내기
   * ==================================================================== */

  return {
    version: VERSION,
    SIZE: SIZE,
    TEMPLATES: TEMPLATES.slice(),
    TEMPLATE_LANGS: assign({}, TEMPLATE_LANGS),
    SAMPLES: SAMPLES,
    sample: sample,
    buildModel: buildModel,
    render: render,
    renderInto: renderInto,
    toDataURL: toDataURL,
    toBlob: toBlob,
    share: share,
    bind: bind,
    showGuide: showGuide,
    hideGuide: hideGuide,
    ready: ready,
    capabilities: capabilities,
    isIOS: isIOS,
    isInAppWebView: isInAppWebView,
    assessHumidity: assessHumidity,
    dewPointC: dewPointC,
    glassTempC: glassTempC,
    internals: {
      tokenize: tokenize,
      wrapText: wrapText,
      fitText: fitText,
      fitSingleLine: fitSingleLine,
      ellipsize: ellipsize,
      fmtSigned: fmtSigned,
      fmtTempC: fmtTempC
    }
  };
});
