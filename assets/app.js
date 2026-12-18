/* 박상면의 수면·공간환경 연구소 — small progressive enhancements (no dependencies) */
(function () {
  'use strict';

  var doc = document;
  var root = doc.documentElement;

  /* ---------- Theme toggle ---------- */
  var themeBtn = doc.getElementById('themeToggle');
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem('ssb-theme', next); } catch (e) {}
      var meta = doc.querySelector('meta[name="theme-color"]');
      if (meta) meta.setAttribute('content', next === 'dark' ? '#111514' : '#1f5b4f');
    });
  }

  /* ---------- Mobile nav ---------- */
  var header = doc.getElementById('siteHeader');
  var menuBtn = doc.getElementById('menuToggle');
  if (header && menuBtn) {
    menuBtn.addEventListener('click', function () {
      var open = header.classList.toggle('nav-open');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    header.querySelectorAll('.site-nav a').forEach(function (a) {
      a.addEventListener('click', function () {
        header.classList.remove('nav-open');
        menuBtn.setAttribute('aria-expanded', 'false');
      });
    });
  }

  /* ---------- Reading progress ---------- */
  var progress = doc.getElementById('readingProgress');
  var article = doc.querySelector('[data-article-body]');
  if (progress && article) {
    var updateProgress = function () {
      var rect = article.getBoundingClientRect();
      var top = rect.top + window.pageYOffset;
      var height = article.offsetHeight;
      var view = window.innerHeight;
      var scrolled = window.pageYOffset - top + view * 0.35;
      var ratio = height > 0 ? Math.min(1, Math.max(0, scrolled / height)) : 0;
      progress.style.width = (ratio * 100).toFixed(1) + '%';
    };
    window.addEventListener('scroll', updateProgress, { passive: true });
    window.addEventListener('resize', updateProgress);
    updateProgress();
  }

  /* ---------- TOC active link ---------- */
  var tocLinks = Array.prototype.slice.call(doc.querySelectorAll('.toc-list a'));
  if (tocLinks.length) {
    var headings = tocLinks
      .map(function (a) {
        var id = decodeURIComponent(a.getAttribute('href').slice(1));
        return doc.getElementById(id);
      })
      .filter(Boolean);

    var setActive = function (id) {
      tocLinks.forEach(function (a) {
        var match = decodeURIComponent(a.getAttribute('href').slice(1)) === id;
        a.classList.toggle('is-active', match);
        if (match) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
      });
    };

    if ('IntersectionObserver' in window) {
      var visible = {};
      var observer = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          visible[entry.target.id] = entry.isIntersecting;
        });
        for (var i = 0; i < headings.length; i++) {
          if (visible[headings[i].id]) { setActive(headings[i].id); return; }
        }
      }, { rootMargin: '-90px 0px -70% 0px', threshold: 0 });
      headings.forEach(function (h) { observer.observe(h); });
    }
  }

  /* ---------- CTA dialog ---------- */
  var dialog = doc.getElementById('ctaDialog');
  if (dialog) {
    var setPanel = function (which) {
      dialog.querySelectorAll('[data-dialog-panel]').forEach(function (panel) {
        panel.hidden = panel.getAttribute('data-dialog-panel') !== which;
      });
    };
    doc.querySelectorAll('[data-cta-open]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.preventDefault();
        setPanel(btn.getAttribute('data-cta-open') || 'cta');
        if (typeof dialog.showModal === 'function') dialog.showModal();
        else dialog.setAttribute('open', '');
      });
    });
    dialog.querySelectorAll('[data-dialog-close]').forEach(function (btn) {
      btn.addEventListener('click', function () { dialog.close(); });
    });
    dialog.addEventListener('click', function (e) {
      if (e.target === dialog) dialog.close();
    });
  }

  /* ---------- Toast ---------- */
  var toast = doc.getElementById('toast');
  var toastTimer = null;
  function showToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add('is-visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.classList.remove('is-visible'); }, 2200);
  }

  /* ---------- Copy link ---------- */
  doc.querySelectorAll('[data-copy-link]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var url = btn.getAttribute('data-copy-link') || window.location.href;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () { showToast('링크를 복사했습니다.'); }, function () { showToast('주소창의 링크를 복사해 주세요.'); });
      } else {
        showToast('주소창의 링크를 복사해 주세요.');
      }
    });
  });

  /* ---------- Share (native) ---------- */
  doc.querySelectorAll('[data-share]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var data = { title: doc.title, url: window.location.href };
      if (navigator.share) navigator.share(data).catch(function () {});
      else {
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(data.url).then(function () { showToast('링크를 복사했습니다.'); });
      }
    });
  });

  /* ---------- Tag filter (home) ---------- */
  var filterBar = doc.getElementById('tagFilter');
  var cards = Array.prototype.slice.call(doc.querySelectorAll('#featuredCard, #postGrid .post-card'));
  var emptyNote = doc.getElementById('emptyNote');
  if (filterBar && cards.length) {
    var buttons = Array.prototype.slice.call(filterBar.querySelectorAll('[data-filter]'));
    var params = new URLSearchParams(window.location.search);
    var initial = params.get('tag') || 'all';

    var applyFilter = function (tag, push) {
      var normalized = tag || 'all';
      var shown = 0;
      cards.forEach(function (card) {
        var tags = (card.getAttribute('data-tags') || '').split('|').map(function (t) { return t.trim(); });
        var match = normalized === 'all' || tags.indexOf(normalized) !== -1;
        card.hidden = !match;
        if (match) shown++;
      });
      buttons.forEach(function (b) {
        b.setAttribute('aria-pressed', b.getAttribute('data-filter') === normalized ? 'true' : 'false');
      });
      if (emptyNote) emptyNote.classList.toggle('is-visible', shown === 0);
      if (push && window.history && window.history.replaceState) {
        var url = new URL(window.location.href);
        if (normalized === 'all') url.searchParams.delete('tag'); else url.searchParams.set('tag', normalized);
        window.history.replaceState(null, '', url.toString());
      }
    };

    buttons.forEach(function (b) {
      b.addEventListener('click', function () { applyFilter(b.getAttribute('data-filter'), true); });
    });
    applyFilter(initial, false);
  }

  /* ---------- Footer year ---------- */
  doc.querySelectorAll('[data-year]').forEach(function (el) { el.textContent = String(new Date().getFullYear()); });
})();
