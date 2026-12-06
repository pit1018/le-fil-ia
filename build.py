"""Génère site/index.html à partir de data/items.json et data/summaries.json."""
import json
import re
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
SITE = ROOT / "site"
SITE_NAME = "Le Fil IA"
# Avant le lancement public (réponse du LBD / Jalon 1 du Pro-Act), les moteurs de recherche n'indexent pas le site.
LAUNCHED = False
CATEGORIES = ["Modèles", "Outils", "Recherche", "Business", "Régulation", "Société"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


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


def day_label(d, today) -> str:
    if d == today:
        return "Aujourd'hui"
    if d == today - timedelta(days=1):
        return "Hier"
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def load():
    items = json.loads((DATA / "items.json").read_text(encoding="utf-8"))
    sums_path = DATA / "summaries.json"
    sums = json.loads(sums_path.read_text(encoding="utf-8")) if sums_path.exists() else {}
    out = []
    for it in items:
        s = sums.get(it["id"])
        if s and not s.get("pertinent", True):
            continue
        dt = paris(datetime.fromisoformat(it["published"]))
        out.append({**it, "s": s, "dt": dt})
    return out


def bars(n: int) -> str:
    return "▮" * n + "▯" * (5 - n)


def search_text(it) -> str:
    s = it["s"] or {}
    return escape(" ".join([it["title"], it["source"], s.get("titre", ""), s.get("resume", "")]).lower())


def entry_html(it, i: int) -> str:
    s, url, t = it["s"], escape(it["url"]), it["dt"]
    time = f'<time class="t" datetime="{t.isoformat()}">{t:%H:%M}</time>'
    if not s:
        return (
            f'<article class="entry vo" data-cat="VO" data-ts="{t.timestamp():.0f}" '
            f'data-text="{search_text(it)}" style="--i:{min(i, 12)}">{time}'
            f'<div class="body"><div class="meta"><span class="src">{escape(it["source"])}</span>'
            f'<span class="tag-vo" title="Pas encore résumé : titre original">VO</span></div>'
            f'<h3><a href="{url}" target="_blank" rel="noopener">{escape(it["title"])}</a></h3></div></article>'
        )
    imp = s["importance"]
    return (
        f'<article class="entry imp-{imp}" data-cat="{escape(s["categorie"])}" data-ts="{t.timestamp():.0f}" '
        f'data-text="{search_text(it)}" style="--i:{min(i, 12)}">{time}'
        f'<div class="body"><div class="meta"><span class="src">{escape(it["source"])}</span>'
        f'<span class="cat">{escape(s["categorie"])}</span>'
        f'<span class="imp" title="Importance {imp}/5">{bars(imp)}</span></div>'
        f'<h3><a href="{url}" target="_blank" rel="noopener">{escape(s["titre"])}</a></h3>'
        f'<p class="sum">{escape(s["resume"])}</p>'
        f'<p class="why"><b>Pourquoi ça compte</b>{escape(s["pourquoi"])}</p></div></article>'
    )


# Mots trop courants pour distinguer un sujet d'un autre.
STOPWORDS = set("""dans avoir sont pour avec plus leur leurs cette ces mais elle elles ils être fait faire
selon entre aussi après avant sans sous vers dont comme tout tous toute toutes très peut doit encore déjà
deux trois disent assure assurent affirme affirment annonce annoncent veut veulent nouveau nouvelle
nouveaux nouvelles""".split())


def keywords(summary) -> set[str]:
    text = f'{summary["titre"]} {summary["resume"]}'.lower()
    return {w for w in re.findall(r"\w+", text) if len(w) > 3 and w not in STOPWORDS}


def pick_lead(items, now, n=3):
    """Les articles les plus importants des 48 dernières heures, un seul par sujet.

    Même sujet = au moins 20 % des mots-clés (titre + résumé) du plus court se retrouvent dans
    l'autre. Mesuré le 06/12 : 24 à 44 % entre deux articles sur la même affaire, moins de 15 %
    entre sujets différents."""
    recent = [i for i in items if i["s"] and i["dt"] >= now - timedelta(hours=48)]
    recent.sort(key=lambda i: (i["s"]["importance"], i["dt"]), reverse=True)
    chosen = []  # (article, mots-clés)
    for it in recent:
        kw = keywords(it["s"])
        if all(len(kw & ckw) < 0.2 * min(len(kw), len(ckw)) for _, ckw in chosen):
            chosen.append((it, kw))
        if len(chosen) == n:
            break
    return [it for it, _ in chosen]


def when(dt, today) -> str:
    return f"{dt:%H:%M}" if dt.date() == today else f"{day_label(dt.date(), today)} · {dt:%H:%M}"


def lead_html(stories, today) -> str:
    if not stories:
        return ""
    first, rest = stories[0], stories[1:]
    s = first["s"]
    parts = [
        '<section class="une" aria-label="À la une"><div class="une-label">À la une</div>',
        f'<article class="lead"><div class="meta"><span class="src">{escape(first["source"])}</span>'
        f'<span class="cat">{escape(s["categorie"])}</span><span>{when(first["dt"], today)}</span></div>'
        f'<h2><a href="{escape(first["url"])}" target="_blank" rel="noopener">{escape(s["titre"])}</a></h2>'
        f'<p class="sum">{escape(s["resume"])}</p>'
        f'<p class="why"><b>Pourquoi ça compte</b>{escape(s["pourquoi"])}</p></article>',
        '<div class="side">',
    ]
    for n, it in enumerate(rest, start=2):
        s = it["s"]
        parts.append(
            f'<article class="second"><span class="num">0{n}</span><div>'
            f'<div class="meta"><span class="src">{escape(it["source"])}</span>'
            f'<span class="cat">{escape(s["categorie"])}</span><span>{when(it["dt"], today)}</span></div>'
            f'<h3><a href="{escape(it["url"])}" target="_blank" rel="noopener">{escape(s["titre"])}</a></h3>'
            f'<p class="why">{escape(s["pourquoi"])}</p></div></article>'
        )
    parts.append("</div></section>")
    return "".join(parts)


def build() -> Path:
    items = load()
    now = paris(datetime.now(timezone.utc))
    today = now.date()

    lead = pick_lead(items, now)
    lead_ids = {i["id"] for i in lead}

    ticker = " ".join(
        f'<span>{escape(i["s"]["titre"] if i["s"] else i["title"])}</span>'
        for i in items[:14]
    )
    counts = {c: sum(1 for i in items if i["s"] and i["s"]["categorie"] == c) for c in CATEGORIES}
    vo_count = sum(1 for i in items if not i["s"])
    chips = [f'<button class="chip on" data-filter="all">Tout <i>{len(items)}</i></button>']
    chips += [f'<button class="chip" data-filter="{c}">{c} <i>{counts[c]}</i></button>' for c in CATEGORIES if counts[c]]
    if vo_count:
        chips.append(f'<button class="chip" data-filter="VO">Version originale <i>{vo_count}</i></button>')

    days, feed = {}, []
    for it in items:
        if it["id"] not in lead_ids:
            days.setdefault(it["dt"].date(), []).append(it)
    for d, group in days.items():
        rows = "".join(entry_html(it, n) for n, it in enumerate(group))
        feed.append(f'<section class="day"><h2 class="day-h">{day_label(d, today)}</h2>{rows}</section>')

    sources = sorted({i["source"] for i in items})
    dateline = f"{JOURS[now.weekday()]} {now.day} {MOIS[now.month - 1]} {now.year}".upper()
    html = TEMPLATE.format(
        site=SITE_NAME,
        robots="" if LAUNCHED else '<meta name="robots" content="noindex, nofollow">\n',
        css=CSS,
        js=JS,
        ticker=ticker,
        dateline=dateline,
        updated=f"{now:%H:%M}",
        n_items=len(items),
        n_sources=len(sources),
        lead=lead_html(lead, today),
        chips="".join(chips),
        feed="".join(feed),
        sources=" · ".join(escape(s) for s in sources),
    )
    SITE.mkdir(exist_ok=True)
    out = SITE / "index.html"
    out.write_text(html, encoding="utf-8")
    print(f"Site : {out} ({len(items)} articles, {len(lead)} à la une)")
    return out


TEMPLATE = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{robots}<title>{site} · L'actualité de l'IA en direct, expliquée en français</title>
<meta name="description" content="Les dernières avancées de l'intelligence artificielle, triées et résumées en français, mises à jour en continu.">
<meta property="og:title" content="{site}">
<meta property="og:description" content="L'actualité de l'IA en direct, expliquée en français.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Ccircle cx='8' cy='8' r='6' fill='%23e2401c'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400..800;1,6..72,400..700&family=Instrument+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{css}</style>
</head>
<body>
<div class="wire" aria-hidden="true"><span class="live"><b></b>En direct</span><div class="track"><div class="run">{ticker}{ticker}</div></div></div>
<header class="mast">
  <p class="dateline">{dateline} <span>·</span> Mis à jour à {updated} <span>·</span> {n_items} dépêches <span>·</span> {n_sources} sources</p>
  <h1>Le Fil <em>IA</em></h1>
  <p class="tagline">L'actualité de l'intelligence artificielle, triée et expliquée en français.</p>
</header>
<main>
{lead}
<nav class="filters" aria-label="Filtrer">
  <div class="chips">{chips}</div>
  <label class="search"><span>Rechercher</span><input type="search" placeholder="modèle, entreprise, sujet…" autocomplete="off"></label>
</nav>
<div class="feed">{feed}</div>
<p class="empty" hidden>Aucune dépêche ne correspond.</p>
</main>
<footer>
  <p><b>Comment c'est fait.</b> {site} lit en continu les blogs des laboratoires d'IA, la presse tech et les communautés de développeurs. Chaque article est résumé en français par une IA à partir de l'extrait publié par la source : cliquez sur un titre pour lire l'original.</p>
  <p class="srcs">Sources : {sources}</p>
</footer>
<script>{js}</script>
</body>
</html>
"""

CSS = """
:root{--paper:#f3efe6;--card:#fbf9f4;--ink:#16130f;--muted:#6f685a;--rule:#d8d0bf;--signal:#e2401c;
--serif:'Newsreader',Georgia,serif;--sans:'Instrument Sans',system-ui,sans-serif;--mono:'IBM Plex Mono',ui-monospace,monospace}
*{box-sizing:border-box}
[hidden]{display:none!important}
html{background:var(--paper)}
body{margin:0;color:var(--ink);font:16px/1.55 var(--sans);background:var(--paper);-webkit-font-smoothing:antialiased}
body::before{content:"";position:fixed;inset:0;pointer-events:none;z-index:50;opacity:.07;mix-blend-mode:multiply;
background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E")}
a{color:inherit;text-decoration:none}
a:hover{text-decoration:underline;text-decoration-color:var(--signal);text-decoration-thickness:2px;text-underline-offset:3px}

.wire{position:sticky;top:0;z-index:40;display:flex;align-items:center;height:34px;background:var(--ink);color:#f3efe6;
font:500 12px/1 var(--mono);letter-spacing:.02em;overflow:hidden}
.live{flex:none;display:flex;align-items:center;gap:8px;height:100%;padding:0 14px;background:var(--signal);
text-transform:uppercase;letter-spacing:.12em;font-weight:500}
.live b{width:7px;height:7px;border-radius:50%;background:#fff;animation:pulse 1.4s ease-in-out infinite}
.track{flex:1;overflow:hidden;mask-image:linear-gradient(90deg,transparent,#000 4%,#000 96%,transparent)}
.run{display:inline-flex;white-space:nowrap;animation:run 120s linear infinite}
.run span{padding:0 22px}
.run span::before{content:"■";color:var(--signal);margin-right:22px;font-size:8px;vertical-align:2px}
.wire:hover .run{animation-play-state:paused}
@keyframes run{to{transform:translateX(-50%)}}
@keyframes pulse{50%{opacity:.25}}

.mast{max-width:1120px;margin:0 auto;padding:44px 24px 26px;border-bottom:3px double var(--ink)}
.dateline{margin:0 0 18px;font:500 11.5px/1.4 var(--mono);letter-spacing:.14em;color:var(--muted)}
.dateline span{color:var(--signal);margin:0 6px}
h1{margin:0;font:800 clamp(64px,13vw,168px)/.82 var(--serif);font-variation-settings:'opsz' 72;letter-spacing:-.045em}
h1 em{font-style:italic;font-weight:500;color:var(--signal);letter-spacing:-.02em}
.tagline{margin:18px 0 0;max-width:34ch;font:italic 400 clamp(19px,2.2vw,24px)/1.3 var(--serif);color:#3a352d}

main{max-width:1120px;margin:0 auto;padding:0 24px}
.meta{display:flex;flex-wrap:wrap;gap:4px 14px;font:500 11px/1.4 var(--mono);text-transform:uppercase;letter-spacing:.1em;color:var(--muted)}
.meta .src{color:var(--ink)}
.meta .cat{color:var(--signal)}
.meta .imp{letter-spacing:0;color:#b9b09c}
.imp-4 .meta .imp,.imp-5 .meta .imp{color:var(--signal)}
.why{margin:10px 0 0;font-size:14.5px;color:#3a352d}
.why b{display:block;margin-bottom:2px;font:500 10.5px/1.4 var(--mono);letter-spacing:.14em;text-transform:uppercase;color:var(--signal)}

.une{display:grid;grid-template-columns:1.7fr 1fr;gap:0 44px;padding:34px 0 40px;border-bottom:1px solid var(--ink);position:relative}
.une-label{grid-column:1/-1;margin-bottom:16px;font:500 11px/1 var(--mono);letter-spacing:.2em;text-transform:uppercase}
.une-label::after{content:"";display:inline-block;width:48px;height:2px;margin-left:12px;vertical-align:3px;background:var(--signal)}
.lead h2{margin:12px 0 14px;font:700 clamp(30px,4.2vw,50px)/1.04 var(--serif);font-variation-settings:'opsz' 60;letter-spacing:-.02em;text-wrap:balance}
.lead .sum{margin:0;font:400 19px/1.5 var(--serif);max-width:58ch}
.lead .why{margin-top:18px;padding:12px 0 0 16px;border-left:3px solid var(--signal);max-width:58ch}
.side{border-left:1px solid var(--rule);padding-left:30px;display:flex;flex-direction:column}
.second{display:grid;grid-template-columns:auto 1fr;gap:14px;padding:4px 0 22px}
.second+.second{border-top:1px solid var(--rule);padding-top:20px}
.num{font:italic 500 42px/.9 var(--serif);color:var(--signal)}
.second h3{margin:8px 0 6px;font:600 21px/1.18 var(--serif);text-wrap:balance}
.second .why{margin:0;font-size:14px}

.filters{position:sticky;top:34px;z-index:30;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px 24px;
padding:14px 0;background:color-mix(in srgb,var(--paper) 92%,transparent);backdrop-filter:blur(6px);border-bottom:1px solid var(--rule)}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{cursor:pointer;padding:6px 11px;border:1px solid var(--ink);border-radius:0;background:transparent;color:var(--ink);
font:500 11px/1 var(--mono);text-transform:uppercase;letter-spacing:.08em;transition:background .15s,color .15s}
.chip i{font-style:normal;color:var(--muted);margin-left:4px}
.chip:hover{background:var(--card)}
.chip.on{background:var(--ink);color:var(--paper)}
.chip.on i{color:#b9b09c}
.search{display:flex;align-items:center;gap:10px;font:500 11px/1 var(--mono);text-transform:uppercase;letter-spacing:.1em;color:var(--muted)}
.search input{width:220px;padding:6px 0;border:0;border-bottom:1px solid var(--ink);background:transparent;font:16px var(--serif);color:var(--ink);outline:none}
.search input:focus{border-bottom-color:var(--signal)}

.day-h{margin:40px 0 8px;padding-bottom:8px;font:italic 500 28px/1 var(--serif);border-bottom:1px solid var(--ink)}
.day-h::first-letter{text-transform:uppercase}
.entry{display:grid;grid-template-columns:76px 1fr;gap:0 18px;padding:20px 0;border-bottom:1px solid var(--rule);position:relative;
animation:rise .5s cubic-bezier(.2,.7,.2,1) both;animation-delay:calc(var(--i)*40ms)}
.entry .t{font:500 13px/1.6 var(--mono);color:var(--muted);position:relative}
.entry .t::after{content:"";position:absolute;right:-12px;top:7px;width:7px;height:7px;border-radius:50%;background:var(--rule)}
.imp-4 .t::after,.imp-5 .t::after{background:var(--signal)}
.entry h3{margin:6px 0 6px;font:600 23px/1.2 var(--serif);font-variation-settings:'opsz' 36;letter-spacing:-.01em;text-wrap:balance;max-width:44ch}
.entry .sum{margin:0;max-width:68ch;color:#2a261f}
.entry .why{max-width:68ch}
.entry.vo{padding:12px 0}
.entry.vo h3{margin:4px 0 0;font:500 16px/1.35 var(--sans);color:#4a443a}
.tag-vo{padding:1px 5px;border:1px solid var(--muted);font-size:10px}
.new{margin-left:2px;color:#fff;background:var(--signal);padding:1px 5px}
.empty{padding:60px 0;text-align:center;font:italic 22px var(--serif);color:var(--muted)}
@keyframes rise{from{opacity:0;transform:translateY(10px)}}

footer{max-width:1120px;margin:56px auto 0;padding:28px 24px 64px;border-top:3px double var(--ink);font-size:14px;color:#3a352d}
footer p{max-width:72ch;margin:0 0 12px}
footer .srcs{font:12px/1.7 var(--mono);color:var(--muted)}

@media (max-width:820px){
 .une{grid-template-columns:1fr}
 .side{border-left:0;padding-left:0;margin-top:28px;border-top:1px solid var(--rule);padding-top:22px}
 .entry{grid-template-columns:54px 1fr;gap:0 14px}
 .entry .t::after{right:-9px}
 .filters{position:static}
 .search,.search input{width:100%}
}
@media (prefers-reduced-motion:reduce){.run,.live b,.entry{animation:none}}
"""

JS = """
const chips=[...document.querySelectorAll('.chip')],input=document.querySelector('.search input'),
entries=[...document.querySelectorAll('.entry')],days=[...document.querySelectorAll('.day')],empty=document.querySelector('.empty');
let cat='all';
function apply(){
  const q=input.value.trim().toLowerCase();let shown=0;
  for(const e of entries){
    const ok=(cat==='all'||e.dataset.cat===cat)&&(!q||e.dataset.text.includes(q));
    e.hidden=!ok;if(ok)shown++;
  }
  for(const d of days)d.hidden=!d.querySelector('.entry:not([hidden])');
  empty.hidden=shown>0;
}
chips.forEach(c=>c.addEventListener('click',()=>{chips.forEach(x=>x.classList.toggle('on',x===c));cat=c.dataset.filter;apply();}));
input.addEventListener('input',apply);
const now=Date.now()/1000;
for(const e of entries){
  if(now-Number(e.dataset.ts)<3*3600){const m=e.querySelector('.meta');m.insertAdjacentHTML('beforeend','<span class="new">Nouveau</span>');}
}
setTimeout(()=>{if(!input.value&&cat==='all')location.reload();},15*60*1000);
"""

if __name__ == "__main__":
    build()
