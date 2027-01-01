#!/usr/bin/env python3
"""Build one search-friendly page per item, an /items/ index and sitemap.xml.

Run from the repository root after combos.json, outdated.json or skins.json changes:

    python3 tools/build_item_pages.py

It reads combos.json, outdated.json, skins.json and assets/icons.json and writes:
    items/index.html            all items, grouped by type
    items/<slug>/index.html     one page per fruit, sword, gun and fighting style,
                                plus a forwarding page for each renamed or retired item
    sitemap.xml                 every page, for Google and Bing

Their shared styles live in items/items.css (edited by hand).
The pages are plain HTML (no JavaScript needed to read them), so search engines
can read every combo. Each page links back into the main finder for the full,
interactive view (likes, saves, guides).
"""
import collections
import datetime
import html
import json
import os
import re
import sys

SITE = "https://bloxfruitcombofinder.com/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CATS = ["fruit", "sword", "gun", "style"]
CAT_ONE = {"fruit": "Fruit", "sword": "Sword", "gun": "Gun", "style": "Fighting Style"}
CAT_MANY = {"fruit": "Fruits", "sword": "Swords", "gun": "Guns", "style": "Fighting Styles"}
CAT_KIND = {"fruit": "devil fruit", "sword": "sword", "gun": "gun", "style": "fighting style"}
MOVES = {"fruit": ["Z", "X", "C", "V", "F", "M1"], "sword": ["Z", "X", "M1"],
         "gun": ["Z", "X", "M1"], "style": ["Z", "X", "C", "M1"]}
ABILITY_KEY = {"Flash Step": "Q", "Air Jump": "␣", "Dash": "Q", "Race V3": "T", "Race V4": "Y", "Any Stun": "*"}
TOP_COMBOS = 12


def slug(n):
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", n.lower()))


def diff_word(d):
    if d is None:
        return "Unrated"
    for lim, w in ((1.5, "Very easy"), (2, "Easy"), (2.5, "Easy–Med"), (3, "Medium"),
                   (3.5, "Med–Hard"), (4, "Hard")):
        if d <= lim:
            return w
    return "Very hard"


def esc(s):
    return html.escape(str(s), quote=True)


def short(s, n):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def and_list(xs):
    xs = list(xs)
    if len(xs) <= 1:
        return "".join(xs)
    return ", ".join(xs[:-1]) + " and " + xs[-1]


# Night-mode script, same rules as the main page: dark 7 PM to 7 AM unless the
# visitor picked a theme with the Theme button (saved under the same key).
THEME_JS = """<script>(function(){var r=document.documentElement,m="auto";try{m=localStorage.getItem("bcf-theme")||"auto"}catch(e){}var h=new Date().getHours();r.setAttribute("data-theme",m==="auto"?(h>=19||h<7?"dark":"light"):m);})();</script>"""

# Counts up the big numbers once they scroll into view. Pages read fine without it.
COUNT_JS = """<script>(function(){if(matchMedia("(prefers-reduced-motion: reduce)").matches||!("IntersectionObserver" in window))return;var io=new IntersectionObserver(function(es){es.forEach(function(e){if(!e.isIntersecting)return;io.unobserve(e.target);var el=e.target,to=+el.dataset.to,t0=performance.now();function f(t){var p=Math.min(1,(t-t0)/900);el.textContent=Math.round(to*(1-Math.pow(1-p,3))).toLocaleString();if(p<1)requestAnimationFrame(f)}requestAnimationFrame(f)})});document.querySelectorAll("[data-to]").forEach(function(el){io.observe(el)})})();</script>"""


def head(title, desc, path, depth, extra_ld):
    up = "../" * depth
    url = SITE + path
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(url)}">
<meta name="theme-color" content="#0a1520">
{THEME_JS}
<link rel="icon" href="{up}favicon.ico" sizes="48x48">
<link rel="icon" type="image/png" sizes="96x96" href="{up}icons/icon-96.png">
<link rel="icon" type="image/svg+xml" href="{up}favicon.svg">
<link rel="apple-touch-icon" sizes="180x180" href="{up}icons/apple-touch-icon.png">
<meta property="og:site_name" content="Blox Combo Finder">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{SITE}icons/og-image.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps(extra_ld, ensure_ascii=False)}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bungee&family=Chakra+Petch:wght@500;600;700&family=IBM+Plex+Sans:wght@400;500;600&family=JetBrains+Mono:wght@500;700&display=swap">
<link rel="stylesheet" href="{up}items/items.css">
</head>
<body>
<header class="top"><div class="wrap top-in">
  <a class="brand" href="{up}"><img src="{up}favicon.svg" alt="" width="34" height="34"><span><b>Blox Combo Finder</b><small>Blox Fruits PvP combos</small></span></a>
  <nav><a href="{up}#finder">Finder</a><a href="{up}items/">All items</a><button class="theme" type="button" aria-label="Switch light or dark" onclick="(function(){{var r=document.documentElement,t=r.getAttribute('data-theme')==='dark'?'light':'dark';r.setAttribute('data-theme',t);try{{localStorage.setItem('bcf-theme',t)}}catch(e){{}}}})()">◐</button></nav>
</div></header>
<main class="wrap">
"""


def foot(depth):
    up = "../" * depth
    return f"""</main>
<footer><div class="wrap foot">
  <p><b>Blox Combo Finder</b> · <a href="{up}">Combo finder</a> · <a href="{up}items/">All items</a> · <a href="{up}#builder">Combo builder</a></p>
  <p>Combo write-ups and item artwork come from Blox Fruits Wiki contributors (CC BY-SA). Combo authors are credited where they signed their work. Unofficial fan project, not affiliated with the game's developers or Roblox.</p>
</div></footer>
{COUNT_JS}
</body>
</html>
"""


class Site:
    def __init__(self):
        with open(os.path.join(ROOT, "combos.json"), encoding="utf-8") as f:
            d = json.load(f)
        with open(os.path.join(ROOT, "assets", "icons.json"), encoding="utf-8") as f:
            self.icons = json.load(f)
        # Skins (looks only) and forms/mutations (own moves, own page) of each fruit.
        self.skins, self.forms, self.form_kind = {}, {}, {}
        self.update = {"name": "", "items": []}  # what the latest game update changed
        path = os.path.join(ROOT, "skins.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                k = json.load(f)
            self.skins, self.forms, self.form_kind = k["skins"], k["forms"], k["kind"]
            self.update = k.get("update") or self.update
        self.catalog = d["catalog"]
        # Old name -> current item. Their addresses forward to the current page.
        self.retired = d.get("retired", {})
        self.moved = {**d.get("renamed", {}), **self.retired}
        # Combos with a fruit that was replaced stay in the data for saved lists only.
        d["combos"] = [c for c in d["combos"] if not any(i in self.retired for i in c["u"])]
        # Combos written before an item in them was reworked are left out (see outdated.json).
        self.old = collections.Counter()
        self.old_why = collections.defaultdict(collections.Counter)
        old = {}
        path = os.path.join(ROOT, "outdated.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                o = json.load(f)
            old = {k: [o["reasons"][i] for i in v] for k, v in o["old"].items()}
        for c in d["combos"]:
            if c["id"] in old:
                self.old.update(c["u"])
                for w in old[c["id"]]:
                    for i in c["u"]:
                        if w.startswith(i + " was "):
                            self.old_why[i][w] += 1
        self.combos = [c for c in d["combos"] if c["id"] not in old]
        self.cat = {n: c for c in CATS for n in self.catalog[c]}
        self.count = collections.Counter(i for c in self.combos for i in c["u"])
        self.move_use = collections.Counter()
        self.opens = collections.Counter()
        for c in self.combos:
            c["len"] = sum(1 for s in c["s"] if s["k"] != "OR")
            first = True
            for s in c["s"]:
                if s["k"] == "OR":
                    first = True
                    continue
                if s["i"] in self.cat:
                    self.move_use[(s["i"], s["k"])] += 1
                    if first:
                        self.opens[(s["i"], s["k"])] += 1
                        first = False

    def icon(self, n, cls, up):
        src = self.icons.get(n)
        c = self.cat.get(n, "ability")
        if src:
            return f'<img class="ico {cls}" src="{up}{esc(src)}" alt="{esc(n)}" loading="lazy" decoding="async">'
        letters = "".join(w[0] for w in re.split(r"[\s-]+", n) if w)[:2].upper()
        return f'<span class="ico {cls} mono" style="--c:var(--{c})" role="img" aria-label="{esc(n)}">{esc(letters)}</span>'

    def step(self, s, up):
        if s["k"] == "OR":
            return '<span class="or">or</span>'
        c = self.cat.get(s["i"], "ability")
        key = ABILITY_KEY.get(s["i"], "·") if c == "ability" else (s["k"] or "·")
        ico = "" if c == "ability" else self.icon(s["i"], "xs", up)
        hold = " hold" if s.get("h") == "hold" else ""
        return f'<span class="step c-{c}{hold}"><kbd>{esc(key)}</kbd>{ico}<span>{esc(s["i"])}</span></span>'

    def stat_line(self, c):
        """Same line as statLine() in index.html: the author's stats, or the kinds of moves used."""
        if c.get("sl"):
            return f'<p class="sub">Stats: <b>{esc(c["sl"])}</b></p>'
        kinds = {self.cat.get(s["i"]) for s in c["s"] if s["k"] != "OR"}
        u = [n for k, n in (("style", "Melee"), ("sword", "Sword"), ("gun", "Gun"), ("fruit", "Fruit")) if k in kinds]
        uses = ". Uses " + (", ".join(u[:-1]) + " and " + u[-1] if len(u) > 1 else u[0]) + " moves" if u else ""
        return f'<p class="sub">Author didn\'t give stats{uses}</p>'

    def combo_card(self, c, i, up):
        items = c["u"] or [c["a"]]
        title = " · ".join(items)
        claims = []
        if c.get("os"):
            claims.append("One-shot potential")
        if c.get("race"):
            claims.append("Race: " + ", ".join(c["race"]))
        if c.get("air"):
            claims.append("Air combo")
        tags = "".join(f'<span class="claim">{esc(x)}</span>' for x in claims)
        note = f'<p class="note">{esc(short(c["n"], 220))}</p>' if c.get("n") else ""
        by = f" · by {esc(c['by'])}" if c.get("by") else ""
        if c.get("web"):
            by += f' · <a href="{esc(c["web"][1])}" rel="noopener">found on {esc(c["web"][0])}</a>'
        d = c.get("d")
        lvl = "x" if d is None else ("e" if d <= 2 else "m" if d <= 3 else "h")
        steps = "".join(self.step(s, up) for s in c["s"])
        return f"""<article class="card" style="--i:{i}">
  <div class="card-head"><h3>{esc(title)}</h3><span class="diff d-{lvl}">{esc(diff_word(d))}</span></div>
  <p class="sub">{c['len']} inputs{by}</p>
  {self.stat_line(c)}
  <div class="steps" aria-label="Inputs in order">{steps}</div>
  {('<div class="claims">' + tags + '</div>') if tags else ''}
  {note}
</article>"""

    def skin_panel(self, n, up):
        """Links to other forms of a fruit, then a picture of every skin."""
        base = next((b for b, fs in self.forms.items() if n in fs), None)
        links = [base] + [f for f in self.forms[base] if f != n] if base else self.forms.get(n, [])
        skins = self.skins.get(n, [])
        out = ""
        if links:
            if base:
                out += (f"<h2>Original fruit</h2><p class=\"muted\">{esc(n)} is a {self.form_kind[n]} of {esc(base)} "
                        "with its own moves, so its combos are kept separate.</p>")
            else:
                out += '<h2>Other forms</h2><p class="muted">These have their own moves and their own combos.</p>'
            out += '<div class="skins">' + "".join(
                f'<a class="skin" href="../{slug(x)}/">{self.icon(x, "lg", up)}<span>{esc(x)}</span></a>'
                for x in links) + "</div>"
        if len(skins) > 1:
            out += (f"<h2>{esc(n)} skins</h2><p class=\"muted\">Skins change how {esc(n)} looks, not its moves, "
                    "so you don't need different combos.</p>")
            for g in dict.fromkeys(k.get("g", "") for k in skins):
                if g:
                    out += f"<h3>{esc(g)} {esc(n)}</h3>"
                out += '<div class="skins">' + "".join(
                    f'<div class="skin"><img src="{up}{esc(k["img"])}" alt="{esc((g + " " if g else "") + n + " " + k["n"])} skin" '
                    f'width="64" height="64" loading="lazy" decoding="async"><span>{esc(k["n"])}</span>'
                    + ('<b class="nw">New</b>' if k.get("new") else "") + "</div>"
                    for k in skins if k.get("g", "") == g) + "</div>"
        return f'<section class="panel skinbox">{out}</section>' if out else ""

    def item_page(self, n):
        cat = self.cat[n]
        s = slug(n)
        up = "../../"
        lst = [c for c in self.combos if n in c["u"]]
        rated = [c["d"] for c in lst if c.get("d") is not None]
        avg = sum(rated) / len(rated) if rated else None
        partners = collections.Counter(i for c in lst for i in c["u"] if i != n)
        top_p = [p for p, _ in partners.most_common(10)]
        one_shots = sum(1 for c in lst if c.get("os"))
        keys = [(k, self.move_use[(n, k)], self.opens[(n, k)]) for k in MOVES[cat] if self.move_use[(n, k)]]
        opens_total = sum(self.opens[(n, k)] for k in MOVES[cat])
        best, seen = [], set()
        for c in sorted(lst, key=lambda c: (c["d"] if c.get("d") is not None else 9, c["len"])):
            if c["t"] not in seen:  # the same combo is sometimes listed under two items
                seen.add(c["t"])
                best.append(c)
        # Easiest first, but make sure one-shot combos make the cut when they exist.
        easiest = best[:TOP_COMBOS]
        if one_shots and not any(c.get("os") for c in easiest):
            os_best = next(c for c in best if c.get("os"))
            easiest = easiest[:-1] + [os_best]
        kind = CAT_KIND[cat]
        n_c = len(lst)
        partner_txt = and_list(top_p[:3])

        title = f"{n} Combos – Blox Fruits PvP ({n_c:,} combos) | Blox Combo Finder" if n_c > 1 else \
            f"{n} Combos – Blox Fruits PvP | Blox Combo Finder"
        if n_c:
            desc = (f"{n_c:,} Blox Fruits PvP combo{'s' if n_c != 1 else ''} that use{'' if n_c != 1 else 's'} the {n} {kind}, "
                    f"with every input in order, difficulty and one-shot notes"
                    + (f". Pairs best with {partner_txt}." if partner_txt else "."))
        else:
            desc = f"Blox Fruits {n} {kind}: combos, partners and stats on Blox Combo Finder."

        if n_c:
            intro = (f"{esc(n)} is a {kind} in Blox Fruits. Players have written <b>{n_c:,}</b> PvP "
                     f"combo{'s' if n_c != 1 else ''} that use it")
            intro += f", most often next to {esc(partner_txt)}." if partner_txt else "."
            if keys:
                top_open = max(keys, key=lambda x: x[2])
                if top_open[2]:
                    intro += f" The most common opener is <b>{esc(n)} {esc(top_open[0])}</b>."
        else:
            intro = f"{esc(n)} is a {kind} in Blox Fruits. {'No up-to-date combos in the database use it yet.' if self.old[n] else 'Its combos are still being updated. None have been found online yet, so check back soon.'}"
        if self.old_why[n]:
            intro += (f" {esc(self.old_why[n].most_common(1)[0][0])} We hid {self.old[n]:,} older "
                      f"combo{'s' if self.old[n] != 1 else ''} that may not work now.")

        for x in self.update["items"]:
            if x["i"] == n:
                intro += f" <b>{esc(x['tag'])} in {esc(self.update['name'])}.</b> {esc(x['note'])}"

        stats = [
            (n_c, "Combos"),
            (opens_total, "Start a combo"),
            (one_shots, "One-shot claims"),
            (diff_word(avg) if avg is not None else "—", "Typical difficulty"),
        ]
        stat_html = "".join(
            (f'<div><b data-to="{v}">{v:,}</b><span>{l}</span></div>' if isinstance(v, int)
             else f'<div><b>{esc(v)}</b><span>{l}</span></div>') for v, l in stats)

        max_use = max((k[1] for k in keys), default=1)
        moves_html = "".join(
            f'<div class="keyrow"><kbd>{esc(k)}</kbd><span class="bar"><b style="--w:{round(100 * u / max_use)}%"></b></span>'
            f'<span class="num">{u:,}</span></div>' for k, u, _ in keys)
        partners_html = "".join(
            f'<a class="partner c-{self.cat[p]}" href="../{slug(p)}/">{self.icon(p, "md", up)}'
            f'<span>{esc(p)}<small>{partners[p]:,} combos together</small></span></a>' for p in top_p)
        cards = "".join(self.combo_card(c, i, up) for i, c in enumerate(easiest))

        same = self.catalog[cat]
        idx = same.index(n)
        neighbours = [same[(idx + d) % len(same)] for d in (-2, -1, 1, 2)]
        more_html = "".join(
            f'<a class="mini c-{cat}" href="../{slug(m)}/">{self.icon(m, "sm", up)}<span>{esc(m)}</span></a>'
            for m in neighbours)

        best_line = ""
        if easiest:
            e = easiest[0]
            seq = " → ".join(f"{x['i']} {x['k']}".strip() if x["k"] != "OR" else "or" for x in e["s"])
            best_line = (f"<h3>What is an easy {esc(n)} combo?</h3><p>{esc(seq)} "
                         f"({esc(diff_word(e.get('d'))).lower()}, {e['len']} inputs).</p>")
        faq = f"""<section class="panel faq">
  <h2>Quick answers</h2>
  {best_line}
  <h3>What goes well with {esc(n)}?</h3><p>{esc(and_list(top_p[:5])) + '.' if top_p else 'Nothing in the database yet.'}</p>
  <h3>How many {esc(n)} combos are there?</h3><p>{n_c:,} in the Blox Combo Finder database{f', and {one_shots:,} of them claim one-shot potential' if one_shots else ''}.</p>
</section>"""

        ld = {"@context": "https://schema.org", "@graph": [
            {"@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Blox Combo Finder", "item": SITE},
                {"@type": "ListItem", "position": 2, "name": "All items", "item": SITE + "items/"},
                {"@type": "ListItem", "position": 3, "name": f"{n} combos", "item": f"{SITE}items/{s}/"}]},
            {"@type": "WebPage", "name": title, "description": desc, "url": f"{SITE}items/{s}/",
             "isPartOf": {"@type": "WebSite", "name": "Blox Combo Finder", "url": SITE}}]}

        out = head(title, desc, f"items/{s}/", 2, ld)
        out += f"""<nav class="crumbs" aria-label="Breadcrumb"><a href="{up}">Home</a><span>›</span><a href="../">All items</a><span>›</span><a href="../#{cat}">{CAT_MANY[cat]}</a><span>›</span><span aria-current="page">{esc(n)}</span></nav>
<section class="hero c-{cat}">
  <div class="halo">{self.icon(n, "xl", up)}</div>
  <div class="hero-text">
    <span class="kind">{CAT_ONE[cat]}</span>
    <h1>{esc(n)} combos</h1>
    <p class="lede">{intro}</p>
    <div class="stats">{stat_html}</div>
    <div class="cta"><a class="btn primary" href="{up}#item-{s}">Open {esc(n)} in the finder</a><a class="btn" href="{up}#builder">Build your own combo</a></div>
  </div>
</section>
<div class="layout">
  <aside class="side">
    {('<section class="panel"><h2>Most-used moves</h2>' + moves_html + '</section>') if moves_html else ''}
    {('<section class="panel"><h2>Best partners</h2><div class="partners">' + partners_html + '</div></section>') if partners_html else ''}
    <section class="panel"><h2>More {CAT_MANY[cat].lower()}</h2><div class="minis">{more_html}</div><p><a href="../#{cat}">See all {len(same)} {CAT_MANY[cat].lower()} →</a></p></section>
  </aside>
  <div class="main-col">
    <h2 class="sec">{'Easiest ' + esc(n) + ' combos' if cards else 'Combos'}</h2>
    <div class="cards">{cards or '<p class="muted">Combos for ' + esc(n) + ' are still being updated. None have been found online yet, so check back soon. <a href="' + up + '#builder">Build your own</a>.</p>'}</div>
    {f'<p class="more"><a class="btn primary" href="{up}#item-{s}">See all {n_c:,} {esc(n)} combos</a></p>' if n_c > len(easiest) else ''}
    {self.skin_panel(n, up)}
    {faq}
  </div>
</div>
"""
        out += foot(2)
        return title, desc, out

    def index_page(self):
        up = "../"
        total = sum(len(self.catalog[c]) for c in CATS)
        title = "All Blox Fruits Items – Fruits, Swords, Guns & Fighting Styles | Blox Combo Finder"
        desc = (f"Every Blox Fruits fruit, sword, gun and fighting style ({total} items) with its PvP combos, "
                "best partners and most-used moves.")
        ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "description": desc,
              "url": SITE + "items/",
              "isPartOf": {"@type": "WebSite", "name": "Blox Combo Finder", "url": SITE}}
        out = head(title, desc, "items/", 1, ld)
        out += f"""<nav class="crumbs" aria-label="Breadcrumb"><a href="{up}">Home</a><span>›</span><span aria-current="page">All items</span></nav>
<section class="hero plain"><div class="hero-text"><span class="kind">The arsenal</span><h1>All {total} Blox Fruits items</h1>
<p class="lede">Pick a fruit, sword, gun or fighting style to see its easiest PvP combos, the items it pairs with best and the moves players use most.</p>
<div class="jump">{''.join(f'<a class="btn" href="#{c}">{CAT_MANY[c]} <small>{len(self.catalog[c])}</small></a>' for c in CATS)}</div></div></section>
"""
        for c in CATS:
            names = sorted(self.catalog[c], key=lambda n: (-self.count[n], n))
            tiles = "".join(
                f'<a class="tile c-{c}" href="{slug(n)}/" style="--i:{i % 12}">{self.icon(n, "lg", up)}'
                f'<b>{esc(n)}</b><small>{f"{self.count[n]:,} combos" if self.count[n] else "combos coming soon"}</small></a>' for i, n in enumerate(names))
            out += f'<section class="group" id="{c}"><h2 class="sec">{CAT_MANY[c]}</h2><div class="tiles">{tiles}</div></section>\n'
        out += foot(1)
        return out


def forward_page(old, new):
    """Send visitors and search engines from an old item's address to its replacement."""
    url = f"{SITE}items/{slug(new)}/"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{esc(old)} is now {esc(new)} | Blox Combo Finder</title>
<meta http-equiv="refresh" content="0; url=../{slug(new)}/">
<link rel="canonical" href="{esc(url)}">
</head>
<body><p>{esc(old)} is now {esc(new)}. <a href="../{slug(new)}/">See {esc(new)} combos</a></p></body>
</html>
"""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main():
    site = Site()
    today = datetime.date.today().isoformat()
    items_dir = os.path.join(ROOT, "items")
    names = [n for c in CATS for n in site.catalog[c]]
    keep = {slug(n) for n in names} | {slug(n) for n in site.moved}
    # Remove pages for items that left the catalog.
    if os.path.isdir(items_dir):
        for d in os.listdir(items_dir):
            p = os.path.join(items_dir, d, "index.html")
            if d not in keep and os.path.isfile(p):
                os.remove(p)
                os.rmdir(os.path.join(items_dir, d))
    for n in names:
        _, _, page = site.item_page(n)
        write(os.path.join(items_dir, slug(n), "index.html"), page)
    for old, new in site.moved.items():
        write(os.path.join(items_dir, slug(old), "index.html"), forward_page(old, new))
    write(os.path.join(items_dir, "index.html"), site.index_page())

    urls = [(SITE, "1.0"), (SITE + "items/", "0.8")] + [(f"{SITE}items/{slug(n)}/", "0.7") for n in names]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"  <url><loc>{u}</loc><lastmod>{today}</lastmod><priority>{p}</priority></url>" for u, p in urls]
    sm.append("</urlset>")
    write(os.path.join(ROOT, "sitemap.xml"), "\n".join(sm) + "\n")
    print(f"Wrote {len(names)} item pages, items/index.html and sitemap.xml ({len(urls)} addresses).")


if __name__ == "__main__":
    sys.exit(main())
