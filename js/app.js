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

  const siteHeader = document.querySelector(".site-header");
  if (siteHeader) {
    const updateHeader = function () {
      siteHeader.classList.toggle("is-scrolled", window.scrollY > 6);
    };
    updateHeader();
    window.addEventListener("scroll", updateHeader, { passive: true });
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

  const toc = document.querySelector(".toc");
  if (toc) {
    const links = Array.prototype.slice.call(toc.querySelectorAll('a[href^="#"]'));
    const targets = links
      .map(function (a) {
        return document.getElementById((a.getAttribute("href") || "").slice(1));
      })
      .filter(Boolean);

    const storageKey = "io2-toc-last:" + location.pathname.replace(/\/+$/, "");
    const launch = document.querySelector(".toc-launch");
    const closeBtn = toc.querySelector(".toc-close");
    const resume = toc.querySelector(".toc-resume");
    let backdrop = document.querySelector(".toc-backdrop");
    if (!backdrop) {
      backdrop = document.createElement("div");
      backdrop.className = "toc-backdrop";
      backdrop.hidden = true;
      document.body.appendChild(backdrop);
    }

    const setCurrent = function (id) {
      links.forEach(function (a) {
        const on = a.getAttribute("href") === "#" + id;
        a.classList.toggle("is-current", on);
        if (on) a.setAttribute("aria-current", "location");
        else a.removeAttribute("aria-current");
      });
    };

    const remember = function (id) {
      if (!id) return;
      const link = links.filter(function (a) { return a.getAttribute("href") === "#" + id; })[0];
      if (!link) return;
      const date = (link.querySelector(".toc-date") || {}).textContent || "";
      const title = (link.querySelector(".toc-title") || {}).textContent || "";
      try {
        localStorage.setItem(storageKey, JSON.stringify({ id: id, date: date, title: title }));
      } catch (err) {}
      updateResume();
    };

    const readLast = function () {
      try {
        return JSON.parse(localStorage.getItem(storageKey) || "null");
      } catch (err) {
        return null;
      }
    };

    const updateResume = function () {
      if (!resume) return;
      const last = readLast();
      links.forEach(function (a) { a.classList.remove("is-last"); });
      if (!last || !last.id) {
        resume.classList.add("hidden");
        resume.innerHTML = "";
        return;
      }
      const link = links.filter(function (a) { return a.getAttribute("href") === "#" + last.id; })[0];
      if (!link || !document.getElementById(last.id)) {
        resume.classList.add("hidden");
        resume.innerHTML = "";
        return;
      }
      link.classList.add("is-last");
      const label = (last.date ? last.date + " " : "") + (last.title || "上次读到的条目");
      resume.innerHTML = '<a href="#' + last.id + '">回到上次阅读：' + label + "</a>";
      resume.classList.remove("hidden");
    };

    let lockY = 0;
    const instantScroll = function (to) {
      const root = document.documentElement;
      const prev = root.style.scrollBehavior;
      root.style.scrollBehavior = "auto";
      if (typeof to === "number") window.scrollTo(0, to);
      else if (to && to.scrollIntoView) to.scrollIntoView({ behavior: "auto", block: "start" });
      root.style.scrollBehavior = prev;
    };
    const isDrawer = function () {

      return launch && window.getComputedStyle(launch).display !== "none";
    };
    const setOpen = function (open) {
      if (!isDrawer() && open) return;
      if (open) {
        lockY = window.scrollY || window.pageYOffset || 0;
        document.body.classList.add("toc-open");
        document.body.style.position = "fixed";
        document.body.style.top = "-" + lockY + "px";
        document.body.style.left = "0";
        document.body.style.right = "0";
        document.body.style.width = "100%";
        backdrop.hidden = false;
        if (launch) launch.setAttribute("aria-expanded", "true");
        const focusEl = closeBtn || toc;
        if (focusEl && focusEl.focus) focusEl.focus();
      } else {
        document.body.classList.remove("toc-open");
        const y = lockY;
        document.body.style.position = "";
        document.body.style.top = "";
        document.body.style.left = "";
        document.body.style.right = "";
        document.body.style.width = "";
        backdrop.hidden = true;
        instantScroll(y);
        if (launch) {
          launch.setAttribute("aria-expanded", "false");
          launch.focus({ preventScroll: true });
        }
      }
    };

    const goToId = function (id) {
      const el = document.getElementById(id);
      if (!el) return;
      remember(id);
      setCurrent(id);
      const wasOpen = document.body.classList.contains("toc-open");
      if (wasOpen) setOpen(false);
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const jump = function () {
        if (reduce || wasOpen) instantScroll(el);
        else el.scrollIntoView({ behavior: "smooth", block: "start" });
      };
      jump();
      requestAnimationFrame(jump);
    };

    if (launch) {
      launch.setAttribute("aria-label", "打开本页时间线目录");
      launch.addEventListener("click", function () {
        const open = !document.body.classList.contains("toc-open");
        setOpen(open);
      });
    }
    if (closeBtn) closeBtn.addEventListener("click", function () { setOpen(false); });
    backdrop.addEventListener("click", function () { setOpen(false); });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && document.body.classList.contains("toc-open")) {
        ev.preventDefault();
        setOpen(false);
      }
    });
    window.addEventListener("resize", function () {
      if (document.body.classList.contains("toc-open") && !isDrawer()) setOpen(false);
    });

    toc.addEventListener("click", function (ev) {
      const a = ev.target.closest ? ev.target.closest('a[href^="#"]') : null;
      if (!a || !toc.contains(a)) return;
      const id = (a.getAttribute("href") || "").slice(1);
      if (!id || !document.getElementById(id)) return;
      ev.preventDefault();
      goToId(id);
    });

    updateResume();

    if (targets.length) {
      const last = readLast();
      if (last && document.getElementById(last.id)) setCurrent(last.id);
      else setCurrent(targets[0].id);
    }
    let allowRemember = false;
    window.addEventListener("scroll", function () { allowRemember = true; }, { passive: true, once: true });

    // U3: make resume discoverable on phone without forcing page scroll
    (function resumeHint() {
      if (!launch || !resume) return;
      const last = readLast();
      if (!last || !last.id || !document.getElementById(last.id)) return;
      if (!isDrawer()) {
        resume.classList.add("is-emphasized");
        return;
      }
      launch.classList.add("has-resume-hint");
      const hintKey = "io2-toc-hint:" + location.pathname.replace(/\/+$/, "");
      let shown = false;
      try { shown = sessionStorage.getItem(hintKey) === "1"; } catch (err) {}
      if (!shown) {
        try { sessionStorage.setItem(hintKey, "1"); } catch (err) {}
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        window.setTimeout(function () {
          if (!isDrawer()) return;
          setOpen(true);
          const a = resume.querySelector("a");
          if (a && a.focus) a.focus({ preventScroll: true });
          if (reduce) return;
        }, 120);
      }
    })();

    // Optional light "状态" jump after scrolling past status
    (function statusJump() {
      const btn = document.querySelector(".status-jump");
      const status = document.getElementById("status-heading") || document.querySelector(".status-box");
      const verified = document.getElementById("verified-numbers-h");
      const target = status || verified;
      if (!btn || !target) return;
      const sync = function () {
        const r = target.getBoundingClientRect();
        const past = r.bottom < 72;
        btn.hidden = !past;
      };
      sync();
      window.addEventListener("scroll", sync, { passive: true });
      window.addEventListener("resize", sync);
      btn.addEventListener("click", function () {
        const id = target.id || (status && status.id) || (verified && verified.id);
        if (id) goToId(id);
        else target.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    })();

    if (targets.length && "IntersectionObserver" in window) {
      const vis = {};
      const io = new IntersectionObserver(
        function (entries) {
          entries.forEach(function (en) {
            vis[en.target.id] = en.isIntersecting;
          });
          let current = null;
          targets.forEach(function (el) {
            if (vis[el.id] && !current) current = el.id;
          });
          if (!current) {
            for (let i = targets.length - 1; i >= 0; i--) {
              if (targets[i].getBoundingClientRect().top <= 140) {
                current = targets[i].id;
                break;
              }
            }
          }
          if (current) {
            setCurrent(current);
            if (allowRemember) remember(current);
          }
        },
        { rootMargin: "-18% 0px -62% 0px", threshold: 0 }
      );
      targets.forEach(function (el) {
        io.observe(el);
      });
    }
  }


  const guide = document.querySelector(".guide-modules");
  if (guide) {
    const headerOffset = 80;

    function openAncestors(el) {
      let node = el;
      while (node) {
        if (node.tagName === "DETAILS") node.open = true;
        node = node.parentElement;
      }
    }

    function revealHash() {
      const id = (location.hash || "").replace(/^#/, "");
      if (!id) return;
      const el = document.getElementById(id);
      if (!el || !guide.contains(el)) return;
      openAncestors(el);
      guide.querySelectorAll(".is-hash-target").forEach(function (node) {
        node.classList.remove("is-hash-target");
      });
      el.classList.add("is-hash-target");
      window.setTimeout(function () {
        el.classList.remove("is-hash-target");
      }, 1200);
      window.requestAnimationFrame(function () {
        const top = el.getBoundingClientRect().top + window.scrollY - headerOffset;
        const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (reduce) {
          window.scrollTo(0, Math.max(0, top));
        } else {
          window.scrollTo({ top: Math.max(0, top), left: 0, behavior: "smooth" });
        }
      });
    }

    guide.querySelectorAll("details.guide-mod").forEach(function (d) {
      d.addEventListener("toggle", function () {
        if (!d.id) return;
        if (d.open) {
          if (location.hash !== "#" + d.id) {
            history.replaceState(null, "", "#" + d.id);
          }
        } else if (location.hash === "#" + d.id) {
          const parent = d.parentElement && d.parentElement.closest("details.guide-mod");
          const next = parent && parent.id ? "#" + parent.id : location.pathname + location.search;
          history.replaceState(null, "", next);
        }
      });
    });

    window.addEventListener("hashchange", revealHash);
    revealHash();
  }


  function prefersReducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  document.querySelectorAll(".situation-more").forEach(function (box) {
    const btn = box.querySelector(".situation-more-toggle");
    const panel = box.querySelector(".situation-more-body");
    if (!btn || !panel) return;
    const n = (panel.querySelectorAll("li") || []).length;
    const labelClosed = "还有 " + n + " 条";
    btn.addEventListener("click", function () {
      const open = box.classList.contains("is-open");
      if (open) {
        btn.setAttribute("aria-expanded", "false");
        btn.textContent = labelClosed;
        if (prefersReducedMotion()) {
          box.classList.remove("is-open", "is-leaving");
          panel.hidden = true;
          return;
        }
        box.classList.add("is-leaving");
        window.setTimeout(function () {
          box.classList.remove("is-open", "is-leaving");
          panel.hidden = true;
        }, 480);
      } else {
        panel.hidden = false;
        box.classList.remove("is-leaving");
        box.classList.add("is-open");
        btn.setAttribute("aria-expanded", "true");
        btn.textContent = "收起";
      }
    });
  });

  (function initBriefing() {
    const root = document.querySelector("[data-briefing]");
    if (!root) return;
    const beats = Array.prototype.slice.call(root.querySelectorAll(".briefing-beat"));
    if (!beats.length) return;
    const homeHref = root.getAttribute("data-home") || "index.html";
    const reduced = prefersReducedMotion();
    const live = root.querySelector("[data-briefing-status]");
    const overview = document.querySelector("[data-briefing-panel]");
    const ovBtn = document.querySelector("[data-briefing-overview]");
    const ovClose = document.querySelector("[data-briefing-overview-close]");
    document.body.classList.add("briefing-js");
    if (ovBtn) {
      ovBtn.hidden = false;
      if (!ovBtn.hasAttribute("aria-expanded")) ovBtn.setAttribute("aria-expanded", "false");
    }
    const barLinks = document.querySelector(".briefing-bar .section-links");
    const themeMove = document.getElementById("theme-toggle");
    if (barLinks && themeMove && !barLinks.contains(themeMove)) {
      barLinks.appendChild(themeMove);
    }
    const bar = document.querySelector(".briefing-bar");
    const syncBar = function () {
      if (!bar) return;
      const h = Math.ceil(bar.getBoundingClientRect().height);
      document.documentElement.style.setProperty("--briefing-bar-h", h + "px");
    };
    syncBar();
    requestAnimationFrame(syncBar);
    window.addEventListener("resize", syncBar);
    beats.forEach(function (b, i) { if (i !== 0) b.classList.remove("is-current"); });
    if (beats[0]) beats[0].classList.add("is-current");

    let index = 0;
    let busy = false;

    function overviewOpen() {
      return overview && !overview.hidden;
    }

    function setOverview(open) {
      if (!overview) return;
      overview.hidden = !open;
      if (ovBtn) ovBtn.setAttribute("aria-expanded", open ? "true" : "false");
    }

    function show(to, dir) {
      if (to < 0) return;
      if (to >= beats.length) {
        window.location.href = homeHref;
        return;
      }
      if (to === index || busy) return;
      const from = index;
      const outgoing = beats[from];
      const incoming = beats[to];
      index = to;
      if (live) live.textContent = (to + 1) + " / " + beats.length;
      const id = incoming.id;
      if (id && location.hash !== "#" + id) {
        history.replaceState(null, "", "#" + id);
      }
      if (reduced) {
        outgoing.classList.remove("is-current", "is-leave-next", "is-leave-prev", "is-enter-next", "is-enter-prev");
        incoming.classList.add("is-current");
        incoming.classList.remove("is-leave-next", "is-leave-prev", "is-enter-next", "is-enter-prev");
        return;
      }
      busy = true;
      outgoing.classList.remove("is-current", "is-enter-next", "is-enter-prev");
      outgoing.classList.add(dir > 0 ? "is-leave-next" : "is-leave-prev");
      incoming.classList.add("is-current", dir > 0 ? "is-enter-next" : "is-enter-prev");
      window.setTimeout(function () {
        outgoing.classList.remove("is-leave-next", "is-leave-prev");
        incoming.classList.remove("is-enter-next", "is-enter-prev");
        busy = false;
      }, 640);
    }

    function parseHash() {
      const raw = (location.hash || "").replace(/^#/, "");
      if (!raw) return 0;
      const el = document.getElementById(raw);
      if (!el) return 0;
      const i = beats.indexOf(el);
      return i >= 0 ? i : 0;
    }

    const start = parseHash();
    if (start !== 0) {
      beats[0].classList.remove("is-current");
      beats[start].classList.add("is-current");
      index = start;
      if (live) live.textContent = (start + 1) + " / " + beats.length;
    }

    window.addEventListener("hashchange", function () {
      const i = parseHash();
      if (i === index) return;
      show(i, i >= index ? 1 : -1);
    });

    function isInteractive(el) {
      return el && el.closest && el.closest("a, button, input, textarea, select, [data-briefing-panel]");
    }

    window.addEventListener("keydown", function (e) {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      const k = e.key;
      if (k === "Escape") {
        if (overviewOpen()) {
          e.preventDefault();
          setOverview(false);
        }
        return;
      }
      if (k === "o" || k === "O") {
        e.preventDefault();
        setOverview(!overviewOpen());
        return;
      }
      if (overviewOpen()) return;
      if (k === "ArrowRight" || k === " " || k === "Spacebar" || k === "PageDown" || k === "ArrowDown") {
        e.preventDefault();
        show(index + 1, 1);
      } else if (k === "ArrowLeft" || k === "PageUp" || k === "ArrowUp") {
        e.preventDefault();
        show(index - 1, -1);
      } else if (k === "Home") {
        e.preventDefault();
        show(0, -1);
      } else if (k === "End") {
        e.preventDefault();
        show(beats.length - 1, 1);
      }
    });

    root.addEventListener("click", function (e) {
      if (overviewOpen()) return;
      if (isInteractive(e.target)) return;
      const rect = root.getBoundingClientRect();
      const mid = rect.top + rect.height / 2;
      if (e.clientY < mid) show(index - 1, -1);
      else show(index + 1, 1);
    });

    if (ovBtn) {
      ovBtn.addEventListener("click", function (e) {
        e.preventDefault();
        setOverview(!overviewOpen());
      });
    }
    if (ovClose) {
      ovClose.addEventListener("click", function (e) {
        e.preventDefault();
        setOverview(false);
      });
    }
    if (overview) {
      overview.addEventListener("click", function (e) {
        if (e.target === overview) setOverview(false);
      });
      overview.querySelectorAll("a[href^='#']").forEach(function (a) {
        a.addEventListener("click", function (e) {
          const id = (a.getAttribute("href") || "").slice(1);
          const el = document.getElementById(id);
          const i = beats.indexOf(el);
          if (i < 0) return;
          e.preventDefault();
          setOverview(false);
          const dir = i >= index ? 1 : -1;
          show(i, dir);
        });
      });
    }
  })();

  const search = document.getElementById("entry-search");
  const buttons = document.querySelectorAll(".filters .filter-btn");
  const list = document.querySelector(".entry-list");
  const cards = Array.prototype.slice.call(document.querySelectorAll("[data-entry-card]"));
  const empty = document.getElementById("filter-empty");
  const countEl = document.getElementById("filter-count");
  const moreState = document.querySelector("[data-more-state]");
  if (!cards.length) return;

  const state = { q: "", group: "全部", company: "全部", drug: "全部", indication: "全部", sort: "pipeline" };

  function norm(s) {
    return (s || "").toLowerCase();
  }

  function updateMoreHint() {
    if (!moreState) return;
    const extras = ["company", "drug", "indication"].filter(function (k) { return state[k] !== "全部"; });
    moreState.textContent = extras.length ? "已选 " + extras.length + " 项" : "";
  }

  function apply() {
    let shown = 0;
    const visible = [];
    cards.forEach(function (card) {
      const hay = norm(card.getAttribute("data-search"));
      const group = card.getAttribute("data-group") || "";
      const companies = card.getAttribute("data-companies") || "";
      const drugs = card.getAttribute("data-drugs") || "";
      const indications = card.getAttribute("data-indications") || "";
      const okQ = !state.q || hay.indexOf(norm(state.q)) !== -1;
      const okG = state.group === "全部" || group === state.group;
      const okC = state.company === "全部" || companies.split("|").indexOf(state.company) !== -1;
      const okD = state.drug === "全部" || drugs.split("|").indexOf(state.drug) !== -1;
      const okI = state.indication === "全部" || indications.split("|").indexOf(state.indication) !== -1;
      const vis = okQ && okG && okC && okD && okI;
      card.classList.toggle("hidden", !vis);
      if (vis) {
        shown += 1;
        visible.push(card);
      }
    });
    if (list) {
      const ordered = visible.slice();
      if (state.sort === "updated") {
        ordered.sort(function (a, b) {
          const da = a.getAttribute("data-updated") || "";
          const db = b.getAttribute("data-updated") || "";
          if (da !== db) return db < da ? -1 : 1;
          return Number(a.getAttribute("data-order") || 0) - Number(b.getAttribute("data-order") || 0);
        });
      } else {
        ordered.sort(function (a, b) {
          return Number(a.getAttribute("data-order") || 0) - Number(b.getAttribute("data-order") || 0);
        });
      }
      ordered.forEach(function (card) { list.appendChild(card); });
    }
    if (countEl) countEl.textContent = "显示 " + shown + " 条";
    if (empty) empty.classList.toggle("hidden", shown > 0);
    updateMoreHint();
  }

  function clearFilters() {
    state.q = "";
    state.group = "全部";
    state.company = "全部";
    state.drug = "全部";
    state.indication = "全部";
    if (search) search.value = "";
    buttons.forEach(function (btn) {
      const key = btn.getAttribute("data-key");
      const val = btn.getAttribute("data-val");
      if (!key) return;
      btn.setAttribute("aria-pressed", val === "全部" ? "true" : "false");
    });
    document.querySelectorAll(".facet-search").forEach(function (input) {
      input.value = "";
      input.dispatchEvent(new Event("input"));
    });
    apply();
  }

  const clearBtn = document.querySelector("[data-clear-filters]");
  if (clearBtn) clearBtn.addEventListener("click", clearFilters);

  if (search) {
    search.addEventListener("input", function () {
      state.q = search.value.trim();
      apply();
    });
  }

  buttons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      const key = btn.getAttribute("data-key");
      const val = btn.getAttribute("data-val");
      if (!key) return;
      state[key] = val;
      document.querySelectorAll('.filters .filter-btn[data-key="' + key + '"]').forEach(function (b) {
        b.setAttribute("aria-pressed", b === btn ? "true" : "false");
      });
      apply();
    });
  });

  document.querySelectorAll(".sort-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      state.sort = btn.getAttribute("data-sort") || "pipeline";
      document.querySelectorAll(".sort-btn").forEach(function (b) {
        b.setAttribute("aria-pressed", b === btn ? "true" : "false");
      });
      apply();
    });
  });

  document.querySelectorAll(".filter-pick").forEach(function (pick) {
    const input = pick.querySelector(".facet-search");
    const row = pick.querySelector("[data-facet-list]");
    if (!input || !row) return;
    input.addEventListener("input", function () {
      const q = norm(input.value.trim());
      row.querySelectorAll(".filter-btn").forEach(function (btn) {
        const val = btn.getAttribute("data-val") || "";
        const keep = !q || val === "全部" || norm(btn.textContent).indexOf(q) !== -1 || norm(val).indexOf(q) !== -1;
        btn.classList.toggle("is-facet-hidden", !keep);
      });
    });
  });
})();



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


(function () {
  const input = document.getElementById("pipeline-search");
  const guide = document.querySelector(".guide-modules");
  const empty = document.getElementById("pipeline-search-empty");
  if (!input || !guide) return;
  const mods = Array.prototype.slice.call(guide.querySelectorAll("details.guide-mod"));
  const norm = function (s) { return (s || "").toLowerCase(); };

  const clearBtn = document.querySelector("[data-pipeline-clear]");
  if (clearBtn) {
    clearBtn.addEventListener("click", function () {
      input.value = "";
      apply("");
      input.focus();
    });
  }

  function moduleHay(mod) {
    return norm(mod.getAttribute("data-search") || mod.innerText || "");
  }

  function apply(q) {
    const nq = norm(q.trim());
    let shown = 0;
    if (!nq) {
      mods.forEach(function (mod) {
        mod.hidden = false;
        mod.classList.remove("is-search-hit", "is-search-miss");
        // restore default collapsed for top-level unless hash opened
        if (mod.classList.contains("is-section") || mod.classList.contains("is-hub")) {
          if (!(location.hash && mod.id && location.hash === "#" + mod.id)) {
            // do not force-close nested that user opened; only clear search-forced opens
            if (mod.dataset.searchOpen === "1") {
              mod.open = false;
              delete mod.dataset.searchOpen;
            }
          }
        }
      });
      // also unhide unwrap hubs
      if (empty) empty.classList.add("hidden");
      guide.classList.remove("is-filtering");
      return;
    }
    guide.classList.add("is-filtering");
    mods.forEach(function (mod) {
      const hit = moduleHay(mod).indexOf(nq) !== -1;
      // also hit if any descendant catalog link text matches
      let childHit = false;
      if (!hit) {
        const links = mod.querySelectorAll("a.catalog-row, .guide-open-entry a, .guide-mod-name");
        for (let i = 0; i < links.length; i++) {
          if (norm(links[i].textContent).indexOf(nq) !== -1) { childHit = true; break; }
        }
      }
      const ok = hit || childHit;
      // For nested: a parent is shown if any descendant ok
      mod.dataset._hit = ok ? "1" : "0";
    });
    // second pass: show ancestors of hits; hide pure misses at top
    mods.forEach(function (mod) {
      let ok = mod.dataset._hit === "1";
      if (!ok) {
        const nestedHit = mod.querySelector('details.guide-mod[data-_hit="1"], details.guide-mod[data-_hit]');
        // check descendants marked hit
        const kids = mod.querySelectorAll("details.guide-mod");
        for (let i = 0; i < kids.length; i++) {
          if (kids[i].dataset._hit === "1") { ok = true; break; }
        }
      }
      mod.hidden = !ok;
      if (ok) {
        shown += 1;
        if (!mod.open) {
          mod.open = true;
          mod.dataset.searchOpen = "1";
        }
        mod.classList.add("is-search-hit");
        mod.classList.remove("is-search-miss");
      } else {
        mod.classList.add("is-search-miss");
        mod.classList.remove("is-search-hit");
      }
    });
    if (empty) empty.classList.toggle("hidden", shown > 0);
  }

  input.addEventListener("input", function () { apply(input.value); });
})();

(function () {
  const bar = document.querySelector("[data-feed-filter]");
  if (!bar) return;
  const buttons = bar.querySelectorAll(".filter-btn");
  const items = document.querySelectorAll("[data-feed-item]");
  const sections = document.querySelectorAll("[data-feed-section]");
  const empty = document.getElementById("feed-filter-empty");
  if (!buttons.length || !items.length) return;

  let group = "全部";

  function apply() {
    let shown = 0;
    items.forEach(function (el) {
      const ok = group === "全部" || el.getAttribute("data-group") === group;
      el.classList.toggle("hidden", !ok);
      if (ok) shown += 1;
    });
    sections.forEach(function (sec) {
      const any = sec.querySelector("[data-feed-item]:not(.hidden)");
      sec.classList.toggle("hidden", !any);
    });
    if (empty) empty.classList.toggle("hidden", shown > 0);
  }

  buttons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      group = btn.getAttribute("data-val") || "全部";
      buttons.forEach(function (b) {
        b.setAttribute("aria-pressed", b === btn ? "true" : "false");
      });
      apply();
    });
  });

  const feedClear = document.querySelector("[data-feed-clear]");
  if (feedClear) {
    feedClear.addEventListener("click", function () {
      group = "全部";
      buttons.forEach(function (b) {
        b.setAttribute("aria-pressed", (b.getAttribute("data-val") || "") === "全部" ? "true" : "false");
      });
      apply();
    });
  }
})();

/* Entry timeline: open the folded older events when a link points inside them (clarity step 6 preview). */
(function () {
  var mores = document.querySelectorAll("details.timeline-more");
  if (!mores.length) return;
  function openFor(id) {
    if (!id) return;
    var el = document.getElementById(id);
    if (!el) return;
    var more = el.closest("details.timeline-more");
    if (more && !more.open) more.open = true;
  }
  function fromHash() {
    var h = (location.hash || "").slice(1);
    try { h = decodeURIComponent(h); } catch (e) {}
    openFor(h);
  }
  document.addEventListener("click", function (ev) {
    var a = ev.target.closest ? ev.target.closest('a[href^="#"]') : null;
    if (!a) return;
    openFor((a.getAttribute("href") || "").slice(1));
  }, true);
  window.addEventListener("hashchange", fromHash);
  fromHash();

  /* Home: company quick-nav cards open target panel and highlight active */
  const coNavLinks = document.querySelectorAll("[data-open-company]");
  if (coNavLinks.length) {
    coNavLinks.forEach(function (link) {
      link.addEventListener("click", function () {
        const targetId = link.getAttribute("data-open-company");
        const panel = targetId ? document.getElementById(targetId) : null;
        if (panel && panel.tagName === "DETAILS") {
          panel.open = true;
        }
        coNavLinks.forEach(function (el) { el.classList.remove("is-active"); });
        link.classList.add("is-active");
      });
    });
  }
})();

/* Home: a link to a company panel or a drug card opens the folded panels around it. */
(function () {
  if (!document.querySelector("details.co-panel")) return;
  function reveal() {
    var h = (location.hash || "").slice(1);
    try { h = decodeURIComponent(h); } catch (e) {}
    if (!h) return;
    var el = document.getElementById(h);
    if (!el) return;
    var node = el;
    var opened = false;
    while (node) {
      if (node.tagName === "DETAILS" && !node.open) { node.open = true; opened = true; }
      node = node.parentElement;
    }
    if (!opened) return;
    window.requestAnimationFrame(function () {
      var top = el.getBoundingClientRect().top + window.scrollY - 80;
      window.scrollTo(0, Math.max(0, top));
    });
  }
  window.addEventListener("hashchange", reveal);
  reveal();
})();
