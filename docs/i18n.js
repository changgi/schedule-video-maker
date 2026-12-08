/*!
 * KO/EN bilingual switch — dictionary overlay, zero network requests.
 *
 *   <script src="i18n.js" data-theme="light" data-slot=".topbar__inner" defer></script>
 *
 * Reads ?lang=en · writes <html lang="en" data-lang="en"> so hub-nav.js follows.
 * The KO/EN control sits in the page header (data-slot) and falls back to a fixed pill.
 * Dictionary keys are Korean strings exactly as rendered; values are the English edition.
 * Inline markup (<em>, <b>, <a>) is allowed in values.
 */
(function () {
  'use strict';

  var DICT = {
"# 옵션으로 한 번만 다르게": "# change one render with flags",
"(필수) 일정 JSON": "(required) schedule JSON",
"01_january/photos·videos 처럼 월별 폴더에 넣기만 하면 순서대로.": "Drop files into monthly folders like 01_january/photos and videos, and they play in order.",
"12개월 일정": "12-month schedule",
"12개월 일정을,": "A 12-month calendar,",
"12개월 일정을, 노래하듯 읽는 영상으로.": "A 12-month calendar,<br><span class=\"grad\">sung line by line</span>.",
"1월 - 신년 교육 개강": "January — new-year training opens",
"5가지 전환": "Five transitions",
"CLI 옵션": "CLI flags",
"CLI 우선 규칙": "CLI wins",
"Claude 웹세션 산출물을 정리한 공개 아카이브 · 원본 저장소 changgi/schedule-video-maker · GitHub Pages(docs/)로 게시": "A public archive of Claude web-session output · original repository <code>changgi/schedule-video-maker</code> · published with GitHub Pages (<code>docs/</code>)",
"Claude 웹세션 아카이브 · 영상 자동화 · 2026-12-06": "Claude web-session archive · video automation · 2026-12-06",
"GitHub 저장소": "GitHub repository",
"JSON 스키마 하나로 반복 생산": "Repeatable output from one JSON schema",
"Python 3.9+ · FFmpeg · 한글 폰트": "Python 3.9+ · FFmpeg · a Korean font",
"README 전문": "Full README",
"© 2026 송창기 · 공개 아카이브 저장소": "© 2026 Changgi Song · public archive repository",
"│ └── ... 12개월": "│   └── ... 12 months",
"└── output.mp4 # 생성 결과": "└── output.mp4       # rendered result",
"├── media/ # 입력 (저장소에는 비어 있음)": "├── media/           # input (empty in the repository)",
"├── schedule.json # config + items[12]": "├── schedule.json    # config + items[12]",
"├── video_maker.py # v2.1 · Pillow + FFmpeg (19.6KB)": "├── video_maker.py   # v2.1 · Pillow + FFmpeg (19.6KB)",
"값": "Value",
"공개 전 점검": "Pre-publish check",
"구조": "Structure",
"구조와 규모": "Structure and scale",
"기능": "Features",
"기본값": "Default",
"기본값은 JSON config, 한 번만 다르게 뽑을 때는 CLI 옵션.": "Defaults come from the JSON config; when one render needs to differ, a CLI flag.",
"노래하듯 읽는 영상": "sung line by line",
"렌더 엔진": "Render engine",
"미디어 폴더": "Media folders",
"배경 음악/음성과 외부 SRT를 함께 받아 합성.": "Takes background music or voice and an external SRT and mixes them in.",
"배경 음악·음성": "Background music or voice",
"변경 이력": "Changelog",
"본문으로 건너뛰기": "Skip to content",
"사진 표시 시간": "seconds each still is shown",
"설계 규칙": "Design rule",
"송창기": "Changgi Song",
"송창기 · Archive": "Changgi Song · Archive",
"쇼케이스 v1.0.0 · 최종 갱신 2026-12-08": "Showcase v1.0.0 · last updated 2026-12-08",
"실행": "Run",
"실행 안내": "Run guide",
"오디오·외부 자막": "Audio and external subtitles",
"옵션": "Flag",
"옵션표 보기": "See the flag table",
"외부 자막 SRT": "External SRT subtitles",
"월 항목": "Month items",
"월별 사진 폴더": "folder of photos for the month",
"월별 항목마다 제목·사진 폴더·표시 시간·자막을 지정하면, 자막이 한 줄씩 밝아지는 카라오케 영상이 나옵니다. 세로/가로 배치, 자막 색, 5가지 전환은 CLI 옵션으로 덮어쓸 수 있고, CLI가 항상 schedule.json의 설정보다 우선합니다.": "Set a title, photo folder, display time and subtitle for each month, and out comes a karaoke video whose subtitles light up line by line. Portrait or landscape, subtitle colour and five transitions can be overridden by CLI flags, and the CLI always wins over the settings in <code>schedule.json</code>.",
"월별 항목에 제목·미디어 폴더·사진 표시 시간·자막을 지정.": "Each month carries a title, a media folder, a still-image duration and subtitles.",
"이 페이지는 docs/의 정적 쇼케이스입니다. 저장소를 클론한 뒤 위 03 / GET STARTED의 명령과 README.md 절차를 그대로 따르면 됩니다.": "This page is the static showcase in <code>docs/</code>. Clone the repository, then follow the commands under <b>03 / GET STARTED</b> above and the steps in <code>README.md</code>.",
"일정 JSON 하나로 만드는 카라오케 자막 영상": "Karaoke-subtitle video from a single schedule JSON",
"일정표가 곧 편집 대본": "The schedule is the edit script",
"저장소 · 문서": "Repository · docs",
"저장소에는 렌더 결과물이나 개인 사진이 들어 있지 않습니다.": "The repository holds no rendered output and no personal photos.",
"저장소에는 렌더 결과물이나 개인 사진이 들어 있지 않습니다. media/는 비어 있고, 폰트 경로만 환경에 맞게 바꾸면 됩니다. public 저장소입니다.": "The repository holds no rendered output and no personal photos. <code>media/</code> is empty, and only the font path needs to match your machine. This is a <b>public</b> repository.",
"전환 효과": "Transitions",
"제품군": "Product family",
"주요 섹션": "Main sections",
"출처 · 고지": "Sources · notices",
"카라오케 자막": "Karaoke subtitles",
"키": "Key",
"포트폴리오": "Portfolio",
"한 줄 렌더": "Render in one line",
"현재 읽는 줄은 밝게, 나머지는 회색. 줄 단위 페이드 0.15초.": "The line being read is bright, the rest grey; a 0.15s fade per line."
};
  var RULES = [];
  var TITLE_EN = "schedule-video-maker v2.1 — karaoke-subtitle videos from one schedule JSON";
  var META_EN = {"description": "A schedule.json plus a photo/video folder is all it takes to auto-generate a 12-month promo video. Pillow + FFmpeg, line-by-line karaoke highlight and five transitions.", "og:title": "schedule-video-maker v2.1 — karaoke-subtitle videos from one schedule JSON", "og:description": "A schedule.json plus a photo/video folder is all it takes to auto-generate a 12-month promo video. Pillow + FFmpeg, line-by-line karaoke highlight and five transitions.", "twitter:title": "schedule-video-maker v2.1 — karaoke-subtitle videos from one schedule JSON", "twitter:description": "A schedule.json plus a photo/video folder is all it takes to auto-generate a 12-month promo video. Pillow + FFmpeg, line-by-line karaoke highlight and five transitions.", "og:image:alt": "schedule-video-maker v2.1 — karaoke-subtitle videos from one schedule JSON"};
  var SITE_CSS = "";

  var KO = /[\uac00-\ud7af]/;
  var KO_G = /[\uac00-\ud7af]/g;
  var script = document.currentScript || document.querySelector('script[src*="i18n.js"]');
  var ds = (script && script.dataset) || {};
  var theme = ds.theme || 'light';
  var slotSel = ds.slot || '';

  var params;
  try { params = new URLSearchParams(location.search); } catch (e) { params = null; }

  /* ── 접속 환경 자동 언어 (2026-12-08) ──────────────────────────────────────
     우선순위: ① ?lang=ko|en  ② KO|EN 을 직접 눌러 저장한 localStorage  ③ 자동 판별.
     시간대가 Asia/Seoul 이거나 브라우저 언어가 ko* 이면 한국어, 그 외(해외 시간대 +
     비한국어 브라우저)면 영어. 외부 네트워크 요청 없음 — Intl·localStorage 만 쓴다. */
  var LKEY = 'ls-lang:' + (location.pathname.split('/')[1] || 'root');
  var qLang = '', savedLang = '';
  try { qLang = String((params && params.get('lang')) || '').toLowerCase(); } catch (e) { qLang = ''; }
  try { savedLang = String(localStorage.getItem(LKEY) || '').toLowerCase(); } catch (e) { savedLang = ''; }

  function autoLang() {
    try {
      var tz = '';
      try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { tz = ''; }
      var nl = ((navigator.languages && navigator.languages[0]) || navigator.language || '').toLowerCase();
      if (tz === 'Asia/Seoul' || nl.indexOf('ko') === 0) return 'ko';
    } catch (e) { /* noop */ }
    return 'en';
  }

  var LANG = (qLang === 'ko' || qLang === 'en') ? qLang
           : (savedLang === 'ko' || savedLang === 'en') ? savedLang
           : autoLang();
  var isEN = LANG === 'en';

  /* 자동으로 정한 언어도 주소에 반영한다 — 일부 앱 스크립트가 ?lang= 을 직접 읽어
     데이터 라벨·영문 스냅샷을 고르기 때문(예: regional-balance-finder·semi-dashboard).
     방문 기록을 늘리지 않도록 replaceState 로만 바꾼다. */
  if (!qLang) {
    try {
      var u0 = new URL(location.href);
      u0.searchParams.set('lang', LANG);
      history.replaceState(null, '', u0.pathname + (u0.search || '') + u0.hash);
    } catch (e) { /* noop */ }
  }

  /* KO|EN 을 직접 누르면 그 선택을 저장한다 — 해외에서도 한국어로 고정되고 다음 방문에도 유지된다 */
  document.addEventListener('click', function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest('.ls a[lang], #lang-switch a[lang]') : null;
    if (!a) return;
    var v = String(a.getAttribute('hreflang') || a.getAttribute('lang') || '').toLowerCase();
    if (v !== 'ko' && v !== 'en') return;
    try { localStorage.setItem(LKEY, v); } catch (e) { /* noop */ }
  }, true);

  function norm(s) { return String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); }

  function lookup(s) {
    var k = norm(s);
    if (!k || !KO.test(k)) return null;
    return Object.prototype.hasOwnProperty.call(DICT, k) ? DICT[k] : null;
  }

  /* Dynamic strings (counts, dates, numbers) — an ordered rule list per site. */
  /* 억원 → KRW with a readable magnitude (437억원 → KRW 43.7bn, 74,000억원 → KRW 7.4tn). */
  function eok(n) {
    if (!isFinite(n)) return null;
    var v, u;
    if (n >= 10000) { v = n / 10000; u = 'tn'; }
    else if (n >= 10) { v = n / 10; u = 'bn'; }
    else { v = n * 100; u = 'm'; }
    var d = v >= 100 ? 0 : 1;
    return 'KRW ' + v.toFixed(d).replace(/\.0$/, '') + u;
  }

  function ruleify(s) {
    if (!KO.test(s)) return null;
    var out = s;
    for (var i = 0; i < RULES.length; i++) {
      var r = RULES[i], fmt = r[3] || '';
      try {
        if (fmt === 'eok') {
          out = out.replace(new RegExp(r[0], r[1] || 'g'), function (m, g1) {
            var t = eok(parseFloat(String(g1).replace(/,/g, '')));
            return t == null ? m : t;
          });
        } else {
          out = out.replace(new RegExp(r[0], r[1] || 'g'), r[2]);
        }
      } catch (e) { /* noop */ }
    }
    /* Accept a partial rule pass when most of the Korean is gone — the echo of a
       user's own query (?q=진료기록부) legitimately stays in Korean. */
    if (out === s) return null;
    var before = (s.match(KO_G) || []).length, after = (out.match(KO_G) || []).length;
    return !after || after <= before * 0.4 ? out : null;
  }

  var ATTRS = ['placeholder', 'aria-label', 'title', 'alt', 'aria-description'];

  function applyAttrs(root) {
    var els = root.querySelectorAll('[placeholder],[aria-label],[title],[alt],[aria-description]');
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      for (var j = 0; j < ATTRS.length; j++) {
        var a = ATTRS[j], v = el.getAttribute(a);
        if (!v || !KO.test(v)) continue;
        var t = lookup(v) || ruleify(v);
        if (t != null) el.setAttribute(a, t);
      }
    }
  }

  /* A text node inside <pre>/<code> can hold several lines; translate line by line so the
     terminal layout and its indentation survive. */
  function applyLines(n) {
    var raw = n.nodeValue;
    if (raw.indexOf('\n') < 0) return null;
    var lines = raw.split('\n'), hit = false;
    for (var i = 0; i < lines.length; i++) {
      var m = lines[i].match(/^(\s*)([\s\S]*?)(\s*)$/);
      if (!m || !KO.test(m[2])) continue;
      var t = lookup(m[2]) || ruleify(m[2]);
      if (t != null) { lines[i] = m[1] + t + m[3]; hit = true; }
    }
    return hit ? lines.join('\n') : null;
  }

  function applyTextNodes(root) {
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var jobs = [], n, t, r;
    while ((n = walker.nextNode())) {
      if (!n.nodeValue || !KO.test(n.nodeValue)) continue;
      t = lookup(n.nodeValue);
      if (t != null) { jobs.push([n, t, 1]); continue; }
      var pl = applyLines(n);
      if (pl != null) { jobs.push([n, pl, 0]); continue; }
      r = ruleify(n.nodeValue);
      if (r != null) jobs.push([n, r, 0]);
    }
    for (var i = 0; i < jobs.length; i++) {
      if (!jobs[i][2]) { jobs[i][0].nodeValue = jobs[i][1]; continue; }
      var raw = jobs[i][0].nodeValue;
      var lead = (raw.match(/^\s*/) || [''])[0];
      var trail = (raw.match(/\s*$/) || [''])[0];
      jobs[i][0].nodeValue = lead + jobs[i][1] + trail;
    }
  }

  /* Block pass: a sentence split by inline markup (<b>, <br>, <em>) is matched whole.
     Interactive or media descendants are never replaced unless the EN edition carries
     its own <a> markup, so links, buttons, images and players keep working. */
  var BLOCK_SEL = 'h1,h2,h3,h4,h5,h6,p,li,td,th,summary,figcaption,dt,dd,blockquote,caption,label,div,strong,em,b,small';
  var GUARD = 'a,button,input,select,textarea,img,svg,video,iframe,audio,[role="button"],[onclick]';

  function applyBlocks(root) {
    var els = root.querySelectorAll(BLOCK_SEL);
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!el.children.length) continue;
      if (!KO.test(el.textContent)) continue;
      var t = lookup(el.innerText) || lookup(el.textContent);
      if (t == null) continue;
      if (el.querySelector(GUARD) && t.indexOf('<a ') === -1 && t.indexOf('<button') === -1) continue;
      el.innerHTML = t;
    }
  }

  function setMeta() {
    if (!isEN) return;
    if (TITLE_EN && document.title !== TITLE_EN) document.title = TITLE_EN;
    for (var k in META_EN) {
      if (!Object.prototype.hasOwnProperty.call(META_EN, k)) continue;
      var el = document.querySelector('meta[name="' + k + '"],meta[property="' + k + '"]');
      if (el) el.setAttribute('content', META_EN[k]);
    }
  }

  function applyAll() {
    applyBlocks(document.body);
    applyTextNodes(document.body);
    applyAttrs(document.body);
    setMeta();
    document.documentElement.lang = 'en';
    document.documentElement.setAttribute('data-lang', 'en');
  }

  /* ── KO/EN control — header slot, fixed pill as fallback ─────────────────── */
  var CSS = '' +
    '.ls{--ls-line:rgba(127,127,127,.42);--ls-hover:rgba(127,127,127,.14);--ls-on:rgba(127,127,127,.20);' +
    '--ls-ink:#0f172a;color:var(--ls-ink);' +
    'display:inline-flex;align-items:center;gap:0;flex:0 0 auto;padding:2px;border:1px solid var(--ls-line);' +
    'border-radius:999px;font:800 12px/1 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;' +
    'letter-spacing:.04em;vertical-align:middle}' +
    '.ls[data-ink="light"]{--ls-ink:#f5f7fa;--ls-line:rgba(255,255,255,.30);--ls-hover:rgba(255,255,255,.12);--ls-on:rgba(255,255,255,.18)}' +
    '.ls a{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;padding:0 10px;' +
    'border-radius:999px;color:var(--ls-ink);text-decoration:none;transition:background-color .18s,color .18s}' +
    '.ls a:hover{background:var(--ls-hover)}' +
    '.ls a:focus-visible{outline:2px solid currentColor;outline-offset:2px}' +
    '.ls a[aria-current="true"]{background:var(--ls-on);text-decoration:underline;text-underline-offset:3px;text-decoration-thickness:2px}' +
    '.ls-sep{width:1px;height:14px;background:var(--ls-line)}' +
    '.ls .ls-d{display:contents}' +
    '.ls .ls-m{display:none}' +
    '@media (max-width:640px){.ls .ls-d{display:none}.ls .ls-m{display:inline-flex}}' +
    '#ls-fixed{position:fixed;left:12px;bottom:calc(12px + env(safe-area-inset-bottom));z-index:2147483000;' +
    'background:rgba(18,22,30,.86);color:#f8fafc;--ls-ink:#f8fafc;--ls-line:rgba(255,255,255,.32);' +
    '--ls-hover:rgba(255,255,255,.14);--ls-on:rgba(255,255,255,.22);' +
    '-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px);box-shadow:0 6px 22px rgba(0,0,0,.28)}' +
    '#ls-fixed[data-inv="1"]{background:rgba(255,255,255,.92);color:#0f172a;--ls-ink:#0f172a;' +
    '--ls-line:rgba(15,23,42,.18);--ls-hover:rgba(15,23,42,.06);--ls-on:rgba(15,23,42,.12)}' +
    '@media print{.ls,#ls-fixed{display:none}}';

  function hrefFor(lang) {
    var u;
    try { u = new URL(location.href); } catch (e) { return lang === 'en' ? '?lang=en' : '?'; }
    /* KO 도 ?lang=ko 로 남긴다 — 해외 접속자가 링크를 복사·북마크해도 한국어로 고정된다 */
    u.searchParams.set('lang', lang === 'en' ? 'en' : 'ko');
    return u.pathname + (u.search || '') + u.hash;
  }

  function esc(s) { return String(s).replace(/"/g, '%22').replace(/</g, '%3C'); }

  function buildSwitch() {
    if (document.getElementById('ls-fixed') || document.querySelector('.ls')) return;
    var st = document.createElement('style');
    st.textContent = CSS + SITE_CSS;
    document.head.appendChild(st);

    var box = document.createElement('div');
    box.className = 'ls';
    box.setAttribute('data-ink', ds.ink || 'dark');
    box.setAttribute('role', 'group');
    box.setAttribute('aria-label', isEN ? 'Language' : 'Language / 언어');
    box.innerHTML =
      '<span class="ls-d">' +
      '<a href="' + esc(hrefFor('ko')) + '" lang="ko" hreflang="ko"' + (isEN ? '' : ' aria-current="true"') + '>KO</a>' +
      '<span class="ls-sep" aria-hidden="true"></span>' +
      '<a href="' + esc(hrefFor('en')) + '" lang="en" hreflang="en"' + (isEN ? ' aria-current="true"' : '') + '>EN</a>' +
      '</span>' +
      '<a class="ls-m" href="' + esc(hrefFor(isEN ? 'ko' : 'en')) + '" lang="' + (isEN ? 'ko' : 'en') + '"' +
      ' hreflang="' + (isEN ? 'ko' : 'en') + '" aria-label="' + (isEN ? 'View in Korean' : 'View in English') + '">' +
      (isEN ? 'KO' : 'EN') + '</a>';

    var host = null;
    if (slotSel) {
      try { host = document.querySelector(slotSel); } catch (e) { host = null; }
    }
    if (host) {
      host.appendChild(box);
    } else {
      box.id = 'ls-fixed';
      document.body.appendChild(box);
    }
  }

  function start() {
    if (isEN) applyAll();
    buildSwitch();
    if (!isEN) return;
    // dynamic content (React views, hub-nav, tab panels) — re-apply as it appears
    var pending = false;
    var obs = new MutationObserver(function () {
      if (pending) return;
      pending = true;
      setTimeout(function () { pending = false; applyAll(); }, 60);
    });
    obs.observe(document.body, { childList: true, subtree: true, characterData: true });
  }

  function boot() {
    var delay = Number(ds.delay || 0);
    if (ds.when === 'load') setTimeout(start, delay || 150);
    else start();
  }
  if (document.readyState === 'complete') boot();
  else if (ds.when === 'load') window.addEventListener('load', boot);
  else if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
