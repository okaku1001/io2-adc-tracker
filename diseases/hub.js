(function () {
  const root = document.documentElement;
  const stored = localStorage.getItem("theme");
  if (stored === "light" || stored === "dark") {
    root.setAttribute("data-theme", stored);
  } else if (window.matchMedia("(prefers-color-scheme: dark)").matches) {
    root.setAttribute("data-theme", "dark");
  }

  function themeLabel(theme) {
    return theme === "dark" ? "切换到浅色" : "切换到深色";
  }

  const themeBtn = document.getElementById("theme-toggle");
  if (themeBtn) {
    themeBtn.setAttribute("aria-label", themeLabel(root.getAttribute("data-theme")));
    themeBtn.addEventListener("click", function () {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      localStorage.setItem("theme", next);
      themeBtn.setAttribute("aria-label", themeLabel(next));
    });
  }

  const nav = document.querySelector(".nav");
  const toggle = document.querySelector(".nav-toggle");
  if (nav && toggle) {
    const links = nav.querySelector(".nav-links");
    if (links && !links.id) links.id = "site-nav-links";
    if (links) toggle.setAttribute("aria-controls", links.id);

    let backdrop = document.querySelector(".nav-backdrop");
    if (!backdrop) {
      backdrop = document.createElement("div");
      backdrop.className = "nav-backdrop";
      backdrop.hidden = true;
      document.body.appendChild(backdrop);
    }

    const setNavOpen = function (open) {
      nav.classList.toggle("is-open", open);
      document.body.classList.toggle("nav-open", open);
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.setAttribute("aria-label", open ? "关闭菜单" : "打开菜单");
      backdrop.hidden = !open;
    };

    toggle.addEventListener("click", function () {
      setNavOpen(!nav.classList.contains("is-open"));
    });
    backdrop.addEventListener("click", function () { setNavOpen(false); });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && nav.classList.contains("is-open")) {
        ev.preventDefault();
        setNavOpen(false);
        toggle.focus();
      }
    });
    document.addEventListener("click", function (ev) {
      if (!nav.classList.contains("is-open")) return;
      if (nav.contains(ev.target) || backdrop.contains(ev.target)) return;
      ev.preventDefault();
      ev.stopPropagation();
      setNavOpen(false);
    }, true);
    window.addEventListener("resize", function () {
      if (nav.classList.contains("is-open") && window.getComputedStyle(toggle).display === "none") {
        setNavOpen(false);
      }
    });
  }

  const progress = document.querySelector(".read-progress span");
  if (progress) {
    const updateProgress = function () {
      const doc = document.documentElement;
      const max = doc.scrollHeight - window.innerHeight;
      const p = max > 0 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
      progress.style.transform = "scaleX(" + p + ")";
    };
    updateProgress();
    window.addEventListener("scroll", updateProgress, { passive: true });
    window.addEventListener("resize", updateProgress);
  }
})();

/* Site search: same behavior as js/app.js, used on disease pages that do not load app.js. */
(function () {
  const root = document.querySelector("[data-site-search]");
  if (!root) return;
  const toggle = root.querySelector(".site-search-toggle");
  const panel = root.querySelector(".site-search-panel");
  const input = root.querySelector(".site-search-input");
  const results = root.querySelector(".site-search-results");
  const indexUrl = root.getAttribute("data-search-index");
  if (!toggle || !panel || !input || !results || !indexUrl) return;

  let index = null;
  let loading = null;
  const norm = function (s) { return (s || "").toLowerCase(); };
  const hrefBase = indexUrl.replace(/[^/]*$/, "");
  const withBase = function (href) {
    if (!href) return href;
    if (/^(https?:|[/])/.test(href)) return href;
    return hrefBase + href;
  };

  let searchCloseTimer = 0;
  const setOpen = function (open) {
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      if (searchCloseTimer) {
        window.clearTimeout(searchCloseTimer);
        searchCloseTimer = 0;
      }
      panel.hidden = false;
      // double rAF so the closed frame paints before is-open
      window.requestAnimationFrame(function () {
        window.requestAnimationFrame(function () {
          root.classList.add("is-open");
        });
      });
      input.focus();
      if (!index && !loading) loadIndex();
      return;
    }
    root.classList.remove("is-open");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) {
      panel.hidden = true;
      return;
    }
    if (searchCloseTimer) window.clearTimeout(searchCloseTimer);
    searchCloseTimer = window.setTimeout(function () {
      panel.hidden = true;
      searchCloseTimer = 0;
    }, 170);
  };

  const loadIndex = function () {
    loading = fetch(indexUrl, { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (data) { index = data || { products: [], entries: [] }; render(); })
      .catch(function () { index = { companies: [], products: [], diseases: [], entries: [] }; render(); });
  };

  const render = function () {
    const q = input.value.trim();
    if (!q) {
      results.innerHTML = '';
      return;
    }
    if (!index) {
      results.innerHTML = '<p class="site-search-hint">正在载入索引…</p>';
      return;
    }
    const nq = norm(q);
    const esc = function (t) {
      return String(t == null ? "" : t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    };
    const pick = function (list, limit) {
      return (list || []).filter(function (item) {
        return norm(item.search || item.title || "").indexOf(nq) !== -1;
      }).slice(0, limit);
    };
    const companies = pick(index.companies, 21);
    const products = pick(index.products, 12);
    const diseases = pick(index.diseases, 12);
    const entries = pick(index.entries, 12);
    if (!companies.length && !products.length && !diseases.length && !entries.length) {
      results.innerHTML = '<p class="site-search-empty">没有符合条件的条目。可以换个词，或打开「全部条目」用筛选。</p>';
      return;
    }
    let html = "";
    const group = function (label, list, kicker) {
      if (!list.length) return;
      html += '<p class="site-search-group">' + label + '</p><ul class="site-search-list">';
      list.forEach(function (item) {
        const k = kicker && item.kicker ? '<span class="site-search-kicker">' + esc(item.kicker) + "</span>" : "";
        html += '<li><a role="option" href="' + esc(withBase(item.href)) + '">' + k +
          '<span class="site-search-title">' + esc(kicker ? item.title : (item.label || item.title)) + "</span></a></li>";
      });
      html += "</ul>";
    };
    group("公司", companies, false);
    group("品种", products, false);
    group("疾病", diseases, false);
    group("条目", entries, true);
    results.innerHTML = html;
  };

  toggle.addEventListener("click", function (ev) {
    ev.preventDefault();
    ev.stopPropagation();
    setOpen(!root.classList.contains("is-open"));
  });
  input.addEventListener("input", render);
  input.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      ev.preventDefault();
      setOpen(false);
      toggle.focus();
    }
  });
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && !panel.hidden) {
      setOpen(false);
      toggle.focus();
    }
  });
  document.addEventListener("click", function (ev) {
    if (panel.hidden) return;
    if (root.contains(ev.target)) return;
    setOpen(false);
  });
  results.addEventListener("click", function (ev) {
    const a = ev.target.closest ? ev.target.closest("a") : null;
    if (a) setOpen(false);
  });
})();
