"""Génère le site (site/index.html, site/a-propos.html) à partir de data/ et du dossier theme/."""
import json
import re
import shutil
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

import topics

ROOT = Path(__file__).parent
DATA = ROOT / "data"
SITE = ROOT / "site"
THEME = ROOT / "theme"
SITE_NAME = "Le Fil IA"
AUTHOR = "Paul"
REPO = "https://github.com/pit1018/le-fil-ia"
# Avant le lancement public (réponse du LBD / Jalon 1 du Pro-Act), les moteurs de recherche n'indexent pas le site.
LAUNCHED = False
# Page d'inscription à la newsletter (beehiiv) : le bloc d'inscription n'apparaît que si elle est remplie.
NEWSLETTER_URL = ""
# Mot du jour écrit à la main : 1re ligne = date (AAAA-MM-JJ), puis le texte. Lignes en « # » ignorées.
EDITO = ROOT / "edito.md"
CATEGORIES = ["Modèles", "Outils", "Recherche", "Business", "Régulation", "Société"]
BREF_VISIBLE = 8  # articles « en bref » montrés par jour avant « voir les autres »
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
SEARCH_ICON = ('<svg viewBox="0 0 16 16" fill="none" stroke-width="1.8" aria-hidden="true">'
               '<circle cx="7" cy="7" r="5"/><path d="m11 11 3.5 3.5" stroke-linecap="round"/></svg>')


def paris(dt: datetime) -> datetime:
    """Heure de Paris, même sans base de fuseaux (Windows sans tzdata)."""
    try:
        from zoneinfo import ZoneInfo
        return dt.astimezone(ZoneInfo("Europe/Paris"))
    except Exception:
        def last_sunday(month):
            d = datetime(dt.year, month, 31, 1, tzinfo=timezone.utc)
            return d - timedelta(days=(d.weekday() + 1) % 7)
        offset = 2 if last_sunday(3) <= dt < last_sunday(10) else 1
        return dt.astimezone(timezone(timedelta(hours=offset)))


def long_date(d) -> str:
    return f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"


def day_label(d, today) -> str:
    if d == today:
        return "Aujourd'hui"
    if d == today - timedelta(days=1):
        return "Hier"
    return long_date(d).capitalize()


def load():
    items = json.loads((DATA / "items.json").read_text(encoding="utf-8"))
    sums_path = DATA / "summaries.json"
    sums = json.loads(sums_path.read_text(encoding="utf-8")) if sums_path.exists() else {}
    out = []
    for it in items:
        s = sums.get(it["id"])
        if s and not s.get("pertinent", True):
            continue
        out.append({**it, "s": s, "dt": paris(datetime.fromisoformat(it["published"]))})
    return out


def link(url, text, title="") -> str:
    tip = f' title="{escape(title)}"' if title else ""
    return f'<a href="{escape(url)}" target="_blank" rel="noopener"{tip}>{escape(text)}</a>'


def search_text(group) -> str:
    parts = []
    for it in group:
        s = it["s"] or {}
        parts += [it["title"], it["source"], s.get("titre", ""), s.get("resume", "")]
    return escape(" ".join(parts).lower())


def when(dt, today) -> str:
    d = dt.date()
    if d == today:
        return f"{dt:%H:%M}"
    day = JOURS[d.weekday()].capitalize() if 1 < (today - d).days < 7 else day_label(d, today)
    return f"{day}, {dt:%H:%M}"


def meta(it, today=None) -> str:
    bits = [f"<b>{escape(it['source'])}</b>"]
    if it["s"]:
        bits.append(f"<span>{escape(it['s']['categorie'])}</span>")
    if today:
        bits.append(f"<span>{when(it['dt'], today)}</span>")
    return f'<p class="meta">{"".join(bits)}</p>'


def why(s, min_importance=4) -> str:
    if s["importance"] < min_importance or not s.get("pourquoi"):
        return ""
    return f'<p class="why"><strong>Pourquoi c\'est important.</strong> {escape(s["pourquoi"])}</p>'


def also(group) -> str:
    """« Aussi chez … » : les autres sources qui racontent la même affaire."""
    seen, links = {}, []
    order = list(dict.fromkeys(o["source"] for o in group[1:]))
    for o in sorted(group[1:], key=lambda o: order.index(o["source"])):
        seen[o["source"]] = seen.get(o["source"], 0) + 1
        label = o["source"] if seen[o["source"]] == 1 else f'{o["source"]} ({seen[o["source"]]})'
        links.append(link(o["url"], label, o["s"]["titre"] if o["s"] else o["title"]))
    return f'<p class="also">Aussi chez {", ".join(links)}</p>' if links else ""


def sujet_html(group, in_une=False) -> str:
    it, s, t = group[0], group[0]["s"], group[0]["dt"]
    cls = ["sujet", f"imp-{s['importance']}"] + ["noeud"] * (len(group) > 1) + ["in-une"] * in_une
    return (
        f'<li class="{" ".join(cls)}" data-cat="{escape(s["categorie"])}" data-ts="{t.timestamp():.0f}" '
        f'data-text="{search_text(group)}"><time datetime="{t.isoformat()}">{t:%H:%M}</time><div>{meta(it)}'
        f'<h3>{link(it["url"], s["titre"])}</h3><p class="sum">{escape(s["resume"])}</p>{why(s)}{also(group)}</div></li>'
    )


def bref_html(group) -> str:
    it, s, t = group[0], group[0]["s"], group[0]["dt"]
    vo = "" if s else '<span class="vo" title="Pas encore résumé : titre original">VO</span>'
    more = f" et {len(group) - 1} autre{'s' * (len(group) > 2)}" if len(group) > 1 else ""
    return (
        f'<li data-cat="{escape(s["categorie"] if s else "VO")}" data-ts="{t.timestamp():.0f}" '
        f'data-text="{search_text(group)}"><time datetime="{t.isoformat()}">{t:%H:%M}</time>'
        f'<div>{link(it["url"], s["titre"] if s else it["title"])}{vo}'
        f'<span class="src">{escape(it["source"])}{more}</span></div></li>'
    )


def bref_day_html(d, groups, today) -> str:
    rows = [bref_html(g) for g in groups]
    shown, rest = rows[:BREF_VISIBLE], rows[BREF_VISIBLE:]
    label = "Voir l'autre article" if len(rest) == 1 else f"Voir les {len(rest)} autres"
    more = f'<details><summary>{label}</summary><ul>{"".join(rest)}</ul></details>' if rest else ""
    return f'<div class="bref-day"><h3>{day_label(d, today)}</h3><ul>{"".join(shown)}</ul>{more}</div>'


def pick_lead(groups, now, sim, n=3):
    """Les sujets les plus importants des 48 dernières heures, puis les plus couverts, puis les plus récents."""
    recent = [g for g in groups if g[0]["s"] and g[0]["dt"] >= now - timedelta(hours=48)]
    recent.sort(key=lambda g: (g[0]["s"]["importance"], len(g), g[0]["dt"]), reverse=True)
    chosen = []
    for g in recent:
        if all(sim(g[0], c[0]) < topics.LEADER for c in chosen):
            chosen.append(g)
        if len(chosen) == n:
            break
    return chosen


def une_html(lead, today) -> str:
    if not lead:
        return ""
    first, s = lead[0][0], lead[0][0]["s"]
    out = [
        '<section class="une" aria-label="À la une"><article class="main"><p class="une-label">À la une</p>',
        meta(first, today), f'<h2>{link(first["url"], s["titre"])}</h2><p class="sum">{escape(s["resume"])}</p>',
        why(s, min_importance=1), also(lead[0]), '</article><div class="une-side">',
    ]
    for g in lead[1:]:
        it = g[0]
        out.append(f'<article>{meta(it, today)}<h3>{link(it["url"], it["s"]["titre"])}</h3>'
                   f'<p class="sum">{escape(it["s"]["resume"])}</p>{also(g)}</article>')
    out.append("</div></section>")
    return "".join(out)


def edito_html(today) -> str:
    if not EDITO.exists():
        return ""
    lines = [l for l in EDITO.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")]
    while lines and not lines[0].strip():
        lines.pop(0)
    try:
        d = date.fromisoformat(lines[0].strip())
    except (IndexError, ValueError):
        return ""
    paras = [p.strip() for p in "\n".join(lines[1:]).split("\n\n") if p.strip()]
    if not paras or not 0 <= (today - d).days <= 1:  # jamais de mot du jour périmé
        return ""
    body = "".join(f"<p>{escape(' '.join(p.split()))}</p>" for p in paras)
    return (f'<aside class="mot" aria-label="Le mot du jour"><h2>Le mot du jour</h2>{body}'
            f'<p class="sign">{escape(AUTHOR)}, {day_label(d, today).lower()}</p></aside>')


def lettre_html() -> str:
    if not NEWSLETTER_URL:
        return ""
    return ('<section class="lettre"><h2>La lettre du matin</h2><p>L\'essentiel de l\'IA en cinq points, '
            f'chaque matin à 7 h. Gratuit.</p><a href="{escape(NEWSLETTER_URL)}">S\'inscrire</a></section>')


def by_day(groups):
    days = {}
    for g in sorted(groups, key=lambda g: g[0]["dt"], reverse=True):
        days.setdefault(g[0]["dt"].date(), []).append(g)
    return days


# Typographie française : « : ; ! ? » restent collés à leur mot et ne tombent jamais seuls en début de ligne.
FR_SPACES = re.compile(r" (?=[:;!?»])|(?<=«) ")


def render(base, now, n_sources, title, description, nav, body) -> str:
    return FR_SPACES.sub("&nbsp;", base.format(
        robots="" if LAUNCHED else '<meta name="robots" content="noindex, nofollow">\n',
        title=escape(title), description=escape(description), version=f"{now:%Y%m%d%H%M}", nav=nav,
        updated_ts=f"{now.timestamp():.0f}", updated_iso=now.isoformat(), updated=f"{now:%H:%M}",
        body=body, n_sources=n_sources, author=escape(AUTHOR),
    ))


def build() -> Path:
    items = load()
    now = paris(datetime.now(timezone.utc))
    today = now.date()
    sim = topics.Similarity(items)
    groups = topics.group(items, sim)
    lead = pick_lead(groups, now, sim)
    lead_ids = {g[0]["id"] for g in lead}
    fil = [g for g in groups if g[0]["s"] and (g[0]["s"]["importance"] >= 3 or g[0]["id"] in lead_ids)]
    bref = [g for g in groups if g not in fil]

    days = "".join(
        f'<section class="day"><h2 class="day-h">{day_label(d, today)}'
        f'{f"<span>{long_date(d)}</span>" if d >= today - timedelta(days=1) else ""}</h2><ol class="thread">'
        + "".join(sujet_html(g, g[0]["id"] in lead_ids) for g in gs) + "</ol></section>"
        for d, gs in by_day(fil).items()
    )
    brefs = "".join(bref_day_html(d, gs, today) for d, gs in by_day(bref).items())
    present = {g[0]["s"]["categorie"] for g in fil + bref if g[0]["s"]}
    buttons = ['<button type="button" data-filter="all" aria-pressed="true">Tout</button>'] + [
        f'<button type="button" data-filter="{c}" aria-pressed="false">{c}</button>' for c in CATEGORIES if c in present
    ]
    nav = (f'<nav class="cats" aria-label="Thèmes">{"".join(buttons)}</nav><label class="search">'
           f'<span class="sr">Rechercher</span>{SEARCH_ICON}<input type="search" placeholder="Rechercher" autocomplete="off"></label>')
    body = (
        f'<div class="wrap"><section class="today"><p class="date"><strong>{long_date(today).capitalize()}</strong>, '
        f"l'actualité de l'IA expliquée en français</p>{edito_html(today)}{une_html(lead, today)}</section>"
        f'<div class="cols"><div class="fil">{days}<p class="empty" hidden>Aucun sujet ne correspond.</p></div>'
        f'<aside class="bref" aria-label="En bref">{lettre_html()}<h2>En bref</h2>'
        f'<p class="intro">Le reste de l\'actu, en une ligne.</p>{brefs}</aside></div></div>'
    )

    sources = sorted({i["source"] for i in items})
    base = (THEME / "base.html").read_text(encoding="utf-8")
    SITE.mkdir(exist_ok=True)
    out = SITE / "index.html"
    out.write_text(render(base, now, len(sources), f"{SITE_NAME} : l'actualité de l'IA, expliquée en français",
                          "L'actualité de l'intelligence artificielle, suivie en continu et expliquée en français.",
                          nav, body), encoding="utf-8")
    about = (THEME / "a-propos.html").read_text(encoding="utf-8").format(
        n_sources=len(sources), author=escape(AUTHOR), repo=REPO,
        sources="".join(f"<li>{escape(s)}</li>" for s in sources))
    (SITE / "a-propos.html").write_text(render(
        base, now, len(sources), f"Qui fait le Fil · {SITE_NAME}", "Comment Le Fil IA est fait, et par qui.",
        '<a class="back" href="./">Retour au fil</a>', about), encoding="utf-8")
    for name in ("style.css", "app.js"):
        shutil.copy2(THEME / name, SITE / name)
    shutil.copytree(THEME / "fonts", SITE / "fonts", dirs_exist_ok=True)
    print(f"Site : {out} ({len(items)} articles, {len(groups)} sujets : {len(fil)} dans le fil, "
          f"{len(bref)} en bref, {len(lead)} à la une)")
    return out


if __name__ == "__main__":
    build()
