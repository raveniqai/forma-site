#!/usr/bin/env python3
"""Render the Forma 360 site into docs/.  Python standard library only, deterministic.

    python3 build.py

Inputs : site.config.json (every owner-specific value), templates/*.html, content/*.md, assets/*, static/*
Output : docs/   (committed, because GitHub Pages serves it)
"""
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "docs"
CFG = json.loads((ROOT / "site.config.json").read_text(encoding="utf-8"))
TOKEN = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
I18N = ROOT / "i18n"
LANGS = CFG.get("languages", [])                      # [{"code": "es", "name": "Espa\u00f1ol", "dir": "ltr"}, ...]; English is the source at the site root
CUR = {"code": "en", "dir": "ltr", "prefix": "", "ui": {}}
UI = {}


def load_ui() -> None:
    """i18n/<code>/ui.json for every language; a language must carry exactly the English keys (a missing string is a build error)."""
    UI["en"] = json.loads((I18N / "en" / "ui.json").read_text(encoding="utf-8"))
    for lg in LANGS:
        f = I18N / lg["code"] / "ui.json"
        if not f.exists():
            sys.exit(f"build error: {f.relative_to(ROOT)} is missing")
        UI[lg["code"]] = json.loads(f.read_text(encoding="utf-8"))
        gap = set(UI["en"]) ^ set(UI[lg["code"]])
        if gap:
            sys.exit(f"build error: {lg['code']}/ui.json differs from English in keys: {sorted(gap)}")


def t(key: str, **kw) -> str:
    """A UI string in the current language; {name} slots are filled from kw (plain replace, so literal braces are safe)."""
    v = UI[CUR["code"]][key]
    for k, x in kw.items():
        v = v.replace("{" + k + "}", str(x))
    return v


def fill(text: str, extra: dict | None = None, where: str = "") -> str:
    """Replace {{key}} with config values. An unknown key is a build error, never silent."""
    values = {k: v for k, v in CFG.items() if isinstance(v, (str, int))}
    values.update(extra or {})

    def sub(m):
        key = m.group(1)
        if key not in values:
            sys.exit(f"build error: unknown placeholder {{{{{key}}}}} in {where}")
        return str(values[key])

    return TOKEN.sub(sub, text)


# ---------- tiny markdown (headings, lists, steps, tips, tables, images, code, paragraphs, bold, italic, links) ----------
def inline(s: str, root: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)

    def link(m):
        text, url = m.group(1), m.group(2)
        if url.startswith("/"):
            url = root + url.lstrip("/")
        return f'<a href="{url}">{text}</a>'

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def markdown(src: str, root: str, img_root: str = "") -> tuple[str, str]:
    """Return (title from the first # heading, body html)."""
    title, out = "", []
    para, items, ordered, quote, table, code = [], [], [], [], [], None

    def flush():
        nonlocal para, items, ordered, quote, table
        if para:
            out.append("<p>" + inline(" ".join(para), root) + "</p>")
            para = []
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i, root)}</li>" for i in items) + "</ul>")
            items = []
        if ordered:
            out.append('<ol class="steps">' + "".join(f"<li>{inline(i, root)}</li>" for i in ordered) + "</ol>")
            ordered = []
        if quote:
            text = " ".join(quote)
            kind = "note"
            m = re.match(r"\*\*(Tip|Note|Careful|Example|Limit)[:.]?\*\*", text)
            if m:
                kind = m.group(1).lower()
            out.append(f'<aside class="callout {kind}"><p>{inline(text, root)}</p></aside>')
            quote = []
        if table:
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in table if not re.match(r"^\s*\|?\s*:?-{2,}", r)]
            head, body = rows[0], rows[1:]
            out.append('<div class="table"><table><thead><tr>' + "".join(f"<th>{inline(c, root)}</th>" for c in head) + "</tr></thead><tbody>"
                       + "".join("<tr>" + "".join(f"<td>{inline(c, root)}</td>" for c in r) + "</tr>" for r in body) + "</tbody></table></div>")
            table = []

    for line in src.splitlines():
        line = line.rstrip()
        if code is not None:
            if line.startswith("```"):
                out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
                code = None
            else:
                code.append(line)
            continue
        if line.startswith("```"):
            flush()
            code = []
        elif not line:
            flush()
        elif line.startswith("<!--"):
            flush()
            out.append(line)  # TODO-OWNER comments stay visible in the page source on purpose
        elif line.startswith("# "):
            flush()
            title = line[2:].strip()
        elif line.startswith("## "):
            flush()
            h = line[3:].strip()
            out.append(f'<h2 id="{slug(h)}">{inline(h, root)}</h2>')
        elif line.startswith("### "):
            flush()
            h = line[4:].strip()
            out.append(f'<h3 id="{slug(h)}">{inline(h, root)}</h3>')
        elif re.match(r"^!\[[^\]]*\]\([^)]+\)$", line):
            flush()
            m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", line)
            alt, src_ = m.group(1), m.group(2)
            out.append(f'<figure><img src="{img_root}{src_}" alt="{html.escape(alt, quote=True)}" loading="lazy"><figcaption>{inline(alt, root)}</figcaption></figure>')
        elif line.startswith("|"):
            if para or items or ordered or quote:
                flush()
            table.append(line)
        elif line.startswith("> "):
            if para or items or ordered or table:
                flush()
            quote.append(line[2:].strip())
        elif re.match(r"^\d+\. ", line):
            if para or items or quote or table:
                flush()
            ordered.append(re.sub(r"^\d+\. ", "", line).strip())
        elif line.startswith("- "):
            if para or ordered or quote or table:
                flush()
            items.append(line[2:].strip())
        else:
            if items or ordered or quote or table:
                flush()
            para.append(line.strip())
    flush()
    return title, "\n".join(out)


# ---------- pages ----------
def site_root(root: str) -> str:
    """Relative path to the site root (assets, English legal pages) from a page whose language root is `root`."""
    return root + "../" if CUR["prefix"] else root


def render(page_path: str, title: str, description: str, body: str, root: str, current: str = "", wide: bool = False, alt: bool = True) -> None:
    base = (ROOT / "templates" / "base.html").read_text(encoding="utf-8")
    site = site_root(root)
    nav = []
    for key, label, href in (("tutorials", t("nav_tutorials"), "tutorials/"), ("guide", t("nav_guide"), "guide/"), ("support", t("nav_support"), "support/"), ("privacy", t("nav_privacy"), "privacy/"), ("terms", t("nav_terms"), "terms/")):
        cur = ' aria-current="page"' if key == current else ""
        base_ = site if key in ("privacy", "terms") else root
        nav.append(f'<a href="{base_}{href}"{cur}>{label}</a>')
    path_url = "" if page_path == "index.html" else page_path.replace("index.html", "")
    site_url = CFG["site_url"].rstrip("/")
    alternates = ""
    if alt and LANGS:
        codes = [("en", "")] + [(lg["code"], lg["code"] + "/") for lg in LANGS]
        alternates = "\n".join(f'<link rel="alternate" hreflang="{c}" href="{site_url}/{pre}{path_url}">' for c, pre in codes)
        alternates += f'\n<link rel="alternate" hreflang="x-default" href="{site_url}/{path_url}">'
    footer_links = (f'<a href="{root}tutorials/">{t("nav_tutorials")}</a> &middot; <a href="{root}guide/">{t("nav_guide")}</a> &middot; '
                    f'<a href="{site}privacy/">{t("nav_privacy")}</a> &middot; <a href="{site}terms/">{t("nav_terms")}</a> &middot; <a href="{root}support/">{t("nav_support")}</a>')
    switch = ""
    if alt and LANGS:
        names = [("en", "English", "")] + [(lg["code"], lg["name"], lg["code"] + "/") for lg in LANGS]
        switch = '<nav class="lang-switch" aria-label="Language">' + "".join(
            f'<a href="{site}{pre}{path_url}" hreflang="{c}" lang="{c}"' + (' aria-current="true"' if c == CUR["code"] else "") + f'>{html.escape(n)}</a>' for c, n, pre in names) + "</nav>"
    legal_note = f'\n    <p class="small">{html.escape(t("legal_english_note"))}</p>' if CUR["prefix"] else ""
    page = fill(
        base,
        {
            "title": html.escape(title),
            "description": html.escape(description, quote=True),
            "content": body,
            "root": root,
            "site": site,
            "lang": CUR["code"],
            "dir": CUR["dir"],
            "alternates": alternates,
            "skip": t("skip"),
            "footer_disclaimer": t("footer_disclaimer"),
            "footer_links": footer_links,
            "legal_note": legal_note,
            "lang_switch": switch,
            "nav": "\n".join(nav),
            "canonical": site_url + "/" + CUR["prefix"] + path_url,
            "year_note": "",
            "main_class": "wrap wide" if wide else "wrap",
        },
        where="base.html",
    )
    if CUR["prefix"] and alt:   # a translated page says so, once, at the top
        notice = html.escape(t("mt_notice", email="@@EMAIL@@")).replace("@@EMAIL@@", f'<span class="email">{CFG["support_email"]}</span>')
        page = re.sub(r'(<main id="main"[^>]*>)', lambda m: m.group(1) + f'\n<p class="mt-notice small" role="note">{notice}</p>', page, count=1)
    dest = OUT / CUR["prefix"] / page_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Internal owner notes live in the SOURCE (templates/content) and README, never in the published HTML.
    page = re.sub(r"[ \t]*<!--(?:(?!-->).)*?TODO-OWNER(?:(?!-->).)*?-->[ \t]*\n?", "", page, flags=re.S)
    dest.write_text(page, encoding="utf-8")


def fragment(name: str, root: str) -> str:
    extra = {"root": root, "site": site_root(root)}
    if CFG.get("app_store_url"):
        extra["store"] = f'<a class="button" href="{html.escape(CFG["app_store_url"])}">{html.escape(t("view_store"))}</a>'
    else:
        extra["store"] = f'<p class="soon"><strong>{html.escape(t("coming_soon"))}</strong></p>'
    src = ROOT / "templates" / name if CUR["code"] == "en" else I18N / CUR["code"] / "templates" / name
    if not src.exists():
        sys.exit(f"build error: {src.relative_to(ROOT)} is missing")
    return fill(src.read_text(encoding="utf-8"), extra, where=str(src.relative_to(ROOT)))


def legal(md_name: str, root: str) -> tuple[str, str]:
    raw = fill((ROOT / "content" / md_name).read_text(encoding="utf-8"), where=md_name)
    visible = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    left = re.findall(r"\[[^\]]+\](?!\()", visible)
    if left:
        sys.exit(f"build error: unreplaced [bracket] placeholder(s) in {md_name}: {left}")
    title, body = markdown(raw, root)
    return title, body


# ---------- guide ----------
GUIDE = ROOT / "content" / "guide"
SEARCH_JS = r"""(function () {
  var menu = document.querySelector('.guide-menu');
  if (menu && window.matchMedia('(max-width: 52rem)').matches) menu.removeAttribute('open');
  var box = document.getElementById('guide-search'), out = document.getElementById('guide-results');
  if (!box || !out) return;
  var index = null;
  function load(cb) {
    if (index) return cb();
    fetch(box.dataset.index).then(function (r) { return r.json(); }).then(function (j) { index = j; cb(); });
  }
  function run() {
    var q = box.value.trim().toLowerCase();
    out.textContent = '';
    if (q.length < 2) return;
    var words = q.split(/\s+/);
    var hits = index.map(function (p) {
      var score = 0;
      words.forEach(function (w) {
        if (p.title.toLowerCase().indexOf(w) >= 0) score += 5;
        if (p.summary.toLowerCase().indexOf(w) >= 0) score += 2;
        if (p.text.indexOf(w) >= 0) score += 1; else score -= 100;
      });
      return { p: p, score: score };
    }).filter(function (h) { return h.score > 0; }).sort(function (a, b) { return b.score - a.score; }).slice(0, 12);
    if (!hits.length) { var li = document.createElement('li'); li.textContent = box.dataset.none || 'Nothing found. Try another word.'; out.appendChild(li); return; }
    hits.forEach(function (h) {
      var li = document.createElement('li'), a = document.createElement('a'), sm = document.createElement('span');
      a.href = box.dataset.root + h.p.url; a.textContent = h.p.title; sm.textContent = ' ' + h.p.summary; sm.className = 'small';
      li.appendChild(a); li.appendChild(sm); out.appendChild(li);
    });
  }
  box.addEventListener('input', function () { load(run); });
})();
"""


def front_matter(raw: str, where: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if not m:
        sys.exit(f"build error: {where} has no front matter")
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    for need in ("title", "summary", "order"):
        if need not in meta:
            sys.exit(f"build error: {where} front matter lacks '{need}'")
    return meta, m.group(2)


def build_guide() -> list[str]:
    """Render content/guide into docs/guide. Returns the URLs for the sitemap."""
    if not GUIDE.exists():
        return []
    gdir = GUIDE if CUR["code"] == "en" else I18N / CUR["code"] / "guide"
    if not (gdir / "sections.json").exists():
        sys.exit(f"build error: {(gdir / 'sections.json').relative_to(ROOT)} is missing")
    sections = json.loads((gdir / "sections.json").read_text(encoding="utf-8"))
    pages = []
    for sec in sections:
        d = gdir / sec["id"]
        if not d.exists():
            continue
        items = []
        for f in sorted(d.glob("*.md")):
            if CUR["code"] != "en" and not (GUIDE / sec["id"] / f.name).exists():
                sys.exit(f"build error: {f.relative_to(ROOT)} has no English original")
            raw = fill(f.read_text(encoding="utf-8"), where=str(f.relative_to(ROOT)))
            meta, body = front_matter(raw, str(f.relative_to(ROOT)))
            left = re.findall(r"\[VERIFY[^\]]*\]|TODO|\[bracket\]", body)
            if left:
                sys.exit(f"build error: unresolved marker(s) {left} in {f.relative_to(ROOT)}")
            items.append((int(meta["order"]), f.stem, meta, body))
        items.sort(key=lambda x: (x[0], x[1]))
        for _, stem, meta, body in items:
            pages.append({"section": sec, "slug": stem, "meta": meta, "body": body, "url": f"guide/{sec['id']}/{stem}/"})
    if not pages:
        return []
    if CUR["code"] != "en":
        missing = [f"{sec['id']}/{f.name}" for sec in json.loads((GUIDE / "sections.json").read_text(encoding="utf-8"))
                   for f in sorted((GUIDE / sec["id"]).glob("*.md")) if not (gdir / sec["id"] / f.name).exists()]
        if missing:
            sys.exit(f"build error: {CUR['code']} guide lacks {len(missing)} page(s): {missing[:5]}")
    app = CFG["app_name"]
    root_for = lambda depth: "../" * depth

    def sidebar(current_url: str, root: str) -> str:
        out = [f'<details class="guide-menu" open><summary>{html.escape(t("guide_browse"))}</summary>', f'<div class="guide-nav" role="navigation" aria-label="{html.escape(t("nav_guide"))}">', f'<a class="guide-home" href="{root}guide/">{html.escape(t("guide_all_topics"))}</a>']
        for sec in sections:
            mine = [p for p in pages if p["section"]["id"] == sec["id"]]
            if not mine:
                continue
            open_ = " open" if any(p["url"] == current_url for p in mine) else ""
            out.append(f'<details{open_}><summary>{html.escape(sec["title"])}</summary><ul>')
            for p in mine:
                cur = ' aria-current="page"' if p["url"] == current_url else ""
                out.append(f'<li><a href="{root}{p["url"]}"{cur}>{html.escape(p["meta"]["title"])}</a></li>')
            out.append("</ul></details>")
        out.append("</div></details>")
        return "\n".join(out)

    index_rows = []
    for i, p in enumerate(pages):
        root = root_for(3)   # guide/<section>/<page>/index.html is three folders deep
        site = site_root(root)
        title, body_html = markdown(p["body"], root, img_root=site + "guide/img/")
        h2s = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body_html)
        toc = ""
        if len(h2s) > 2:
            toc = '<div class="on-page" role="navigation" aria-label="{html.escape(t("guide_on_this_page"))}"><strong>{html.escape(t("guide_on_this_page"))}</strong><ul>' + "".join(f'<li><a href="#{a}">{b}</a></li>' for a, b in h2s) + "</ul></div>"
        prev_ = pages[i - 1] if i > 0 else None
        next_ = pages[i + 1] if i + 1 < len(pages) else None
        pager = f'<div class="pager" role="navigation" aria-label="{html.escape(t("guide_prev_next"))}">'
        pager += f'<a rel="prev" href="{root}{prev_["url"]}">{"&rarr;" if CUR["dir"] == "rtl" else "&larr;"} {html.escape(prev_["meta"]["title"])}</a>' if prev_ else "<span></span>"
        pager += f'<a rel="next" href="{root}{next_["url"]}">{html.escape(next_["meta"]["title"])} {"&larr;" if CUR["dir"] == "rtl" else "&rarr;"}</a>' if next_ else "<span></span>"
        pager += "</div>"
        feedback = html.escape(t("guide_feedback", email="@@EMAIL@@")).replace("@@EMAIL@@", '<span class="email">' + CFG["support_email"] + '</span>')
        article = (f'<article class="prose guide-page"><p class="crumb"><a href="{root}guide/">{html.escape(t("guide_crumb"))}</a> &rsaquo; {html.escape(p["section"]["title"])}</p>'
                   f'<h1>{html.escape(p["meta"]["title"])}</h1><p class="lead-in">{inline(p["meta"]["summary"], root)}</p>{toc}{body_html}'
                   f'<p class="small">{feedback}</p>{pager}</article>')
        page_html = f'<div class="guide-layout">{sidebar(p["url"], root)}{article}</div><script src="{site}guide/search.js" defer></script>'
        render(p["url"] + "index.html", f"{p['meta']['title']} - {app} {t('guide_title_suffix')}", p["meta"]["summary"], page_html, root, "guide", wide=True)
        plain = re.sub(r"<[^>]+>", " ", body_html)
        plain = re.sub(r"\s+", " ", html.unescape(plain)).lower()
        index_rows.append({"title": p["meta"]["title"], "summary": p["meta"]["summary"], "url": p["url"], "text": plain})

    # the guide home
    root = "../"
    cards = []
    for sec in sections:
        mine = [p for p in pages if p["section"]["id"] == sec["id"]]
        if not mine:
            continue
        lis = "".join(f'<li><a href="{root}{p["url"]}">{html.escape(p["meta"]["title"])}</a><span class="small"> {inline(p["meta"]["summary"], root)}</span></li>' for p in mine)
        cards.append(f'<section class="card guide-card" id="{sec["id"]}"><h2>{html.escape(sec["title"])}</h2><p class="small">{html.escape(sec.get("blurb", ""))}</p><ul class="guide-list">{lis}</ul></section>')
    site = site_root(root)
    home = (f'<article class="prose"><h1>{html.escape(app)} {html.escape(t("guide_title_suffix"))}</h1><p class="lead-in">{t("guide_home_lead", short=html.escape(CFG["short_name"]), root=root)}</p>'
            f'<label class="search"><span>{html.escape(t("guide_search_label"))}</span><input id="guide-search" type="search" placeholder="{html.escape(t("guide_search_placeholder"), quote=True)}" autocomplete="off" data-index="{root}guide/search.json" data-root="{root}" data-none="{html.escape(t("guide_search_none"), quote=True)}"></label>'
            f'<ul id="guide-results" class="results" aria-live="polite"></ul>{"".join(cards)}</article><script src="{site}guide/search.js" defer></script>')
    render("guide/index.html", t("guide_home_title", app=app), t("guide_home_desc", app=app), home, root, "guide", wide=True)
    (OUT / CUR["prefix"] / "guide").mkdir(parents=True, exist_ok=True)
    (OUT / CUR["prefix"] / "guide" / "search.json").write_text(json.dumps(index_rows, ensure_ascii=False), encoding="utf-8")
    if CUR["code"] == "en":
        (OUT / "guide" / "search.js").write_text(SEARCH_JS, encoding="utf-8")
        if (GUIDE / "img").exists():
            shutil.copytree(GUIDE / "img", OUT / "guide" / "img")
    return [CUR["prefix"] + "guide/"] + [CUR["prefix"] + p["url"] for p in pages]


def build_language(code: str) -> list[str]:
    """Home, tutorials, support and the whole guide in one language. English also gets the legal pages and the 404."""
    lg = next((x for x in LANGS if x["code"] == code), {"code": "en", "dir": "ltr"})
    CUR.update(code=code, dir=lg.get("dir", "ltr"), prefix="" if code == "en" else code + "/")
    app = CFG["app_name"]
    render("index.html", t("home_title", app=app), t("home_desc", app=app), fragment("index.html", "./"), "./")
    render("tutorials/index.html", t("tutorials_title", app=app), t("tutorials_desc", app=app), fragment("tutorials.html", "../"), "../", "tutorials")
    render("support/index.html", t("support_title", app=app), t("support_desc", app=app), fragment("support.html", "../"), "../", "support")
    urls = [CUR["prefix"], CUR["prefix"] + "tutorials/", CUR["prefix"] + "support/"] + build_guide()
    if code == "en":
        for key, md in (("privacy", "privacy.md"), ("terms", "terms.md")):
            title, body = legal(md, "../")
            head = f'<h1>{html.escape(title)}</h1>'
            # the "Last updated" paragraph is the first <p>; give it a class for styling
            body = body.replace("<p>Last updated:", '<p class="updated">Last updated:', 1)
            desc = {"privacy": f"How {app} handles your data: no accounts, no analytics, data on your phone.",
                    "terms": f"The terms for using {app}, including the subscription and the medical disclaimer."}[key]
            render(f"{key}/index.html", f"{title} - {app}", desc, f'<article class="prose">\n{head}\n{body}\n</article>', "../", key, alt=False)
            urls.append(f"{key}/")
        render("404.html", t("notfound_title", app=app), t("notfound_desc"), fragment("404.html", "/"), "/", alt=False)
    return urls


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    load_ui()
    all_urls = build_language("en")
    for lg in LANGS:
        all_urls += build_language(lg["code"])
    CUR.update(code="en", dir="ltr", prefix="")

    # static files
    shutil.copy(ROOT / "static" / "style.css", OUT / "style.css")
    for name in ("favicon.ico", "favicon-32.png", "apple-touch-icon.png", "icon-192.png"):
        shutil.copy(ROOT / "assets" / name, OUT / name)
    host = CFG["site_url"].split("://", 1)[1].rstrip("/")
    (OUT / "CNAME").write_text(host + "\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    base = CFG["site_url"].rstrip("/")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    urls = all_urls
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{base}/{u}</loc><lastmod>{CFG['effective_date']}</lastmod></url>\n" for u in urls)
        + "</urlset>\n", encoding="utf-8")

    # loud warnings
    n = 0
    for f in sorted(OUT.rglob("*.html")):
        n += len(re.findall(r"TODO-OWNER", f.read_text(encoding="utf-8")))
    if not CFG.get("support_email_confirmed"):
        print("WARNING: support email is not confirmed (site.config.json: support_email_confirmed=false).")
    if not CFG.get("app_store_url"):
        print("NOTE: no App Store URL yet; the home page says 'Coming to the App Store' and shows no link.")
    print(f"built {sum(1 for _ in OUT.rglob('*') if _.is_file())} files into {OUT.name}/ ; {n} TODO-OWNER marker(s) left in the published HTML (should be 0)")


if __name__ == "__main__":
    main()
