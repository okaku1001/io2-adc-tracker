#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the public static site from data/entries.json and data/daily/*.json."""

from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT

SITE_DEFAULT = {
    "title": "管线动态",
    "tagline": "生物医药成药、管线与竞品的已核更新。",
    "description": "以康方生物已公布的成药、管线和平台技术为底盘，记录已核临床与监管变动，并延伸到与之构成竞争或合作的具体品种。同一条试验只保留一个条目，每日动态是索引。",
    "base_url": "https://okaku1001.github.io/io2-adc-tracker",
    "disclaimer": "本站为公开信息整理，不构成投资建议。数字均来自已核对的一手或已标注来源，不代表康方、Summit 或其他公司立场。",
}


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def site_meta():
    meta = dict(SITE_DEFAULT)
    p = DATA / "site.json"
    if p.exists():
        meta.update(load_json(p))
    if not meta.get("generated"):
        meta["generated"] = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M")
    return meta


def load_entries():
    raw = load_json(DATA / "entries.json")
    entries = raw if isinstance(raw, list) else raw.get("entries", [])
    entries.sort(key=lambda e: (e.get("priority", 99), e.get("title", "")))
    return entries


def load_dailies():
    days = []
    folder = DATA / "daily"
    if not folder.exists():
        return days
    for p in sorted(folder.glob("*.json")):
        days.append(load_json(p))
    days.sort(key=lambda d: d["date"], reverse=True)
    return days


def load_layout():
    path = DATA / "layout.json"
    if not path.exists():
        return {}
    return load_json(path)


_ENTRY_DAY_REF_RE = re.compile(
    r"(?:详见|见本条目|见)\s*(?:本条目\s*)?(\d{4}-\d{2}(?:-\d{2})?)\s*(?:时间线条目|时间线|条)"
)


def timeline_date_anchors(entry: dict) -> dict:
    """Map timeline date -> first event anchor id (same order as render_entry)."""
    events = sorted(
        entry.get("timeline") or [],
        key=lambda item: date_key(item.get("date") or ""),
        reverse=True,
    )
    out = {}
    for i, ev in enumerate(events):
        d = (ev.get("date") or "").strip()
        if d and d not in out:
            out[d] = event_anchor(d, i)
    return out


def entry_day_ref_href(entry: dict | None, eid: str, prefix: str | None) -> str:
    """Hash-only on the entry page; path + hash on list/guide pages."""
    if not entry or prefix is None:
        return f"#{eid}"
    return f"{entry_url(entry.get('slug') or '', prefix)}#{eid}"


def linkify_same_entry_day_refs(
    text: str,
    anchors: dict,
    entry: dict | None = None,
    prefix: str | None = None,
) -> str:
    """Turn dated same-entry refs into markdown links when the date exists."""
    if not text or not anchors:
        return text or ""

    def repl(m):
        eid = anchors.get(m.group(1))
        if not eid:
            return m.group(0)
        href = entry_day_ref_href(entry, eid, prefix)
        return f"[{m.group(0)}]({href})"

    return _ENTRY_DAY_REF_RE.sub(repl, text)


_MD_HREF_RE = re.compile(
    r"\[([^\]]+)\]\((https?://[^)\s]+|#[-A-Za-z0-9]+|(?:\.\./)*[A-Za-z0-9._/-]+\.html#[-A-Za-z0-9]+)\)"
)


def md_inline(
    text: str,
    entry_anchors: dict | None = None,
    entry: dict | None = None,
    prefix: str | None = None,
) -> str:
    if not text:
        return ""
    if entry_anchors:
        text = linkify_same_entry_day_refs(text, entry_anchors, entry=entry, prefix=prefix)
    # Protect markdown links, lock clinical atoms on plain runs, then restore <a>.
    pieces = []
    last = 0
    for m in _MD_HREF_RE.finditer(text):
        if m.start() > last:
            pieces.append(("t", text[last:m.start()]))
        pieces.append(("a", m.group(1), m.group(2)))
        last = m.end()
    if last < len(text):
        pieces.append(("t", text[last:]))
    if not pieces:
        pieces = [("t", text)]

    out = []
    for piece in pieces:
        if piece[0] == "t":
            chunk = piece[1]
            segs = re.split(r"(\*\*[^*]+\*\*)", chunk)
            for seg in segs:
                if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
                    out.append("<strong>" + lock_tokens(seg[2:-2]) + "</strong>")
                else:
                    out.append(lock_tokens(seg))
        else:
            label, href = piece[1], piece[2]
            label_html = lock_tokens(label)
            if href.startswith("#") or ".html#" in href:
                out.append(
                    f'<a class="day-ref" href="{html.escape(href, quote=True)}">{label_html}</a>'
                )
            else:
                out.append(
                    f'<a href="{html.escape(href, quote=True)}" rel="noopener noreferrer">{label_html}</a>'
                )
    s = "".join(out).replace("\n", "<br>")
    return emphasize_clinical_numbers(s)


def md_blocks(text: str, entry_anchors: dict | None = None) -> str:
    if not text:
        return ""
    parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    out = []
    for p in parts:
        # Keep original paragraph breaks. Dense walls: one sentence per <p>, never merge.
        if len(split_sentences(p)) >= 2 and len(p) >= 160:
            out.append(render_sentence_paras(p, entry_anchors=entry_anchors))
        else:
            out.append(f"<p>{md_inline(p, entry_anchors=entry_anchors)}</p>")
    return "".join(out)


def md_inline_ctx(text: str, entry_anchors: dict | None = None) -> str:
    """Inline markdown for clinical_context: relative in-site links + clinical atom lock."""
    if not text:
        return ""
    if entry_anchors:
        text = linkify_same_entry_day_refs(text, entry_anchors)
    pieces = []
    last = 0
    rx = re.compile(
        r"\[([^\]]+)\]\(((?:https?://|\.\./|#|[A-Za-z0-9._/-]+\.html#)[^)\s]+)\)"
    )
    for m in rx.finditer(text):
        if m.start() > last:
            pieces.append(("t", text[last:m.start()]))
        pieces.append(("a", m.group(1), m.group(2)))
        last = m.end()
    if last < len(text):
        pieces.append(("t", text[last:]))
    if not pieces:
        pieces = [("t", text)]
    out = []
    for piece in pieces:
        if piece[0] == "t":
            chunk = piece[1]
            segs = re.split(r"(\*\*[^*]+\*\*)", chunk)
            for seg in segs:
                if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
                    out.append("<strong>" + lock_tokens(seg[2:-2]) + "</strong>")
                else:
                    out.append(lock_tokens(seg))
        else:
            label, href = piece[1], piece[2]
            out.append(f'<a href="{html.escape(href, quote=True)}">{lock_tokens(label)}</a>')
    s = "".join(out).replace("\n", "<br>")
    return emphasize_clinical_numbers(s)


def render_clinical_context(entry: dict, entry_anchors: dict | None = None) -> str:
    text = (entry.get("clinical_context") or "").strip()
    if not text:
        return ""
    parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    body_parts = []
    for p in parts:
        if len(split_sentences(p)) >= 2 and len(p) >= 160:
            body_parts.append(
                render_sentence_paras(
                    p,
                    entry_anchors=entry_anchors,
                    inline_fn=lambda t, a=entry_anchors: md_inline_ctx(t, entry_anchors=a),
                )
            )
        else:
            body_parts.append(f"<p>{md_inline_ctx(p, entry_anchors=entry_anchors)}</p>")
    body = "".join(body_parts)
    return f"""<section class="clinical-context" aria-labelledby="clinical-context-h" id="clinical-context">
  <h2 id="clinical-context-h">临床对照</h2>
  {body}
</section>"""


def date_key(s):
    parts = (str(s) + "-01-01").split("-")[:3]
    return tuple(int(x) for x in parts)


def entry_recency_key(entry: dict):
    keys = []
    updated = entry.get("updated")
    if updated:
        keys.append(date_key(updated))
    for ev in entry.get("timeline") or []:
        if ev.get("date"):
            keys.append(date_key(ev["date"]))
    return max(keys) if keys else (0, 0, 0)


def sort_by_recency(items):
    return sorted(items, key=entry_recency_key, reverse=True)


def _matching_fw_paren_end(text: str, start: int):
    depth = 0
    for j in range(start, len(text)):
        if text[j] == "（":
            depth += 1
        elif text[j] == "）":
            depth -= 1
            if depth == 0:
                return j + 1
    return None


def _tidy_extracted_body(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" +\n", "\n", text)
    text = re.sub(r"\n +", "\n", text)
    text = re.sub(r" +([。；，、])", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _note_from_paren(raw: str) -> dict:
    inner = raw[1:-1] if raw.startswith("（") and raw.endswith("）") else raw
    m = re.match(r"更正日期\s*(\d{4}-\d{2}-\d{2})\s*[：:]\s*(.*)$", inner, re.S)
    if m:
        return {"date": m.group(1), "label": "更正", "text": m.group(2).strip()}
    return {"date": "", "label": "更正", "text": inner.strip()}


def _infer_note_date(text: str, year_hint: str = "") -> str:
    m = re.search(r"(20\d{2}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)
    m = re.search(r"(\d{1,2})-(\d{1,2})\s*更正", text)
    if m and year_hint:
        return f"{year_hint}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return ""


_EXTRA_NOTE_RE = re.compile(
    r"(?:"
    r"[^。\n]*曾误写[^。\n]*。"
    r"|[^。\n]*已更正：[^\n。]*。"
    r"|[^。\n]*，已更正。"
    r"|[^。\n]*更正为已经纳入。"
    r")"
)


def split_corrections(text: str, year_hint: str = "") -> tuple:
    """Split body into fact text and correction notes. Does not alter source data."""
    if not text:
        return "", []
    notes = []
    pieces = []
    i = 0
    while i < len(text):
        m = re.search(r"（更正日期", text[i:])
        if not m:
            pieces.append(text[i:])
            break
        start = i + m.start()
        end = _matching_fw_paren_end(text, start)
        if end is None:
            pieces.append(text[i:])
            break
        pieces.append(text[i:start])
        notes.append(_note_from_paren(text[start:end]))
        i = end
    body = "".join(pieces)
    extras = []

    def take_extra(match: re.Match) -> str:
        raw = match.group(0).strip()
        extras.append(
            {
                "date": _infer_note_date(raw, year_hint),
                "label": "更正",
                "text": raw,
            }
        )
        return ""

    body = _EXTRA_NOTE_RE.sub(take_extra, body)
    notes.extend(extras)
    return _tidy_extracted_body(body), notes


def render_corrections(notes, entry_anchors: dict | None = None) -> str:
    bits = []
    for n in notes:
        label = n.get("label") or "更正"
        if n.get("date"):
            label = f"{label} {n['date']}"
        bits.append(
            '<aside class="correction">'
            f'<p class="correction-label">{html.escape(label)}</p>'
            f'<p>{md_inline(n.get("text") or "", entry_anchors=entry_anchors)}</p>'
            "</aside>"
        )
    return "".join(bits)



def fmt_date(iso: str, with_year: bool = True) -> str:
    parts = iso.split("-")
    if len(parts) == 1:
        return f"{parts[0]}年"
    if len(parts) == 2:
        y, m = parts
        return f"{y}年{int(m)}月" if with_year else f"{int(m)}月"
    y, m, d = parts
    if with_year:
        return f"{y}年{int(m)}月{int(d)}日"
    return f"{int(m)}月{int(d)}日"


def badge(label: str) -> str:
    safe = html.escape(label)
    cls = label if label in ("一手", "二手", "未核实", "推论", "推断") else "chip"
    return f'<span class="badge badge-{html.escape(cls)}">{safe}</span>'


def chips(items):
    return "".join(f'<span class="chip">{lock_tokens(x)}</span>' for x in items)


def rel_to(prefix: str, target: str) -> str:
    if target.startswith("http"):
        return target
    return prefix + target



def entry_search_text(entry: dict) -> str:
    return " ".join(
        [
            entry.get("title", ""),
            entry.get("subtitle", ""),
            entry.get("summary", ""),
            entry.get("status", ""),
            entry.get("kicker", ""),
            " ".join(entry.get("companies", [])),
            " ".join(entry.get("drugs", [])),
            " ".join(entry.get("indications", [])),
            " ".join(entry.get("aliases", [])),
            entry.get("clinical_context", ""),
        ]
    )


def scan_anchor_html(
    entry: dict | None,
    limit_drugs: int = 2,
    limit_inds: int = 2,
) -> str:
    """Display-only clinical scan chips. Prefer indication → drug → role; do not rewrite headlines."""
    if not entry:
        return ""
    bits = []
    seen: set[str] = set()
    for ind in (entry.get("indications") or [])[:limit_inds]:
        ind = (ind or "").strip()
        if not ind or ind in seen:
            continue
        seen.add(ind)
        bits.append(f'<span class="scan-chip is-indication">{html.escape(ind)}</span>')
    for d in (entry.get("drugs") or [])[:limit_drugs]:
        d = (d or "").strip()
        if not d or d in seen:
            continue
        seen.add(d)
        bits.append(f'<span class="scan-chip is-drug">{html.escape(d)}</span>')
    kicker = (entry.get("kicker") or "").strip()
    if kicker and kicker not in seen:
        bits.append(f'<span class="scan-chip is-role">{html.escape(kicker)}</span>')
    for g in (entry.get("grades_present") or [])[:1]:
        g = (g or "").strip()
        if g and g not in seen:
            bits.append(f'<span class="scan-chip is-grade">{html.escape(g)}</span>')
            break
    if not bits:
        return ""
    return f'<p class="scan-anchors" aria-hidden="true">{"".join(bits)}</p>'


def render_clinical_strip(entry: dict) -> str:
    """Structured clinical facets for dossier mastheads. Uses existing fields only."""
    facets: list[tuple[str, str]] = []
    inds = [x for x in (entry.get("indications") or []) if (x or "").strip()]
    if inds:
        facets.append(("适应症", chips(inds)))
    drugs = [x for x in (entry.get("drugs") or []) if (x or "").strip()]
    if drugs:
        facets.append(("药物", chips(drugs)))
    grades = [x for x in (entry.get("grades_present") or []) if (x or "").strip()]
    if grades:
        facets.append(("来源", "".join(badge(g) for g in grades)))
    companies = [x for x in (entry.get("companies") or []) if (x or "").strip()]
    if companies:
        facets.append(("机构", chips(companies[:4])))
    if not facets:
        return ""
    parts = []
    for label, vals in facets:
        parts.append(
            '<div class="clinical-facet">'
            f'<span class="facet-label">{html.escape(label)}</span>'
            f'<span class="facet-vals">{vals}</span>'
            "</div>"
        )
    return (
        '<div class="clinical-strip" role="group" aria-label="临床标注">'
        + "".join(parts)
        + "</div>"
    )


def render_indication_mini(entry: dict, limit: int = 3) -> str:
    inds = [(x or "").strip() for x in (entry.get("indications") or []) if (x or "").strip()]
    if not inds:
        return ""
    chips_html = "".join(
        f'<span class="ind-chip">{html.escape(x)}</span>' for x in inds[:limit]
    )
    more = f'<span class="ind-more">+{len(inds) - limit}</span>' if len(inds) > limit else ""
    return f'<p class="ind-row" aria-label="适应症">{chips_html}{more}</p>'


def build_search_index(entries, layout: dict) -> dict:
    products = []
    for section in layout.get("sections") or []:
        sid = section.get("id") or ""
        title = (section.get("title") or "").strip()
        if not sid or not title or section.get("unwrap"):
            continue
        hay = [title, sid]
        for item in section.get("items") or []:
            hay.append(item.get("slug") or "")
            for cluster in item.get("clusters") or []:
                hay.extend(cluster.get("slugs") or [])
            extra = item.get("related_extra") or {}
            for kind_slugs in extra.values():
                hay.extend(kind_slugs or [])
        products.append(
            {
                "id": sid,
                "title": title,
                "label": f"{title}（管线）",
                "href": f"pipeline.html#{sid}",
                "search": " ".join(x for x in hay if x),
            }
        )
    entry_rows = []
    for e in entries:
        entry_rows.append(
            {
                "slug": e["slug"],
                "title": e.get("title") or e["slug"],
                "kicker": e.get("kicker") or "",
                "href": f"entries/{e['slug']}.html",
                "search": entry_search_text(e),
            }
        )
    return {"products": products, "entries": entry_rows}


def nav_html(prefix: str, current: str, site: dict, toc_launch: bool = False) -> str:
    layout = load_layout()
    guide_label = layout.get("nav_label") or "管线与竞争"
    links = [
        ("index.html", "首页", "home", ""),
        ("pipeline.html", guide_label, "pipeline", "nav-guide"),
        ("about.html", "关于", "about", ""),
    ]
    items = []
    for href, label, key, cls in links:
        cur = ' aria-current="page"' if key == current else ""
        class_attr = f' class="{cls}"' if cls else ""
        items.append(f'<a href="{rel_to(prefix, href)}"{class_attr}{cur}>{html.escape(label)}</a>')
    toc_btn = ""
    status_jump = ""
    if toc_launch:
        toc_btn = (
            '<button class="toc-launch" type="button" aria-expanded="false" '
            'aria-controls="entry-toc">时间线</button>'
        )
        status_jump = (
            '<button class="status-jump" type="button" hidden '
            'aria-label="回到当前状态">状态</button>'
        )
    search_index = rel_to(prefix, "search-index.json")
    site_search = (
        f'<div class="site-search" data-site-search data-search-index="{html.escape(search_index)}">'
        f'<button type="button" class="icon-btn site-search-toggle" aria-expanded="false" '
        f'aria-controls="site-search-panel" aria-label="搜索">搜</button>'
        f'<div class="site-search-panel" id="site-search-panel" hidden>'
        f'<label class="site-search-label" for="site-search-input">搜索</label>'
        f'<input id="site-search-input" class="site-search-input" type="search" '
        f'placeholder="搜索药名、试验名、适应症或公司" autocomplete="off" enterkeyhint="search">'
        f'<div class="site-search-results" role="listbox" aria-label="搜索结果"></div>'
        f'</div></div>'
    )
    return f"""<header class="site-header">
  <div class="header-inner">
    <a class="brand" href="{rel_to(prefix, 'index.html')}">
      <svg class="brand-mark" viewBox="0 0 40 40" aria-hidden="true">
        <circle cx="16" cy="20" r="11" fill="none" stroke="currentColor" stroke-width="2.2"/>
        <circle cx="24" cy="20" r="11" fill="none" stroke="currentColor" stroke-width="2.2"/>
      </svg>
      <span class="brand-text">
        <span class="brand-title">{html.escape(site['title'])}</span>
        <span class="brand-sub">{html.escape(site.get("tagline") or "")}</span>
      </span>
    </a>
    <nav class="nav" aria-label="主导航">
      {toc_btn}{status_jump}<button class="icon-btn nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav-links" aria-label="打开菜单">☰</button>
      <div class="nav-links" id="site-nav-links">{''.join(items)}</div>
      {site_search}
      <button class="icon-btn" id="theme-toggle" type="button" aria-label="切换深浅色">◐</button>
    </nav>
  </div>
</header>"""




def footer_html(prefix: str, site: dict) -> str:
    return f"""<footer class="site-footer">
  <div class="footer-inner">
    <p>{html.escape(site['disclaimer'])}</p>
    <p>页面生成：{html.escape(site['generated'])}（北京时间，UTC+8）。</p>
    <p class="footer-links">
      <a href="{rel_to(prefix, 'feed.xml')}">RSS</a>
      <a href="{rel_to(prefix, 'about.html')}">方法与来源说明</a>
      <a href="{site.get('repo_url', 'https://github.com/okaku1001/io2-adc-tracker')}">GitHub</a>
    </p>
  </div>
</footer>"""


def page(title: str, prefix: str, current: str, site: dict, body: str, extra_head: str = "", body_class: str = "", skips=None) -> str:
    full = title if title == site["title"] else f"{title} · {site['title']}"
    css = rel_to(prefix, "css/style.css")
    js = rel_to(prefix, "js/app.js")
    skip_links = ['<a class="skip" href="#main">跳到正文</a>']
    if skips:
        for href, label in skips:
            skip_links.append(f'<a class="skip" href="{html.escape(href)}">{html.escape(label)}</a>')
    progress = ""
    if body_class == "page-entry":
        progress = '<div class="read-progress" aria-hidden="true"><span></span></div>'
    body_attr = f' class="{html.escape(body_class)}"' if body_class else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{html.escape(full)}</title>
<meta name="description" content="{html.escape(site['tagline'])}">
<meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="{css}">
<link rel="alternate" type="application/rss+xml" title="{html.escape(site['title'])}" href="{rel_to(prefix, 'feed.xml')}">
<link rel="icon" href="{rel_to(prefix, 'favicon.svg')}" type="image/svg+xml">
{extra_head}
</head>
<body{body_attr}>
{progress}
{"".join(skip_links)}
{nav_html(prefix, current, site, toc_launch=(body_class == 'page-entry'))}
<main id="main" class="wrap">
{body}
</main>
{footer_html(prefix, site)}
<script src="{js}" defer></script>
</body>
</html>
"""


def render_table(table: dict) -> str:
    if not table:
        return ""
    heads = "".join(f"<th>{lock_tokens(h)}</th>" for h in table.get("headers", []))
    rows = []
    for row in table.get("rows", []):
        rows.append("<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in row) + "</tr>")
    return f'<div class="table-wrap"><table class="data"><thead><tr>{heads}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def render_sources(sources) -> str:
    if not sources:
        return ""
    bits = []
    for s in sources:
        label = s.get("label") or s.get("url") or "来源"
        url = s.get("url")
        grade = s.get("grade")
        if url:
            bits.append(f'<a href="{html.escape(url)}" rel="noopener noreferrer">{html.escape(label)}</a>')
        else:
            bits.append(html.escape(label))
        if grade:
            bits.append(badge(grade))
    return f'<p class="sources">来源：{" ".join(bits)}</p>'


def entry_url(slug: str, prefix: str = "") -> str:
    return rel_to(prefix, f"entries/{slug}.html")


def layout_group_labels(layout=None):
    layout = layout or {}
    return layout.get("group_labels") or {
        "ivo": "依沃西",
        "cado": "卡度尼利",
        "akeso-other": "康方其他品种与平台",
        "partner": "合作与联用",
        "competitor": "竞争与对照",
        "policy": "政策与规则",
    }


def item_group(it, entries_by_slug):
    slug = it.get("entry")
    if slug and slug in entries_by_slug:
        return entries_by_slug[slug].get("group") or ""
    return it.get("group") or ""


def item_href(it, date, prefix):
    slug = it.get("entry")
    if slug:
        return entry_url(slug, prefix)
    if it.get("pipeline_id"):
        return rel_to(prefix, f"pipeline.html#{it['pipeline_id']}")
    if it.get("href"):
        return it["href"]
    if date:
        return rel_to(prefix, f"daily/{date}.html")
    return rel_to(prefix, "daily/index.html")


def render_group_filter_bar(layout, heading="按管线查看", present=None):
    labels = layout_group_labels(layout)
    if present is not None:
        keys = [key for key in labels if key in present]
        if len(keys) <= 1:
            return ""
    else:
        keys = list(labels)
    buttons = [
        '<button class="filter-btn" type="button" data-key="group" data-val="全部" aria-pressed="true">全部</button>'
    ]
    for key in keys:
        label = labels[key]
        buttons.append(
            f'<button class="filter-btn" type="button" data-key="group" data-val="{html.escape(key)}" aria-pressed="false">{html.escape(label)}</button>'
        )
    return (
        f'<div class="filters feed-filters" data-feed-filter>'
        f'<p class="filter-label">{html.escape(heading)}</p>'
        f'<div class="filter-row">{"".join(buttons)}</div>'
        "</div>"
    )


def layout_item_map(layout: dict) -> dict:
    found = {}
    for section in layout.get("sections", []):
        for item in section.get("items", []):
            slug = item.get("slug")
            if slug:
                found[slug] = item
    return found


def collect_layout_slugs(layout: dict):
    slugs = []
    seen = set()

    def add(slug):
        if slug and slug not in seen:
            seen.add(slug)
            slugs.append(slug)

    for section in layout.get("sections", []):
        for item in section.get("items", []):
            add(item.get("slug"))
            for cluster in item.get("clusters", []):
                for slug in cluster.get("slugs", []):
                    add(slug)
            extra = item.get("related_extra") or {}
            for kind_slugs in extra.values():
                for slug in kind_slugs:
                    add(slug)
    return slugs


def warn_layout(layout: dict, entries):
    by_slug = {e["slug"]: e for e in entries}
    listed = collect_layout_slugs(layout)
    missing = [s for s in listed if s not in by_slug]
    uncovered = [e["slug"] for e in entries if e["slug"] not in set(listed)]
    if missing:
        print("layout missing entries:", ", ".join(missing))
    if uncovered:
        print("entries not in layout:", ", ".join(uncovered))


def related_groups_for(item: dict, layout: dict, hub_slug: str = ""):
    kinds = layout.get("cluster_kinds") or {}
    grouped = {}
    order = []

    def add(kind, slug):
        if not kind or not slug or slug == hub_slug:
            return
        if kind not in grouped:
            grouped[kind] = []
            order.append(kind)
        if slug not in grouped[kind]:
            grouped[kind].append(slug)

    for cluster in item.get("clusters", []):
        kind = kinds.get(cluster.get("title", ""), "试验")
        for slug in cluster.get("slugs", []):
            add(kind, slug)
    extra = item.get("related_extra") or {}
    for kind, slugs in extra.items():
        for slug in slugs:
            add(kind, slug)
    return [(kind, grouped[kind]) for kind in order]


def entry_status_line(entry: dict) -> str:
    return (entry.get("subtitle") or entry.get("status") or entry.get("title") or "").strip()


def render_guide_row(entry: dict, prefix: str, compact: bool, extra_class: str = "") -> str:
    sub = "" if compact else entry_status_line(entry)
    sub_html = f'<p class="catalog-sub">{prose_html(sub)}</p>' if sub else ""
    ind_html = render_indication_mini(entry)
    cls = f"catalog-row{(' ' + extra_class) if extra_class else ''}"
    return f"""<a class="{cls}" href="{html.escape(entry_url(entry['slug'], prefix))}">
    <p class="kicker">{html.escape(entry.get('kicker', ''))}</p>
    <h4 class="catalog-title">{html.escape(entry['title'])}</h4>
    {ind_html}
    {sub_html}
  </a>"""


def entry_latest_iso(entry: dict) -> str:
    dates = []
    if entry.get("updated"):
        dates.append(str(entry["updated"]))
    for ev in entry.get("timeline") or []:
        if ev.get("date"):
            dates.append(str(ev["date"]))
    if not dates:
        return ""
    return max(dates, key=date_key)


def gather_section_entries(section: dict, by_slug: dict):
    """Preserve layout item order. Return hubs as dicts with entry and cluster children."""
    hubs = []
    all_entries = []
    seen = set()
    for item in section.get("items", []):
        slug = item.get("slug")
        entry = by_slug.get(slug)
        if not entry:
            continue
        clusters = []
        child_entries = []
        for cluster in item.get("clusters", []):
            children = []
            for child_slug in cluster.get("slugs", []):
                if child_slug == slug:
                    continue
                child = by_slug.get(child_slug)
                if not child:
                    continue
                children.append(child)
                if child_slug not in seen:
                    seen.add(child_slug)
                    all_entries.append(child)
            children = sort_by_recency(children)
            if children:
                clusters.append((cluster.get("title", ""), children))
                child_entries.extend(children)
        if slug not in seen:
            seen.add(slug)
            all_entries.append(entry)
        hubs.append(
            {
                "item": item,
                "entry": entry,
                "clusters": clusters,
                "children": child_entries,
            }
        )
    return hubs, all_entries


def latest_among(entries) -> str:
    dates = [entry_latest_iso(e) for e in entries if e]
    dates = [d for d in dates if d]
    if not dates:
        return ""
    return max(dates, key=date_key)



def section_count_label(section_id: str, hub_count: int) -> str:
    if section_id in {"product-ivonescimab", "product-cadonilimab", "approved"}:
        return f"{hub_count} 个模块"
    if section_id == "policy":
        return f"{hub_count} 条"
    return f"{hub_count} 条"


BOARD_LABELS = {
    "approved": "已上市",
    "in-development": "在研与平台",
    "partners": "合作",
    "competitors": "竞争",
    "policy": "政策",
}
BOARD_PINS = {
    "approved": ("ivonescimab-china", "cadonilimab"),
    "in-development": ("ligufalimab", "akeso-platforms"),
    "partners": ("summit-az",),
    "competitors": ("pumitamig",),
    "policy": (),
}
BOARD_LIMITS = {
    "approved": 4,
    "in-development": 4,
    "partners": 4,
    "competitors": 4,
    "policy": 2,
}
# 图谱类条目不是品种，首页局面图不露出；完整列表仍在管线页。
BOARD_SKIP = {"head-to-head-map"}
BOARD_LINE_MAX = 72
_SENT_SPLIT = re.compile(r"(?<=[。！？])")


def short_verified_line(text: str, max_chars: int = BOARD_LINE_MAX) -> str:
    """Cut a verified field down to one short sentence. Do not rewrite."""
    text = (text or "").strip()
    if not text:
        return ""
    parts = _SENT_SPLIT.split(text, maxsplit=1)
    line = (parts[0] or text).strip()
    if len(line) <= max_chars:
        return line
    cut = line[:max_chars]
    for sep in ("，", "、", "；", " ", "：", ":"):
        i = cut.rfind(sep)
        if i >= max_chars * 2 // 3:
            cut = cut[:i]
            break
    return cut.rstrip("，、；;：: ") + "…"


# 局面图不用带工作记录用语的句子。只匹配过程语，不改写原文。
_PROCESS_LINE = re.compile(
    r"复核|"
    r"打开并核对|"
    r"打开官网|"
    r"已打开.{0,30}(?:官网|登记|页面|原页)|"
    r"打开中英文|"
    r"打开.{0,24}(?:技术平台页|登记页|官网)|"
    r"交叉核对|"
    r"核对各平台|"
    r"核对官方定义|"
    r"补上已核|"
    r"标明与中报|"
    r"尚未看到原文|"
    r"未能打开|"
    r"未能回到|"
    r"原文未见|"
    r"仍未见登记|"
    r"本期未打开|"
    r"本期未找到|"
    r"本条目此前"
)


def is_process_line(text: str) -> bool:
    return bool(_PROCESS_LINE.search(text or ""))


def clean_verified_line(text: str) -> str:
    line = short_verified_line(text)
    if line and not is_process_line(line):
        return line
    return ""


def entry_board_line(entry: dict) -> str:
    """One-line status from verified fields; skip process/work-record wording."""
    line = clean_verified_line(entry.get("status") or "")
    if line:
        return line
    line = clean_verified_line(entry.get("subtitle") or "")
    if line:
        return line
    events = [ev for ev in (entry.get("timeline") or []) if ev.get("title") or ev.get("summary")]
    events.sort(key=lambda ev: date_key(ev.get("date") or ""), reverse=True)
    for ev in events:
        line = clean_verified_line(ev.get("title") or "") or clean_verified_line(ev.get("summary") or "")
        if line:
            return line
    return clean_verified_line(entry.get("title") or "")


def board_display_name(entry: dict) -> str:
    """Use the entry title. Collapse only an exact 'Name（Name）' duplication."""
    title = (entry.get("title") or entry.get("slug") or "").strip()
    m = re.fullmatch(r"(.+?)\s*[（(]\s*(.+?)\s*[）)]\s*", title)
    if m and m.group(1) == m.group(2):
        return m.group(1)
    return title


def pick_board_slugs(section: dict, by_slug: dict) -> list[str]:
    """Pins first if they belong to this section, then fill by latest verified date."""
    present = []
    for item in section.get("items") or []:
        slug = item.get("slug")
        if slug and slug in by_slug and slug not in BOARD_SKIP and slug not in present:
            present.append(slug)
    if not present:
        return []
    sid = section.get("id") or ""
    limit = BOARD_LIMITS.get(sid, 4)
    pins = [s for s in BOARD_PINS.get(sid, ()) if s in present]
    rest = [s for s in present if s not in pins]
    # 同日按 layout.json 原有顺序补位，不按 slug 字母倒序。
    rest.sort(
        key=lambda s: (date_key(entry_latest_iso(by_slug[s])), -present.index(s)),
        reverse=True,
    )
    chosen = []
    for slug in pins + rest:
        if slug not in chosen:
            chosen.append(slug)
        if len(chosen) >= limit:
            break
    return chosen



_LOCK_TOKEN = re.compile(
    r"(?:"
    # Same-entry day citations stay one visual unit
    r"(?:详见|见本条目|见)\s*(?:本条目\s*)?\d{4}-\d{2}(?:-\d{2})?\s*(?:时间线条目|时间线|条)"
    r"|NCT\d+|ChiCTR\d+|EU\s*CT\s*[\d-]+|BLA\s*\d+"
    r"|PDUFA\s*\d{4}-\d{2}-\d{2}"
    r"|\d{4}-\d{2}-\d{2}"
    r"|\d{4}\s*年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?"
    r"|\d{1,2}\s*月\s*\d{1,2}\s*日"
    # Session clock with zone
    r"|\d{1,2}:\d{2}\s*[–\-−]\s*\d{1,2}:\d{2}\s*(?:SGT|ET|CT|美东)?"
    r"|\d{1,2}:\d{2}\s*(?:SGT|ET|CT|美东)"
    # Hazard ratio / risk ratio + optional CI paren
    r"|HR\s*\d+(?:\.\d+)?(?:\s*[（(][^）)]{0,48}[）)])?"
    r"|风险比\s*\d+(?:\.\d+)?(?:\s*[（(][^）)]{0,48}[）)])?"
    r"|95%\s*CI\s*[:：]?\s*[\d.]+(?:\s*[–\-−]\s*[\d.]+)?"
    r"|[Pp]\s*[=＜<≤]\s*[\d.]+"
    r"|单侧\s*[Pp]\s*[＜<≤=]\s*[\d.]+"
    # Endpoint median arm-vs-arm (keep CI parens glued)
    r"|中位\s*(?:无进展生存期|总生存期|PFS|OS|DOR)?\s*\d+(?:\.\d+)?(?:\s*[（(][^）)]{0,48}[）)])?\s*对\s*\d+(?:\.\d+)?(?:\s*[（(][^）)]{0,48}[）)])?(?:\s*个月)?"
    r"|(?:PFS|OS|ORR|DCR|DOR)\s*中位(?:\s*[（(][^）)]{0,24}[）)])?\s*\d+(?:\.\d+)?(?:\s*[（(][^）)]{0,48}[）)])?\s*对\s*\d+(?:\.\d+)?(?:\s*[（(][^）)]{0,48}[）)])?(?:\s*个月)?"
    r"|\d+(?:\.\d+)?\s*对\s*\d+(?:\.\d+)?(?:\s*个月)?"
    # Counts
    r"|n\s*=\s*[\d,]+"
    r"|入组\s*[\d,]+\s*例"
    r"|[\d,]+\s*例(?:随机)?"
    r"|\d+\s*/\s*\d+(?:\s*例)?"
    r"|\d+(?:\.\d+)?%"
    # Form 8-K and similar
    r"|\d+-K"
    # Latin drug / trial / company tokens, keep short English runs intact
    r"|[A-Za-z][A-Za-z0-9'’./_-]*(?:[ \u00a0]+[A-Za-z0-9][A-Za-z0-9'’./_-]*){0,10}"
    r")"
)

# Clinical answer numbers worth a quiet weight — not every digit in a date or trial code.
_CLIN_NUM_EMPH = re.compile(
    r"(?<![A-Za-z0-9-])("
    # percent answers
    r"\d+(?:\.\d+)?%|"
    # arm-vs-arm
    r"\d+(?:\.\d+)?\s*对\s*\d+(?:\.\d+)?|"
    # HR / 风险比 value (CI paren stays outside this weight span)
    r"(?:HR|风险比)\s*\d+(?:\.\d+)?|"
    r"n\s*=\s*[\d,]+|"
    # months only when clearly a duration answer (not a calendar year alone)
    r"(?<![12]\d{3}-)(?<!年)(?<!月)\d+(?:\.\d+)?\s*个月"
    r")(?![A-Za-z0-9-])"
)


def lock_tokens(text: str) -> str:
    """Escape text; keep clinical atoms (HR/CI, arm-vs-arm, IDs, dates) from mid-token wraps."""
    text = text or ""
    parts = []
    last = 0
    for m in _LOCK_TOKEN.finditer(text):
        parts.append(html.escape(text[last:m.start()]))
        atom = html.escape(m.group(0))
        parts.append(f'<span class="nw clin-atom">{atom}</span>')
        last = m.end()
    parts.append(html.escape(text[last:]))
    return "".join(parts)


def emphasize_clinical_numbers(html_text: str) -> str:
    """Weight clinical answer quantities only; skip text inside tags."""
    if not html_text:
        return ""
    out = []
    for m in re.finditer(r"(<[^>]+>)|([^<]+)", html_text):
        tag, plain = m.group(1), m.group(2)
        if tag:
            out.append(tag)
            continue
        out.append(_CLIN_NUM_EMPH.sub(lambda mm: f'<span class="num">{mm.group(1)}</span>', plain))
    return "".join(out)


def typographic_html(text: str) -> str:
    """Escape like lock_tokens, prefer wrapping after punctuation, weight clinical nums."""
    locked = lock_tokens(text)
    locked = re.sub(r"([，。；、：！？])", r"\1<wbr>", locked)
    return emphasize_clinical_numbers(locked)


def prose_html(text: str) -> str:
    """Reader-facing plain prose: clinical atoms + answer weight. Replaces bare html.escape."""
    return emphasize_clinical_numbers(lock_tokens(text or ""))


def lock_html_text_nodes(fragment: str) -> str:
    """Apply prose_html to text nodes inside an HTML fragment; leave tags intact."""
    if not fragment:
        return ""
    # Unwrap prior clin-atom / num / nw spans completely (open + close).
    # Closing </span> has no class; stripping only classed openers leaves orphans.
    for _ in range(4):
        nxt = re.sub(
            r"<span\b(?=[^>]*\b(?:clin-atom|num|nw)\b)[^>]*>(.*?)</span>",
            lambda m: m.group(1),
            fragment,
            flags=re.S,
        )
        if nxt == fragment:
            break
        fragment = nxt
    out = []
    for m in re.finditer(r"(<[^>]+>)|([^<]+)", fragment):
        tag, plain = m.group(1), m.group(2)
        if tag:
            out.append(tag)
            continue
        if not plain or not plain.strip():
            out.append(plain)
            continue
        out.append(prose_html(html.unescape(plain)))
    return "".join(out)


def polish_static_hub_pages() -> int:
    """Disease hubs are hand-written HTML; lock clinical atoms in <main> prose only."""
    folder = OUT / "diseases"
    if not folder.exists():
        return 0
    n = 0
    for path in sorted(folder.glob("*.html")):
        raw = path.read_text(encoding="utf-8")
        m = re.search(r"(<main\b[^>]*>)(.*?)(</main>)", raw, re.S | re.I)
        if not m:
            continue
        polished = lock_html_text_nodes(m.group(2))
        if polished == m.group(2):
            continue
        path.write_text(raw[: m.start(2)] + polished + raw[m.end(2) :], encoding="utf-8")
        n += 1
    return n


_SENSE_RULES = (
    ("safety", re.compile(r"TRAE|安全性|不良事件|停用|死亡|贫血|QoL|生活质量")),
    (
        "efficacy",
        re.compile(
            r"\bHR\b|风险比|中位|PFS|OS|ORR|DCR|DOR|pCR|缓解|对\s*\d|"
            r"无进展生存期|总生存期|客观缓解|探索性分析|主要终点|次要终点"
        ),
    ),
    (
        "reg",
        re.compile(
            r"受理|获批|CRL|PDUFA|BLA|医保|优先审评|CDE|FDA|申报|批准|完整回复|"
            r"支付范围|协议期|医保目录|药品目录|谈判目录"
        ),
    ),
    (
        "upcoming",
        re.compile(
            r"将于|即将|禁运|解禁|LBA\d*|壁报|口头报告|会上|SABCS|ESMO|"
            r"专场|会期|General Session|预告"
        ),
    ),
    (
        "design",
        re.compile(
            r"登记|NCT\d+|ChiCTR|招募|入组完成|设计为|研究者发起|首次发布|"
            r"Active,\s*Not Recruiting|RECRUITING|PHASE|随机|对照臂|队列"
        ),
    ),
)


def sense_of(sentence: str) -> str:
    """Classify one sentence by clinical role. Display-only; never rewrites text."""
    s = sentence or ""
    for name, rx in _SENSE_RULES:
        if rx.search(s):
            return name
    return "other"


def split_sentences(text: str) -> list[str]:
    parts = re.findall(r"[^。！？!?]+[。！？!]?", text or "")
    return [p.strip() for p in parts if p.strip()]


def render_sentence_paras(
    text: str,
    entry_anchors: dict | None = None,
    entry: dict | None = None,
    prefix: str | None = None,
    p_class: str = "",
    inline_fn=None,
) -> str:
    """One sentence (or original short breath) per block. Never merge across sentences.

    Keeps clinical atom locking via md_inline. Optional sense-* class is only a cue
    for spacing between already-separate lines — it does not join lines.
    """
    inline_fn = inline_fn or (
        lambda t: md_inline(t, entry_anchors=entry_anchors, entry=entry, prefix=prefix)
    )
    text = (text or "").strip()
    if not text:
        return ""
    sents = split_sentences(text)
    if not sents:
        cls = f' class="{p_class}"' if p_class else ""
        return f"<p{cls}>{inline_fn(text)}</p>"
    if len(sents) == 1:
        sense = sense_of(sents[0])
        classes = " ".join(c for c in (p_class, f"sense-{sense}" if sense != "other" else "") if c)
        cls_attr = f' class="{classes}"' if classes else ""
        return f"<p{cls_attr}>{inline_fn(sents[0])}</p>"

    blocks = []
    for sent in sents:
        sense = sense_of(sent)
        classes = " ".join(c for c in (p_class, f"sense-{sense}" if sense != "other" else "") if c)
        cls_attr = f' class="{classes}"' if classes else ""
        blocks.append(f"<p{cls_attr}>{inline_fn(sent)}</p>")
    return f'<div class="sense-stack" role="group">{"".join(blocks)}</div>'


# Back-compat alias: old name must not merge. Callers should prefer render_sentence_paras.
def render_sense_groups(
    text: str,
    entry_anchors: dict | None = None,
    entry: dict | None = None,
    prefix: str | None = None,
    p_class: str = "",
    inline_fn=None,
) -> str:
    return render_sentence_paras(
        text,
        entry_anchors=entry_anchors,
        entry=entry,
        prefix=prefix,
        p_class=p_class,
        inline_fn=inline_fn,
    )


def situation_rows(slugs, by_slug, prefix: str) -> str:
    rows = []
    for slug in slugs:
        entry = by_slug.get(slug)
        if not entry:
            continue
        status = entry_board_line(entry)
        status_html = (
            f'<span class="board-status">{prose_html(status)}</span>' if status else ""
        )
        rows.append(
            "<li>"
            f'<a href="{html.escape(entry_url(slug, prefix))}">'
            f'<span class="board-name">{html.escape(board_display_name(entry))}</span>'
            f"{status_html}"
            "</a></li>"
        )
    return "".join(rows)


def section_rest_slugs(section: dict, by_slug: dict, featured) -> list:
    featured_set = set(featured)
    rest = []
    for item in section.get("items") or []:
        slug = item.get("slug")
        if slug and slug in by_slug and slug not in BOARD_SKIP and slug not in featured_set and slug not in rest:
            rest.append(slug)
    return rest


def render_situation_board(layout: dict, entries, prefix: str) -> str:
    by_slug = {e["slug"]: e for e in entries}
    mods = []
    for section in layout.get("sections") or []:
        slugs = pick_board_slugs(section, by_slug)
        if not slugs:
            continue
        sid = section.get("id") or ""
        label = BOARD_LABELS.get(sid) or section.get("title") or ""
        href = rel_to(prefix, f"pipeline.html#{sid}")
        rows = situation_rows(slugs, by_slug, prefix)
        more_html = ""
        rest = section_rest_slugs(section, by_slug, slugs)
        if rest:
            more_id = f"board-more-{sid}"
            more_html = (
                f'<div class="situation-more">'
                f'<button type="button" class="situation-more-toggle" aria-expanded="false" aria-controls="{html.escape(more_id)}">'
                f"还有 {len(rest)} 条</button>"
                f'<div class="situation-more-body" id="{html.escape(more_id)}" hidden>'
                f'<ul class="situation-list">{situation_rows(rest, by_slug, prefix)}</ul>'
                f"</div></div>"
            )
        mods.append(
            f'<section class="situation-mod" aria-labelledby="board-{html.escape(sid)}">'
            f'<h3 id="board-{html.escape(sid)}"><a href="{html.escape(href)}">{html.escape(label)}</a></h3>'
            f'<ul class="situation-list">{rows}</ul>'
            f"{more_html}"
            "</section>"
        )
    if not mods:
        return ""
    return f"""<section class="situation-board" aria-labelledby="situation-h">
  <div class="section-h">
    <h2 id="situation-h">局面</h2>
    <a href="{rel_to(prefix, "pipeline.html")}">全部展开</a>
  </div>
  <div class="situation-grid">{"".join(mods)}</div>
</section>"""


def render_latest_meta(iso: str) -> str:
    if not iso:
        return ""
    return f'<time datetime="{html.escape(iso)}">最新 {html.escape(fmt_date(iso))}</time>'


def render_section_lookups(section: dict, prefix: str) -> str:
    """Render layout lookups that have no dedicated entry page."""
    blocks = []
    for note in section.get("lookups") or []:
        nid = note.get("id") or ""
        title = note.get("title") or ""
        body = note.get("body") or ""
        kicker = note.get("kicker") or "备查"
        url = note.get("url") or ""
        label = note.get("source_label") or "打开原页"
        src = ""
        if url:
            src = (
                f'<p class="guide-open-entry"><a href="{html.escape(url)}" '
                f'rel="noopener noreferrer">{html.escape(label)}</a></p>'
            )
        attr_id = f' id="{html.escape(nid)}"' if nid else ""
        blocks.append(
            f'<div class="guide-lookup"{attr_id}>'
            f'<p class="kicker">{html.escape(kicker)}</p>'
            f'<p class="guide-mod-name">{html.escape(title)}</p>'
            f'<p class="guide-status">{prose_html(body)}</p>'
            f"{src}"
            "</div>"
        )
    return "".join(blocks)


def render_guide_index(layout: dict, entries, prefix: str) -> str:
    """Compact home directory: section modules link to the full guide."""
    by_slug = {e["slug"]: e for e in entries}
    rows = []
    for section in layout.get("sections", []):
        hubs, all_entries = gather_section_entries(section, by_slug)
        if not hubs:
            continue
        sid = section.get("id") or ""
        href = rel_to(prefix, f"pipeline.html#{sid}")
        count = section_count_label(sid, len(hubs))
        latest = render_latest_meta(latest_among(all_entries))
        rows.append(
            f'<a class="guide-index-row" href="{html.escape(href)}">'
            f'<span class="guide-mod-name">{html.escape(section.get("title", ""))}</span>'
            f'<span class="guide-mod-meta"><span>{html.escape(count)}</span>{latest}</span>'
            f"</a>"
        )
    if not rows:
        return ""
    return f'<nav class="guide-index" aria-label="管线与竞争分块">{"".join(rows)}</nav>'


def render_hub_details(hub: dict, prefix: str) -> str:
    entry = hub["entry"]
    slug = entry["slug"]
    open_href = html.escape(entry_url(slug, prefix))
    clusters_html = []
    for title, children in hub["clusters"]:
        rows = [f"<li>{render_guide_row(child, prefix, False)}</li>" for child in children]
        clusters_html.append(
            f'<div class="guide-cluster">'
            f'<h4>{html.escape(title)}</h4>'
            f'<ul class="catalog-list">{"".join(rows)}</ul>'
            f"</div>"
        )
    item = hub.get("item") or {}
    for cluster in item.get("clusters") or []:
        slugs = cluster.get("slugs") or []
        if slugs and all(s == slug for s in slugs):
            title = cluster.get("title") or ""
            clusters_html.append(
                f'<div class="guide-cluster">'
                f"<h4>{html.escape(title)}</h4>"
                f'<p class="guide-status">已核的研究者发起试验与病例见<a href="{open_href}">本条时间线</a>。</p>'
                f"</div>"
            )
    status = entry_status_line(entry)
    status_html = f'<p class="guide-status">{prose_html(status)}</p>' if status else ""
    raw_status = (entry.get("status") or "").strip()
    if raw_status:
        anchors = timeline_date_anchors(entry)
        body = render_sentence_paras(
            raw_status,
            entry_anchors=anchors,
            entry=entry,
            prefix=prefix,
            p_class="guide-status-line",
        )
        status_html += (
            '<section class="guide-current" aria-labelledby="guide-current-'
            + html.escape(slug)
            + '">'
            f'<p class="guide-current-label" id="guide-current-{html.escape(slug)}">当前状态</p>'
            f"{body}"
            "</section>"
        )
    child_n = len(hub["children"])
    hub_count = f"<span>{child_n} 条相关</span>" if child_n else ""
    hub_latest = render_latest_meta(latest_among([entry] + hub["children"]))
    kicker = html.escape(entry.get("kicker", ""))
    kicker_html = f'<span class="kicker">{kicker}</span>' if kicker else ""
    hub_inds = render_indication_mini(entry, limit=4)
    hub_search = html.escape(entry_search_text(entry))
    return (
        f'<details class="guide-mod is-hub" id="{html.escape(slug)}" data-search="{hub_search}">'
        f'<summary class="guide-mod-head">'
        f"{kicker_html}"
        f'<span class="guide-mod-name">{html.escape(entry["title"])}</span>'
        f'<span class="guide-mod-meta">{hub_count}{hub_latest}</span>'
        f"</summary>"
        f'<div class="guide-mod-body">'
        f"{hub_inds}"
        f"{status_html}"
        f'<p class="guide-open-entry"><a href="{open_href}">打开该条目</a></p>'
        f'{"".join(clusters_html)}'
        f"</div>"
        f"</details>"
    )


def render_alias_anchors(section: dict) -> str:
    aliases = section.get("alias_ids") or []
    return "".join(
        f'<span id="{html.escape(aid)}" class="hash-alias" hidden></span>'
        for aid in aliases
        if aid and aid != section.get("id")
    )


def render_guide(layout: dict, entries, prefix: str, compact: bool = False) -> str:
    if compact:
        return render_guide_index(layout, entries, prefix)
    by_slug = {e["slug"]: e for e in entries}
    chunks = []
    for section in layout.get("sections", []):
        hubs, all_entries = gather_section_entries(section, by_slug)
        if not hubs:
            continue
        sid = section.get("id") or ""
        alias_html = render_alias_anchors(section)
        hub_html = [render_hub_details(hub, prefix) for hub in hubs]
        lookups = render_section_lookups(section, prefix)
        if section.get("unwrap"):
            heading = section.get("title") or ""
            if heading:
                head_html = (
                    f'<p class="guide-quiet-label" id="{html.escape(sid)}">'
                    f"{html.escape(heading)}</p>"
                )
            elif sid:
                head_html = f'<span id="{html.escape(sid)}" class="hash-alias" hidden></span>'
            else:
                head_html = ""
            chunks.append(alias_html + head_html + "".join(hub_html) + lookups)
            continue
        count = section_count_label(sid, len(hubs))
        latest = render_latest_meta(latest_among(all_entries))
        sec_search = html.escape(
            " ".join(
                [
                    section.get("title", ""),
                    sid,
                    " ".join(h.get("entry", {}).get("title", "") for h in hubs),
                    " ".join(entry_search_text(h["entry"]) for h in hubs if h.get("entry")),
                ]
            )
        )
        chunks.append(
            f'{alias_html}<details class="guide-mod is-section" id="{html.escape(sid)}" data-search="{sec_search}">'
            f'<summary class="guide-mod-head">'
            f'<span class="guide-mod-name">{html.escape(section.get("title", ""))}</span>'
            f'<span class="guide-mod-meta"><span>{html.escape(count)}</span>{latest}</span>'
            f"</summary>"
            f'<div class="guide-mod-body">'
            f'{"".join(hub_html)}'
            f"{lookups}"
            f"</div>"
            f"</details>"
        )
    if not chunks:
        return ""
    return f'<div class="guide guide-modules">{"".join(chunks)}</div>'



def render_related(entry: dict, layout: dict, entries, prefix: str) -> str:
    item = layout_item_map(layout).get(entry["slug"])
    if not item:
        return ""
    groups = related_groups_for(item, layout, hub_slug=entry["slug"])
    if not groups:
        return ""
    by_slug = {e["slug"]: e for e in entries}
    blocks = []
    for kind, slugs in groups:
        lis = []
        children = [by_slug[s] for s in slugs if s in by_slug]
        for child in sort_by_recency(children):
            slug = child["slug"]
            kicker = html.escape(child.get("kicker", ""))
            kicker_html = f'<span class="kicker">{kicker}</span>' if kicker else ""
            lis.append(
                f'<li><a href="{html.escape(entry_url(slug, prefix))}">{kicker_html}'
                f'<span class="related-title">{html.escape(child["title"])}</span></a></li>'
            )
        if lis:
            blocks.append(
                f"<h3>{html.escape(kind)}</h3><ul class=\"related-list\">{''.join(lis)}</ul>"
            )
    if not blocks:
        return ""
    guide_href = rel_to(prefix, f"pipeline.html#{entry['slug']}")
    more = '<p class="related-more"><a href="' + html.escape(guide_href) + '">在「管线与竞争」中查看</a></p>'
    return (
        '<section class="related" aria-labelledby="related-h">'
        '<h2 id="related-h">相关条目</h2>'
        + "".join(blocks)
        + more
        + "</section>"
    )



def event_anchor(date: str, index: int) -> str:
    safe = re.sub(r"[^0-9A-Za-z-]+", "-", str(date)).strip("-")
    return f"ev-{safe}-{index}"


def render_entry(entry: dict, site: dict, layout: dict, entries) -> str:
    events = sorted(entry.get("timeline", []), key=lambda item: date_key(item["date"]), reverse=True)
    entry_anchors = {}
    for i, ev in enumerate(events):
        d = (ev.get("date") or "").strip()
        if d and d not in entry_anchors:
            entry_anchors[d] = event_anchor(d, i)
    timeline_html = []
    toc_items = []
    for i, ev in enumerate(events):
        eid = event_anchor(ev["date"], i)
        grades = "".join(badge(g) for g in ev.get("grades", []))
        ev_body, ev_notes = split_corrections(ev.get("body", ""), str(ev.get("date", ""))[:4])
        timeline_html.append(f"""<li id="{html.escape(eid)}">
  <div class="t-date">{html.escape(fmt_date(ev['date']))} {grades}</div>
  <h2>{html.escape(ev['title'])}</h2>
  {md_blocks(ev_body, entry_anchors=entry_anchors)}
  {render_corrections(ev_notes, entry_anchors=entry_anchors)}
  {render_table(ev.get('table'))}
  {render_sources(ev.get('sources', []))}
</li>""")
        toc_items.append(
            f'<li><a href="#{html.escape(eid)}"><span class="toc-date">{html.escape(fmt_date(ev["date"]))}</span><span class="toc-title">{html.escape(ev["title"])}</span></a></li>'
        )
    impact = entry.get("impact") or {}
    impact_html = ""
    if impact.get("text"):
        impact_html = f"""<aside class="impact">
  <h2>对康方的影响</h2>
  {md_blocks(impact['text'], entry_anchors=entry_anchors)}
  <p class="attr">{html.escape(impact.get('attribution', '研究组判断'))}</p>
</aside>"""
    status = entry.get("status", "")
    status_html = ""
    if status:
        year_hint = str(entry.get("updated") or entry.get("date") or "")[:4]
        status_body, status_notes = split_corrections(status, year_hint)
        # Keep wording intact; one sentence per line (never merge disclosures).
        status_paras = render_sentence_paras(
            status_body,
            entry_anchors=entry_anchors,
            p_class="status-text",
        )
        status_html = f"""<section class="status-box" aria-labelledby="status-heading">
  <h2 id="status-heading" class="status-label">当前状态</h2>
  {status_paras}
  {render_corrections(status_notes, entry_anchors=entry_anchors)}
</section>"""
    related_html = render_related(entry, layout or {}, entries or [], "../")
    summary_body, summary_notes = split_corrections(
        entry.get("summary", ""), str(entry.get("updated") or "")[:4]
    )
    verified_html = render_verified_numbers(entry, entry_anchors=entry_anchors)
    toc_jumps = []
    if verified_html:
        toc_jumps.append(
            '<li class="toc-jump"><a href="#verified-numbers-h"><span class="toc-title">已核数字</span></a></li>'
        )
    if status_html:
        toc_jumps.append(
            '<li class="toc-jump"><a href="#status-heading"><span class="toc-title">当前状态</span></a></li>'
        )
    toc_html = ""
    if toc_jumps or toc_items:
        event_ol = f"<ol class=\"toc-events\">{''.join(toc_items)}</ol>" if toc_items else ""
        jump_ol = f"<ol class=\"toc-jumps\">{''.join(toc_jumps)}</ol>" if toc_jumps else ""
        toc_html = f"""<div class="toc-slot">
<nav class="toc" id="entry-toc" aria-labelledby="toc-label">
  <div class="toc-panel-head">
    <p class="toc-label" id="toc-label">本页目录</p>
    <button class="toc-close" type="button" aria-label="关闭本页目录">关闭</button>
  </div>
  <p class="toc-resume hidden"></p>
  {jump_ol}
  {event_ol}
</nav>
</div>"""
    skips = [("#timeline", "跳到时间线")] if events else None
    if toc_jumps or toc_items:
        skips = (skips or []) + [("#entry-toc", "本页目录")]
    entry_up_html = render_entry_upcoming(entry, site)
    up_block = f"  {entry_up_html}\n" if entry_up_html else ""
    clinical_strip = render_clinical_strip(entry)
    body = f"""<article class="entry-layout">
  <header class="entry-header">
    <p class="kicker">{html.escape(entry.get('kicker', '临床条目'))}</p>
    <h1>{html.escape(entry['title'])}</h1>
    <p class="lede muted">{md_inline(entry.get('subtitle', ''), entry_anchors=entry_anchors)}</p>
    {clinical_strip}
  </header>
  {verified_html}
  {status_html}
{up_block}  <section class="summary">{md_blocks(summary_body, entry_anchors=entry_anchors)}{render_corrections(summary_notes, entry_anchors=entry_anchors)}</section>
  {render_clinical_context(entry, entry_anchors=entry_anchors)}
  {toc_html}
  <ol class="timeline" id="timeline">
{''.join(timeline_html)}
  </ol>
  {impact_html}
  {related_html}
  <p class="entry-updated muted">最后写入本条目的资料日期：{html.escape(fmt_date(entry.get('updated', site.get('source_as_of', '2026-11-10'))))}。</p>
</article>
"""
    return page(entry["title"], "../", "entry", site, body, body_class="page-entry", skips=skips)


def unique(seq):
    out, seen = [], set()
    for x in seq:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def entries_index(entries, site, layout=None):
    layout = layout or {}
    group_labels = layout.get("group_labels") or {
        "ivo": "依沃西",
        "cado": "卡度尼利",
        "akeso-other": "康方其他品种与平台",
        "partner": "合作与联用",
        "competitor": "竞争与对照",
        "policy": "政策与规则",
    }
    group_order = unique(
        [g for g in group_labels if any(e.get("group") == g for e in entries)]
        + [e.get("group") for e in entries if e.get("group")]
    )
    companies = unique(c for e in entries for c in e.get("companies", []))
    drugs = unique(d for e in entries for d in e.get("drugs", []))
    inds = unique(i for e in entries for i in e.get("indications", []))

    def btns(key, vals):
        first = f'<button class="filter-btn" type="button" data-key="{key}" data-val="全部" aria-pressed="true">全部</button>'
        rest = "".join(
            f'<button class="filter-btn" type="button" data-key="{key}" data-val="{html.escape(v)}" aria-pressed="false">{html.escape(v)}</button>'
            for v in vals
        )
        return first + rest

    cards = []
    for e in entries:
        search = entry_search_text(e)
        updated = e.get("updated") or site.get("source_as_of", "2026-11-10")
        sub = e.get("subtitle") or ""
        sub_html = f'<p class="entry-sub">{prose_html(sub)}</p>' if sub else ""
        cards.append(
            f"""<a class="entry-row" data-entry-card href="{html.escape(e['slug'])}.html"
              data-group="{html.escape(e.get('group', ''))}"
              data-companies="{'|'.join(e.get('companies', []))}"
              data-drugs="{'|'.join(e.get('drugs', []))}"
              data-indications="{'|'.join(e.get('indications', []))}"
              data-updated="{html.escape(updated)}"
              data-order="{len(cards)}"
              data-search="{html.escape(search)}">
  <p class="kicker">{html.escape(e.get('kicker', ''))}</p>
  <h3 class="entry-title">{html.escape(e['title'])}</h3>
  {sub_html}
  <p class="entry-meta"><time datetime="{html.escape(updated)}">{html.escape(fmt_date(updated))}</time></p>
  <div class="card-foot">{chips(e.get('indications', [])[:3])}{chips(e.get('drugs', [])[:2])}</div>
</a>"""
        )
    group_btns = '<button class="filter-btn" type="button" data-key="group" data-val="全部" aria-pressed="true">全部</button>'
    group_btns += "".join(
        f'<button class="filter-btn" type="button" data-key="group" data-val="{html.escape(g)}" aria-pressed="false">{html.escape(group_labels.get(g, g))}</button>'
        for g in group_order
    )
    def facet(key, label, vals):
        search_ph = "搜索" + label
        return (
            f'<div class="filter-pick" data-facet="{key}">'
            f'<p class="filter-label" id="label-{key}">{html.escape(label)}</p>'
            f'<input type="search" class="facet-search" placeholder="{html.escape(search_ph)}" aria-labelledby="label-{key}">'
            f'<div class="filter-row" data-facet-list="{key}">{btns(key, vals)}</div>'
            "</div>"
        )

    total = len(cards)
    body = f"""<header class="hero">
  <h1>条目</h1>
  <p class="lede">按药、试验或事件线组织。同一条线的新旧进展写在同一页，按时间往下读。</p>
</header>
<div class="filters">
  <div class="search-box"><input id="entry-search" type="search" placeholder="搜索药名、试验名、适应症或公司" aria-label="搜索条目"></div>
  <div class="filter-toolbar">
    <p class="filter-count" id="filter-count" aria-live="polite">显示 {total} 条</p>
    <div class="sort-row" role="group" aria-label="排序">
      <button type="button" class="sort-btn" data-sort="pipeline" aria-pressed="true">按管线</button>
      <button type="button" class="sort-btn" data-sort="updated" aria-pressed="false">按最近更新</button>
    </div>
  </div>
  <div class="filter-groups is-primary">
    <div><p class="filter-label">分类</p><div class="filter-row">{group_btns}</div></div>
  </div>
  <details class="more-filters" id="more-filters">
    <summary>更多筛选<span class="more-filters-hint" data-more-state></span></summary>
    <div class="more-filters-body">
      {facet("company", "公司", companies)}
      {facet("drug", "药物", drugs)}
      {facet("indication", "适应症", inds)}
    </div>
  </details>
</div>
<div class="entry-list">{''.join(cards)}</div>
<div id="filter-empty" class="empty-state hidden" role="status">
  <p class="empty-state-kicker">筛选</p>
  <p class="empty-state-title">没有符合条件的条目</p>
  <p class="empty-state-body">可以放宽分类，或清除公司、药物、适应症和搜索条件。</p>
  <p class="empty-state-actions"><button type="button" class="empty-action" data-clear-filters>清除筛选</button></p>
</div>
"""
    return page("条目", "../", "entries", site, body, body_class="page-entries")



def daily_page(day, entries_by_slug, site, layout=None, dailies=None):
    layout = layout or {}
    labels = layout_group_labels(layout)
    date = day.get("date") or ""
    grouped = {key: [] for key in labels}
    other = []
    for it in day.get("items", []):
        group = item_group(it, entries_by_slug)
        if group in grouped:
            grouped[group].append(it)
        else:
            other.append((group, it))
    sections = []
    for key, label in labels.items():
        bucket = grouped[key]
        if not bucket:
            continue
        articles = []
        for it in bucket:
            href = item_href(it, date, "../")
            title = it.get("headline") or (entries_by_slug.get(it.get("entry"), {}) or {}).get("title", "")
            grades = "".join(badge(g) for g in it.get("grades", []))
            if href:
                link = f'<a href="{html.escape(href)}">{lock_tokens(title)}</a>'
            else:
                link = lock_tokens(title)
            articles.append(
                f'<article class="day-item" data-feed-item data-group="{html.escape(item_group(it, entries_by_slug))}">'
                f"<h2>{link}</h2>"
                f'<p class="day-grades">{grades}</p>'
                f"{md_blocks(it.get('blurb', ''))}"
                "</article>"
            )
        sections.append(
            f'<section class="day-group" data-feed-section data-group="{html.escape(key)}">'
            f"<h2>{html.escape(label)}</h2>"
            f"{''.join(articles)}"
            "</section>"
        )
    for group, it in other:
        href = item_href(it, date, "../")
        title = it.get("headline") or ""
        grades = "".join(badge(g) for g in it.get("grades", []))
        link = f'<a href="{html.escape(href)}">{lock_tokens(title)}</a>' if href else lock_tokens(title)
        sections.append(
            f'<article class="day-item" data-feed-item data-group="{html.escape(group)}">'
            f"<h2>{link}</h2>"
            f'<p class="day-grades">{grades}</p>'
            f"{md_blocks(it.get('blurb', ''))}"
            "</article>"
        )
    note = md_blocks(day.get("note", ""))
    if day.get("note"):
        extra = f'<div class="{"empty-note" if not sections else "day-note"}">{note}</div>'
    else:
        extra = ""
    if not sections:
        # Quiet day: considered empty state, not a dashed placeholder.
        raw_note = (day.get("note") or "").strip()
        if raw_note:
            # Avoid repeating the same title twice when the note already says it.
            cleaned = re.sub(
                r"^本日无新增重大临床动态[。．.\s]*",
                "",
                raw_note,
                count=1,
            ).strip()
            note_body = md_blocks(cleaned) if cleaned else "<p>已查过监管决定与 III 期读出，没有需要并入条目的新进展。</p>"
        else:
            note_body = "<p>已查过监管决定与 III 期读出，没有需要并入条目的新进展。</p>"
        content = (
            '<div class="empty-state" role="status">'
            '<p class="empty-state-kicker">安静日</p>'
            '<p class="empty-state-title">本日无新增重大临床动态</p>'
            f'<div class="empty-state-body">{note_body}</div>'
            '<p class="empty-state-actions"><a href="index.html">查看全部日期</a></p>'
            "</div>"
        )
    else:
        present = {sec.split("data-group=", 1)[1].split('"', 2)[1] for sec in sections if "data-group=" in sec}
        filt = render_group_filter_bar(layout, present=present)
        empty = (
            '<div id="feed-filter-empty" class="empty-state hidden" role="status">'
            '<p class="empty-state-kicker">筛选</p>'
            '<p class="empty-state-title">这一天没有符合筛选的动态</p>'
            '<p class="empty-state-body">当前管线分组下没有条目。可以改回「全部」，或换一组再看。</p>'
            '<p class="empty-state-actions"><button type="button" class="empty-action" data-feed-clear>显示全部</button></p>'
            "</div>"
        )
        content = extra + filt + "".join(sections) + empty
    day_nav = daily_adjacent_nav(day, dailies or [])
    # Quiet days are short: one nav is enough. Days with items keep a copy after the content.
    bottom_nav = day_nav if sections else ""
    raw_title = (day.get("title") or "").strip()
    # Skip generic "管线动态 · YYYY-MM-DD" under an h1 that already shows the date.
    if raw_title and re.fullmatch(r"管线动态\s*[·•]\s*\d{4}-\d{2}-\d{2}", raw_title):
        lede_html = ""
    elif raw_title:
        lede_html = f'<p class="lede">{html.escape(raw_title)}</p>'
    else:
        lede_html = ""
    body = f"""<article class="brief">
  <header class="brief-header">
    <p class="kicker">每日动态</p>
    <h1>{fmt_date(day['date'])}</h1>
    {lede_html}
  </header>
  {day_nav}
  {content}
  {bottom_nav}
</article>
"""
    return page(fmt_date(day["date"]), "../", "daily", site, body, body_class="page-daily")



def _upcoming_iso_date(when: str):
    m = re.match(r"(\d{4}-\d{2}-\d{2})", when or "")
    return m.group(1) if m else ""


def upcoming_item_passed(u: dict, as_of: str) -> bool:
    if u.get("passed"):
        return True
    iso = _upcoming_iso_date(u.get("when", ""))
    return bool(iso and as_of and iso < as_of)


def render_upcoming_track(
    site: dict,
    prefix: str,
    future_only: bool = False,
    limit_dates: int | None = None,
    more_href: str | None = None,
    track_id: str = "upcoming",
) -> str:
    upcoming = site.get("upcoming", [])
    if not upcoming:
        return ""

    as_of = site.get("source_as_of") or ""

    def item_passed(u: dict) -> bool:
        return upcoming_item_passed(u, as_of)

    def rail_lis(items, passed: bool, date_only: bool = False) -> str:
        bits = []
        for u in items:
            cls = ' class="is-passed"' if passed else ""
            title = prose_html(u.get("title", ""))
            slug = u.get("slug")
            if slug:
                title_html = f'<a class="rail-title" href="{html.escape(entry_url(slug, prefix))}">{title}</a>'
            else:
                title_html = f'<p class="rail-title">{title}</p>'
            when = u.get("when", "")
            if date_only:
                iso = _upcoming_iso_date(when)
                when = iso or when
            bits.append(
                f"""<li{cls}>
  <p class="when">{prose_html(when)}</p>
  {title_html}
</li>"""
            )
        return "".join(bits)

    future = [u for u in upcoming if not item_passed(u)]
    past = [] if future_only else [u for u in upcoming if item_passed(u)]
    date_only = False
    if limit_dates:
        selected = []
        seen_dates: list[str] = []
        for u in future:
            iso = _upcoming_iso_date(u.get("when", ""))
            if not iso:
                continue
            if iso not in seen_dates:
                if len(seen_dates) >= limit_dates:
                    continue
                seen_dates.append(iso)
            selected.append(u)
        future = selected
        past = []
        date_only = True
    rail_items = rail_lis(future, False, date_only=date_only) + rail_lis(past, True)
    if not rail_items:
        return ""
    id_attr = f' id="{html.escape(track_id)}"' if track_id else ""
    more = ""
    if more_href:
        more = (
            f'<p class="section-links"><a href="{html.escape(more_href)}">全部即将到来</a></p>'
        )
    return f"""<aside class="upcoming-track"{id_attr} aria-labelledby="upcoming-h">
  <div class="section-h is-quiet"><h2 id="upcoming-h">即将到来</h2>{more}</div>
  <ul class="date-rail">{rail_items}</ul>
</aside>"""


def render_entry_upcoming(entry: dict, site: dict) -> str:
    """Upcoming dates that already belong to this entry. Do not invent new ones."""
    slug = entry.get("slug") or ""
    if not slug:
        return ""
    as_of = site.get("source_as_of") or ""
    items = [
        u
        for u in (site.get("upcoming") or [])
        if u.get("slug") == slug and not upcoming_item_passed(u, as_of)
    ]
    if not items:
        return ""
    bits = []
    for u in items:
        bits.append(
            f"""<li>
  <p class="when">{prose_html(u.get('when', ''))}</p>
  <p class="rail-title">{prose_html(u.get('title', ''))}</p>
</li>"""
        )
    return f"""<aside class="entry-upcoming" aria-labelledby="entry-upcoming-h">
  <h2 id="entry-upcoming-h">即将到来</h2>
  <ul class="date-rail">{''.join(bits)}</ul>
</aside>"""


def daily_adjacent_nav(day: dict, dailies) -> str:
    """Previous and next dated issues, labeled with the neighbour's date."""
    if not dailies:
        return ""
    chrono = sorted(dailies, key=lambda d: d.get("date") or "")
    dates = [d.get("date") or "" for d in chrono]
    current = day.get("date") or ""
    try:
        idx = dates.index(current)
    except ValueError:
        return '<nav class="day-nav" aria-label="相邻日期"><a href="index.html">全部日期</a></nav>'
    older = chrono[idx - 1] if idx > 0 else None
    newer = chrono[idx + 1] if idx + 1 < len(chrono) else None
    older_html = (
        f'<a class="day-nav-prev" rel="prev" href="{html.escape(older["date"])}.html">'
        f'<span class="day-nav-dir">前一天</span>'
        f'<span class="day-nav-date">{html.escape(older["date"])}</span></a>'
        if older
        else '<span class="day-nav-prev is-empty"></span>'
    )
    newer_html = (
        f'<a class="day-nav-next" rel="next" href="{html.escape(newer["date"])}.html">'
        f'<span class="day-nav-dir">后一天</span>'
        f'<span class="day-nav-date">{html.escape(newer["date"])}</span></a>'
        if newer
        else '<span class="day-nav-next is-empty"></span>'
    )
    return (
        f'<nav class="day-nav" aria-label="相邻日期">'
        f"{older_html}"
        f'<a class="day-nav-index" href="index.html">全部日期</a>'
        f"{newer_html}"
        f"</nav>"
    )


def render_verified_scan(body: str, entry_anchors: dict | None = None) -> str:
    """Display-only: one verified-line per sentence. Do not merge disclosures."""
    text = (body or "").strip()
    if not text:
        return ""
    blocks = []
    for para in [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]:
        sents = split_sentences(para)
        if not sents:
            sents = [para]
        for sent in sents:
            html_line = md_inline(sent, entry_anchors=entry_anchors)
            blocks.append(f'<p class="verified-line">{html_line}</p>')
    return "".join(blocks)


def render_verified_numbers(entry: dict, entry_anchors: dict | None = None) -> str:
    block = entry.get("verified_numbers") or {}
    title = (block.get("title") or "").strip()
    body = (block.get("body") or "").strip()
    if not title and not body:
        return ""
    heading = html.escape(title or "已核数字")
    return f"""<section class="verified-numbers" aria-labelledby="verified-numbers-h">
  <h2 id="verified-numbers-h">{heading}</h2>
  <div class="verified-body">{render_verified_scan(body, entry_anchors=entry_anchors)}</div>
</section>"""


def daily_index(dailies, site):
    cards = []
    for d in dailies:
        n = len(d.get("items", []))
        cls = "has" if n else ""
        label = f"{n} 条" if n else "无重大新增"
        cards.append(
            f'<a class="{cls}" href="{d["date"]}.html"><strong>{d["date"]}</strong><span class="n">{html.escape(label)}</span></a>'
        )
    up_block = render_upcoming_track(site, "../")
    body = f"""<header class="hero">
  <h1>每日动态</h1>
  <p class="lede">每天只作索引，详情在对应条目里按时间线更新。安静的日子也会记下：查过、没有新的监管决定或 III 期读出。</p>
</header>
<div class="cal">{''.join(cards)}</div>
{up_block}
"""
    return page("每日动态", "../", "daily", site, body, body_class="page-daily-index")



def home_lead_blurb(blurb: str) -> str:
    """Shorten homepage lead from existing verified text; do not invent wording."""
    text = (blurb or "").strip()
    if not text:
        return ""
    parts = re.findall(r"[^。！？!?]+[。！？!]?", text)
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) <= 3:
        return text
    chosen = []
    for i, p in enumerate(parts):
        if i == 0 or any(k in p for k in ("不是", "入组", "HR", "中位", "探索性")):
            chosen.append(p)
        if len([c for c in chosen if c]) >= 4:
            break
    for p in parts:
        if "探索性" in p and p not in chosen:
            chosen.append(p)
            break
    # Keep relative order from original
    ordered = [p for p in parts if p in chosen]
    return "".join(ordered) if ordered else text


def home(entries, dailies, site, layout=None):
    by_slug_home = {e["slug"]: e for e in entries}
    recent_items = []
    # Lead plus a short list. Do not dump a long feed on the home page.
    cap = 7
    for d in dailies:
        for it in d.get("items", []):
            slug = it.get("entry") or ""
            recent_items.append(
                {
                    "date": d["date"],
                    "href": item_href(it, d["date"], ""),
                    "headline": it.get("headline", ""),
                    "blurb": it.get("blurb", ""),
                    "group": item_group(it, by_slug_home),
                    "entry": by_slug_home.get(slug),
                }
            )
            if len(recent_items) >= cap:
                break
        if len(recent_items) >= cap:
            break

    lead_html = ""
    if recent_items:
        lead = recent_items[0]
        blurb = home_lead_blurb(lead.get("blurb") or "")
        blurb_html = f'<p class="lead-blurb">{typographic_html(blurb)}</p>' if blurb else ""
        scan = scan_anchor_html(lead.get("entry"))
        lead_html = f"""<a class="lead" href="{html.escape(lead['href'])}">
  <p class="lead-meta"><span class="lead-date">{html.escape(lead['date'])}</span><span class="lead-kind">已核更新</span></p>
  {scan}
  <h3 class="lead-title">{lock_tokens(lead.get("headline") or "")}</h3>
  {blurb_html}
</a>"""

    list_html = ""
    rest = recent_items[1:]
    if rest:
        lis = []
        for it in rest:
            scan = scan_anchor_html(it.get("entry"), limit_drugs=1)
            lis.append(
                f"""<li><a class="story-item" href="{html.escape(it['href'])}">
  <time datetime="{html.escape(it['date'])}">{html.escape(it['date'])}</time>
  <span class="story-main">{scan}<span class="story-title">{lock_tokens(it.get("headline") or "")}</span></span>
</a></li>"""
            )
        list_html = f'<ul class="story-list">{"".join(lis)}</ul>'

    brief_link = ""
    if dailies and (dailies[0].get("items") or []):
        brief_link = '<a class="briefing-entry" href="briefing.html">今日简报</a>'
    news_block = f"""<section class="briefing-news" aria-labelledby="recent-h">
  <div class="section-h">
    <p class="section-eyebrow">已核临床与监管</p>
    <h2 id="recent-h">最近新了什么</h2>
    <p class="section-links">{brief_link}<a href="daily/index.html">全部日期</a></p>
  </div>
  {lead_html}
  {list_html}
</section>"""

    up_block = render_upcoming_track(
        site,
        "",
        future_only=True,
        limit_dates=4,
        more_href="daily/index.html#upcoming",
        track_id="upcoming-preview",
    )
    as_of = html.escape(site.get("source_as_of", "2026-11-10"))
    body = f"""<p class="site-domain">生物医药 · 已核临床与监管动态</p>
<p class="meta-row home-as-of">资料截至 {as_of}（北京时间）</p>
<div class="home-board">
{news_block}
{up_block}
</div>
"""
    return page(site["title"], "", "home", site, body, body_class="page-home")


def pipeline_page(entries, site, layout=None):
    layout = layout or {}
    title = layout.get("page_title") or "管线与竞争"
    intro = (layout.get("intro") or "").strip()
    intro_html = f'<p class="lede">{prose_html(intro)}</p>' if intro else ""
    tools = """<div class="pipeline-tools">
  <div class="search-box pipeline-search">
    <input id="pipeline-search" type="search" placeholder="搜索药名、试验名、适应症或公司" aria-label="搜索药名、试验名、适应症或公司" autocomplete="off">
  </div>
  <nav class="pipeline-by-disease" aria-label="按疾病看">
    <p class="guide-quiet-label">按疾病看</p>
    <p class="pipeline-disease-links"><a href="diseases/lung.html">肺癌</a><a href="diseases/gastric.html">胃癌</a><a href="diseases/lupus.html">红斑狼疮</a><a href="diseases/index.html">疾病索引</a></p>
  </nav>
</div>
<div id="pipeline-search-empty" class="empty-state hidden" role="status">
  <p class="empty-state-kicker">搜索</p>
  <p class="empty-state-title">没有符合条件的模块</p>
  <p class="empty-state-body">可以换个药名、试验名或公司再试，或清除搜索看全部品种。</p>
  <p class="empty-state-actions"><button type="button" class="empty-action" data-pipeline-clear>清除搜索</button></p>
</div>"""
    body = f"""<header class="hero">
  <p class="section-eyebrow">按品种查阅试验、合作与竞争</p>
  <h1>{html.escape(title)}</h1>
  {intro_html}
</header>
{tools}
{render_guide(layout, entries, "", compact=False)}
<p class="guide-foot"><a href="entries/index.html">全部条目</a> · <a href="index.html">返回首页最近动态</a></p>
"""
    return page(title, "", "pipeline", site, body, body_class="page-pipeline")


def about_page(site):
    body = f"""<div class="about-layout">
<header class="hero">
  <h1>关于本站</h1>
  <p class="lede">怎么读、数字怎么核、来源怎么分，以及覆盖到哪里为止。</p>
</header>
<aside class="about-rail" aria-label="入口">
  <p class="guide-quiet-label">从哪进</p>
  <ul class="about-rail-links">
    <li><a href="index.html">首页 · 最近更新</a></li>
    <li><a href="pipeline.html">管线与竞争</a></li>
    <li><a href="daily/index.html">全部日期</a></li>
    <li><a href="diseases/index.html">疾病索引</a></li>
    <li><a href="entries/index.html">全部条目</a></li>
  </ul>
  <p class="about-rail-note">细节都在原条目时间线里；每日动态只作索引。</p>
</aside>
<div class="read about-body">
  <p>同一条试验、同一个药、同一件监管事项只保留一个条目。新进展并进原条目的时间线，不按日期拆成互不相干的短讯。</p>
  <p>数字带来源和日期；不同时点的口径写成轨迹，并注明以哪一版为准。没有头对头比较时不写「优于」或「低于」。跨试验数字只并置，并说明不可比。</p>
  <p>来源分成四类，条目里会看得见：</p>
  <ul>
    <li><strong>一手</strong>：交易所或公司公告、监管机构、登记库、会议官方摘要、原始论文；</li>
    <li><strong>二手</strong>：媒体、会议转述、第三方数据库；</li>
    <li><strong>未核实</strong>：尚未看到原文或未能回到原页；</li>
    <li><strong>推论</strong>：写明依据，以及判断来自研究组而非公司原文。</li>
  </ul>
  <p>本站不收录股价、融资细节、持仓或买卖建议，也不把计划中的日期写成已经读出或已经获批。相关政策与交易规则核实后也会单独成条。不把与康方不构成竞争或合作的公司整线搬进来。覆盖仍在按已核材料补全，不表示已经穷尽。</p>
  <p>公开站每天约 8:30（北京时间）更新一次，周末也更新。已上线内容若发现错误，会尽快在原条目改正并注明日期和依据。</p>
</div>
</div>
"""
    body = re.sub(
        r'(<div class="read about-body">)(.*?)(</div>)',
        lambda m: m.group(1) + lock_html_text_nodes(m.group(2)) + m.group(3),
        body,
        count=1,
        flags=re.S,
    )
    return page("关于", "", "about", site, body, body_class="page-about")


def briefing_page(dailies, site):
    """Optional one-beat reader for the latest day's already-published items."""
    day = None
    for d in dailies or []:
        if d.get("items"):
            day = d
            break
    if not day:
        body = (
            '<header class="hero read">'
            "<h1>今日简报</h1>"
            "</header>"
            '<div class="empty-state" role="status">'
            '<p class="empty-state-kicker">简报</p>'
            '<p class="empty-state-title">今天还没有已核进展</p>'
            '<p class="empty-state-body">有新的已核更新并进条目后，简报会从这里开始读。</p>'
            '<p class="empty-state-actions"><a href="index.html">返回首页</a></p>'
            "</div>"
        )
        return page("今日简报", "", "briefing", site, body, body_class="page-briefing")

    date = day.get("date") or ""
    items = day.get("items") or []
    beats = []
    # No cover beat: the bar already has the date, and a one-item day
    # should open on the actual update. Do not use the daily title
    # (those lines are often work notes such as 补建 or 补核).
    hint = "空格或点下半屏继续，点上半屏回到上一条。读完后会回到首页。"
    for i, it in enumerate(items, start=1):
        href = item_href(it, date, "")
        open_label = "打开该条目" if it.get("entry") else "查看备查位置"
        blurb = it.get("blurb") or ""
        blurb_html = f'<p class="briefing-blurb">{typographic_html(blurb)}</p>' if blurb else ""
        hint_html = f'<p class="briefing-hint">{typographic_html(hint)}</p>' if i == 1 else ""
        kicker = f"{i} / {len(items)}" if len(items) > 1 else "今日 1 条"
        current = " is-current" if i == 1 else ""
        beats.append(
            f'<section class="briefing-beat{current}" id="s{i}" data-beat="{i}">'
            f'<p class="kicker">{html.escape(kicker)}</p>'
            f'<h2 class="briefing-title">{typographic_html(it.get("headline") or "")}</h2>'
            f"{blurb_html}"
            f'<p class="briefing-open"><a href="{html.escape(href)}">{open_label}</a></p>'
            f"{hint_html}"
            "</section>"
        )
    end_i = len(items) + 1
    beats.append(
        f'<section class="briefing-beat is-end" id="s{end_i}" data-beat="{end_i}">'
        '<p class="kicker">今日简报</p>'
        '<h2 class="briefing-title">今天的已核进展已经读完</h2>'
        '<p class="briefing-blurb">可以回到首页，或打开完整的每日动态。</p>'
        '<p class="briefing-open"><a class="briefing-home" href="index.html">返回首页</a>'
        f'<a href="{html.escape("daily/" + date + ".html")}">当日全部条目</a></p>'
        "</section>"
    )
    overview_items = []
    for i, it in enumerate(items, start=1):
        overview_items.append(
            f'<li><a href="#s{i}"><span class="ov-num">{i}</span> {typographic_html(it.get("headline") or "")}</a></li>'
        )
    overview_items.append(f'<li><a href="#s{end_i}">返回首页</a></li>')
    body = (
        '<header class="briefing-bar">'
        f'<p class="briefing-bar-title">今日简报 · {html.escape(date)}</p>'
        '<p class="section-links">'
        '<a href="index.html">返回首页</a>'
        '<button type="button" class="briefing-overview-btn" data-briefing-overview hidden aria-expanded="false" aria-controls="briefing-ov-panel">总览</button>'
        "</p></header>"
        '<p class="briefing-noscript">没有脚本时，下面按原顺序列出当天已核进展，也可以直接<a href="index.html">返回首页</a>。</p>'
        f'<div class="briefing-deck" data-briefing data-home="index.html" data-count="{len(beats)}">'
        f'<p class="briefing-live" data-briefing-status aria-live="polite">1 / {len(beats)}</p>'
        f"{''.join(beats)}"
        "</div>"
        '<div class="briefing-overview" data-briefing-panel hidden>'
        '<div class="briefing-overview-panel" id="briefing-ov-panel">'
        '<div class="section-h"><h2 id="briefing-ov">全部页</h2>'
        '<button type="button" data-briefing-overview-close>关闭</button></div>'
        f'<ol class="briefing-ov-list">{"".join(overview_items)}</ol>'
        "</div></div>"
    )
    return page("今日简报", "", "briefing", site, body, body_class="page-briefing")


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def rss(dailies, entries_by_slug, site):
    items = []
    for d in dailies:
        for it in d.get("items", []):
            href = item_href(it, d["date"], "")
            link = href if href.startswith("http") else f"{site['base_url']}/{href}"
            title = it.get("headline") or ""
            desc = html.escape(it.get("blurb") or "")
            items.append(
                f"""<item>
  <title>{html.escape(title)}</title>
  <link>{html.escape(link)}</link>
  <guid>{html.escape(link + '#' + d['date'])}</guid>
  <pubDate>{d['date']}</pubDate>
  <description>{desc}</description>
</item>"""
            )
        if len(items) >= 40:
            break
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
<channel>
  <title>{html.escape(site['title'])}</title>
  <link>{html.escape(site['base_url'])}/</link>
  <description>{html.escape(site.get("description") or site.get("tagline") or "")}</description>
  <language>zh-cn</language>
  <lastBuildDate>{html.escape(site['generated'])} +0800</lastBuildDate>
  {''.join(items)}
</channel>
</rss>
"""


def favicon():
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">
  <rect width="40" height="40" rx="8" fill="#0c5849"/>
  <circle cx="16" cy="20" r="9" fill="none" stroke="#f4efe6" stroke-width="2.2"/>
  <circle cx="24" cy="20" r="9" fill="none" stroke="#f4efe6" stroke-width="2.2"/>
</svg>
"""


def main():
    site = site_meta()
    entries = load_entries()
    dailies = load_dailies()
    layout = load_layout()
    warn_layout(layout, entries)
    by_slug = {e["slug"]: e for e in entries}

    write(OUT / "search-index.json", json.dumps(build_search_index(entries, layout), ensure_ascii=False, indent=2) + "\n")
    write(OUT / "index.html", home(entries, dailies, site, layout))
    write(OUT / "briefing.html", briefing_page(dailies, site))
    write(OUT / "pipeline.html", pipeline_page(entries, site, layout))
    write(OUT / "about.html", about_page(site))
    write(OUT / "entries" / "index.html", entries_index(entries, site, layout))
    for e in entries:
        write(OUT / "entries" / f"{e['slug']}.html", render_entry(e, site, layout, entries))
    write(OUT / "daily" / "index.html", daily_index(dailies, site))
    for d in dailies:
        write(OUT / "daily" / f"{d['date']}.html", daily_page(d, by_slug, site, layout, dailies=dailies))
    write(OUT / "feed.xml", rss(dailies, by_slug, site))
    write(OUT / "favicon.svg", favicon())
    write(
        OUT / "robots.txt",
        f"User-agent: *\nAllow: /\nSitemap: {site['base_url']}/sitemap.xml\n",
    )
    urls = ["/", "/briefing.html", "/pipeline.html", "/about.html", "/entries/", "/diseases/", "/diseases/lung.html", "/diseases/gastric.html", "/diseases/lupus.html", "/daily/", "/feed.xml"]
    urls += [f"/entries/{e['slug']}.html" for e in entries]
    urls += [f"/daily/{d['date']}.html" for d in dailies]
    sm = ["<?xml version='1.0' encoding='UTF-8'?>", '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"<url><loc>{html.escape(site['base_url'] + u)}</loc></url>")
    sm.append("</urlset>")
    write(OUT / "sitemap.xml", "\n".join(sm) + "\n")

    disease_n = polish_static_hub_pages()
    print(f"built {len(entries)} entries, {len(dailies)} daily pages, polished {disease_n} disease pages")


if __name__ == "__main__":
    main()
