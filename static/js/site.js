/* 浪潮之巅（深讲）— 交互：进度条 / 主题 / 抽屉 / 搜索 / 目录高亮 */
(function () {
  "use strict";

  var d = document;
  var $ = function (s, r) { return (r || d).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || d).querySelectorAll(s)); };

  /* ---------- 阅读进度 ---------- */
  var bar = $("#progress");
  function onScroll() {
    if (!bar) return;
    var h = d.documentElement;
    var max = h.scrollHeight - h.clientHeight;
    bar.style.width = (max > 0 ? (h.scrollTop / max) * 100 : 0) + "%";
  }
  d.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  onScroll();

  /* ---------- 主题 ---------- */
  var themeBtn = $("#themeBtn");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var next = d.documentElement.dataset.theme === "dark" ? "light" : "dark";
      d.documentElement.dataset.theme = next;
      try { localStorage.setItem("theme", next); } catch (e) {}
    });
  }

  /* ---------- 移动端抽屉 ---------- */
  var menuBtn = $("#menuBtn"), scrim = $("#scrim");
  function closeNav() { d.body.classList.remove("nav-open"); }
  if (menuBtn) menuBtn.addEventListener("click", function () { d.body.classList.toggle("nav-open"); });
  if (scrim) scrim.addEventListener("click", closeNav);
  $$(".sidebar a").forEach(function (a) { a.addEventListener("click", closeNav); });

  /* ---------- 搜索 ---------- */
  var modal = $("#searchModal"), input = $("#searchInput"), results = $("#searchResults");
  var indexData = null, sel = -1, loading = false;

  function loadIndex(cb) {
    if (indexData) return cb();
    if (loading) return;
    loading = true;
    var url = d.body.dataset.search || "index.json";
    fetch(url, { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (j) { indexData = j; loading = false; cb(); })
      .catch(function () { loading = false; cb(new Error("load")); });
  }

  function esc(s) {
    return String(s || "").replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function openSearch() {
    if (!modal) return;
    modal.hidden = false;
    input.value = "";
    results.innerHTML = '<div class="sr-empty">输入关键词，搜全站 16 章</div>';
    input.focus();
    loadIndex(function () {});
  }
  function closeSearch() { if (modal) modal.hidden = true; }

  function render(q) {
    if (!indexData) return;
    q = q.trim().toLowerCase();
    if (!q) {
      results.innerHTML = '<div class="sr-empty">输入关键词，搜全站 16 章</div>';
      sel = -1;
      return;
    }
    var hits = [];
    indexData.forEach(function (p) {
      var title = (p.title || "").toLowerCase();
      var hook = (p.hook || "").toLowerCase();
      var text = (p.text || "").toLowerCase();
      var score = 0;
      if (title.indexOf(q) >= 0) score += 100;
      if (hook.indexOf(q) >= 0) score += 40;
      var idx = text.indexOf(q);
      if (idx >= 0) score += 10;
      if (score > 0) {
        var snip = "";
        if (idx >= 0) {
          var s = Math.max(0, idx - 34);
          snip = (p.text || "").slice(s, s + 96).replace(/\s+/g, " ");
          snip = (s > 0 ? "…" : "") + snip + "…";
        }
        hits.push({ p: p, score: score, snip: snip });
      }
    });
    hits.sort(function (a, b) { return b.score - a.score; });
    if (!hits.length) {
      results.innerHTML = '<div class="sr-empty">没有匹配「' + esc(q) + '」的章节</div>';
      sel = -1;
      return;
    }
    results.innerHTML = hits.slice(0, 12).map(function (h, i) {
      var ch = h.p.kicker || (h.p.chapter ? "第 " + h.p.chapter + " 章" : "导读");
      return '<a class="sr-item" href="' + h.p.url + '" data-i="' + i + '">' +
        '<div><span class="sr-ch">' + esc(ch) + '</span>' +
        '<span class="sr-title">' + esc(h.p.title) + '</span></div>' +
        '<div class="sr-hook">' + esc(h.snip || h.p.hook || "") + "</div></a>";
    }).join("");
    sel = -1;
  }

  if (input) {
    input.addEventListener("input", function () {
      var q = input.value;
      loadIndex(function () { render(q); });
    });
    input.addEventListener("keydown", function (e) {
      var items = $$(".sr-item", results);
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (!items.length) return;
        sel += e.key === "ArrowDown" ? 1 : -1;
        if (sel < 0) sel = items.length - 1;
        if (sel >= items.length) sel = 0;
        items.forEach(function (el, i) { el.classList.toggle("sel", i === sel); });
        items[sel].scrollIntoView({ block: "nearest" });
      } else if (e.key === "Enter" && sel >= 0 && items[sel]) {
        window.location.href = items[sel].getAttribute("href");
      }
    });
  }

  var sBtn = $("#searchBtn");
  if (sBtn) sBtn.addEventListener("click", openSearch);
  if (modal) modal.addEventListener("click", function (e) { if (e.target === modal) closeSearch(); });

  d.addEventListener("keydown", function (e) {
    var tag = (e.target.tagName || "").toLowerCase();
    var typing = tag === "input" || tag === "textarea";
    if (e.key === "/" && !typing) { e.preventDefault(); openSearch(); }
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openSearch(); }
    if (e.key === "Escape") closeSearch();
  });

  /* ---------- 右侧目录高亮 ---------- */
  var tocLinks = $$(".toc a");
  if (tocLinks.length) {
    var heads = tocLinks.map(function (a) {
      var id = decodeURIComponent(a.getAttribute("href").replace(/^#/, ""));
      return d.getElementById(id);
    });
    function hl() {
      var pos = window.scrollY + 110, cur = -1;
      heads.forEach(function (h, i) { if (h && h.offsetTop <= pos) cur = i; });
      tocLinks.forEach(function (a, i) { a.classList.toggle("active", i === cur); });
    }
    d.addEventListener("scroll", hl, { passive: true });
    hl();
  }
})();
