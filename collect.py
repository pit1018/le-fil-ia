"""Collecte les articles récents des flux RSS/Atom listés dans sources.json.

Écrit data/items.json (articles des MAX_AGE_DAYS derniers jours, du plus récent au plus ancien).
Les articles déjà connus sont gardés tant qu'ils sont dans la fenêtre, même s'ils ont quitté le flux.
"""
import gzip
import hashlib
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent
DATA = ROOT / "data"
ITEMS_FILE = DATA / "items.json"
MAX_AGE_DAYS = 7
MAX_PER_FEED = 15
EXCERPT_CHARS = 700
UA = "Mozilla/5.0 (compatible; LeFilIA/0.1; veille IA)"

# Pour les flux généralistes marqués "filter": on ne garde que ce qui parle d'IA.
AI_WORDS = re.compile(
    r"\b(AI|IA|LLMs?|GPT|ChatGPT|Claude|Gemini|Mistral|Llama|OpenAI|Anthropic|DeepMind|"
    r"intelligence artificielle|machine learning|deep learning|neural|agents?|chatbots?|"
    r"generative|générative|inference|model|modèles?)\b",
    re.IGNORECASE,
)


def local(tag: str) -> str:
    """Nom d'une balise sans son espace de noms XML."""
    return tag.rsplit("}", 1)[-1]


def child(el, *names):
    for c in el:
        if local(c.tag) in names:
            return c
    return None


def clean_text(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith("utm_")]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def parse_date(raw: str):
    if not raw:
        return None
    raw = raw.strip()
    try:
        dt = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def entry_link(el) -> str:
    # RSS : <link>url</link> ; Atom : <link rel="alternate" href="url"/>
    best = ""
    for c in el:
        if local(c.tag) != "link":
            continue
        href = c.get("href")
        if href:
            if c.get("rel") in (None, "alternate"):
                return href
            best = best or href
        elif c.text and c.text.strip():
            return c.text.strip()
    return best


def parse_feed(content: bytes, source: dict) -> list[dict]:
    root = ET.fromstring(content)
    entries = [el for el in root.iter() if local(el.tag) in ("item", "entry")]
    out = []
    for el in entries:
        title_el = child(el, "title")
        title = clean_text(title_el.text if title_el is not None else "")
        link = entry_link(el)
        if not title or not link:
            continue
        date_el = child(el, "pubDate", "published", "updated", "date")
        published = parse_date(date_el.text if date_el is not None else "")
        if published is None:
            continue
        body_el = child(el, "description", "summary", "encoded", "content")
        body = ""
        if body_el is not None:
            body = body_el.text or "".join(body_el.itertext())
        excerpt = clean_text(body)[:EXCERPT_CHARS]
        if source.get("filter") and not AI_WORDS.search(f"{title} {excerpt}"):
            continue
        url = canonical_url(link)
        out.append({
            "id": hashlib.sha1(url.encode()).hexdigest()[:12],
            "title": title,
            "url": url,
            "source": source["name"],
            "source_type": source["type"],
            "published": published.isoformat(),
            "excerpt": excerpt,
        })
    return out


def fetch(source: dict) -> list[dict]:
    try:
        req = Request(source["url"], headers={"User-Agent": UA})
        with urlopen(req, timeout=20) as resp:
            content = resp.read()
        if content[:2] == b"\x1f\x8b":  # certains serveurs envoient du gzip sans qu'on le demande
            content = gzip.decompress(content)
        items = parse_feed(content.lstrip(b"\xef\xbb\xbf \r\n\t"), source)
    except Exception as exc:  # un flux en panne ne doit pas bloquer les autres
        print(f"  ! {source['name']} : {type(exc).__name__} {exc}", file=sys.stderr)
        return []
    items.sort(key=lambda i: i["published"], reverse=True)
    return items[: source.get("max_items", MAX_PER_FEED)]


def main() -> None:
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)).isoformat()

    known = {}
    if ITEMS_FILE.exists():
        known = {i["id"]: i for i in json.loads(ITEMS_FILE.read_text(encoding="utf-8"))}

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(fetch, sources))

    fresh = 0
    for source, items in zip(sources, results):
        kept = [i for i in items if i["published"] >= cutoff]
        print(f"  {source['name']:<24} {len(kept):>3} articles")
        for item in kept:
            if item["id"] not in known:
                fresh += 1
            known[item["id"]] = item

    items = sorted(
        (i for i in known.values() if i["published"] >= cutoff),
        key=lambda i: i["published"],
        reverse=True,
    )
    DATA.mkdir(exist_ok=True)
    ITEMS_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Collecte : {len(items)} articles sur {MAX_AGE_DAYS} jours, dont {fresh} nouveaux.")


if __name__ == "__main__":
    main()
