"""Fait résumer les mêmes articles par deux modèles et les met côte à côte.

Écrit data/comparaison.html (à ouvrir dans un navigateur). Ne touche pas à data/summaries.json.
Usage : python compare.py [nombre d'articles]   (défaut : 20, coût total ~0,10 $)
Il faut la variable d'environnement FIL_IA_API_KEY (voir summarize.api_key).
"""
import json
import sys
import time
from html import escape
from pathlib import Path

import summarize

ROOT = Path(__file__).parent
OUT = ROOT / "data" / "comparaison.html"
MODELS = ["claude-haiku-5-5", "claude-opus-5-5"]
# Prix en dollars par million de tokens (entrée, sortie), barème du 03/11/2026.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0)}


def pick_articles(n: int) -> list[dict]:
    """Les n articles les plus récents qui ont un vrai extrait, 3 au plus par source."""
    items = json.loads(summarize.ITEMS_FILE.read_text(encoding="utf-8"))
    chosen, per_source = [], {}
    for it in items:
        if len(it["excerpt"]) < 80 or per_source.get(it["source"], 0) >= 3:
            continue
        per_source[it["source"]] = per_source.get(it["source"], 0) + 1
        chosen.append(it)
        if len(chosen) == n:
            break
    return chosen


def run(client, model: str, articles: list[dict]) -> dict:
    results, tokens_in, tokens_out, start = {}, 0, 0, time.time()
    for i in range(0, len(articles), summarize.BATCH_SIZE):
        batch = articles[i : i + summarize.BATCH_SIZE]
        res, usage = summarize.summarize_batch(client, batch, model=model)
        results.update({r["id"]: r for r in res})
        tokens_in += usage.input_tokens
        tokens_out += usage.output_tokens
    p_in, p_out = PRICES.get(model, (0, 0))
    return {
        "results": results,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost": (tokens_in * p_in + tokens_out * p_out) / 1e6,
        "seconds": time.time() - start,
    }


def cell(r) -> str:
    if not r:
        return '<div class="col"><p class="miss">Pas de résumé (refus ou erreur)</p></div>'
    flag = "" if r["pertinent"] else ' <span class="off">masqué : hors sujet</span>'
    return (
        f'<div class="col"><p class="meta">{escape(r["categorie"])} · importance {r["importance"]}/5{flag}</p>'
        f'<h3>{escape(r["titre"])}</h3><p>{escape(r["resume"])}</p>'
        f'<p class="why"><b>Pourquoi ça compte :</b> {escape(r["pourquoi"])}</p></div>'
    )


def report(articles, runs) -> str:
    heads = "".join(
        f'<div class="col head"><h2>{m}</h2><p>{r["tokens_in"]:,} tokens entrée · {r["tokens_out"]:,} sortie<br>'
        f'coût : {r["cost"]:.4f} $ · {r["seconds"]:.0f} s<br>'
        f'soit ~{r["cost"] / len(articles) * 50 * 30:.2f} $/mois pour 50 articles/jour</p></div>'
        for m, r in runs.items()
    )
    rows = []
    for a in articles:
        cols = "".join(cell(r["results"].get(a["id"])) for r in runs.values())
        rows.append(
            f'<section><p class="src"><a href="{escape(a["url"])}">{escape(a["source"])} — {escape(a["title"])}</a></p>'
            f'<details><summary>Extrait d\'origine</summary><p>{escape(a["excerpt"])}</p></details>'
            f'<div class="grid">{cols}</div></section>'
        )
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Comparaison des modèles</title>
<style>body{{font:15px/1.5 Georgia,serif;margin:0 auto;max-width:1100px;padding:24px;color:#16130f;background:#f6f3ec}}
.grid{{display:grid;grid-template-columns:repeat({len(runs)},minmax(0,1fr));gap:16px}}
.col{{background:#fff;padding:12px 14px;border:1px solid #ddd5c4}}.head{{background:#16130f;color:#f6f3ec}}
h2{{font-size:17px;margin:0 0 6px}}h3{{font-size:17px;margin:4px 0}}section{{margin:28px 0;border-top:2px solid #16130f;padding-top:10px}}
.src{{font-weight:bold}}.meta,.miss{{font:12px monospace;color:#7a7263}}.off{{color:#c0392b}}.why{{color:#444}}
details{{font-size:13px;color:#555;margin:4px 0 10px}}@media(max-width:700px){{.grid{{grid-template-columns:1fr}}}}</style>
</head><body><h1>Haiku ou Opus : mêmes articles, deux résumés</h1>
<p>Points à regarder : une info inventée (absente de l'extrait) ? Un français maladroit ? Une mauvaise catégorie ? Un article hors sujet non repéré ?</p>
<div class="grid">{heads}</div>{"".join(rows)}</body></html>"""


def main() -> None:
    key = summarize.api_key()
    if not key:
        print("Il faut d'abord définir FIL_IA_API_KEY.")
        return
    import anthropic

    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    articles = pick_articles(n)
    client = anthropic.Anthropic(api_key=key)
    runs = {}
    for model in MODELS:
        print(f"{model} : résumé de {len(articles)} articles…")
        try:
            runs[model] = run(client, model, articles)
        except anthropic.AuthenticationError:
            print("Clé API refusée : vérifie FIL_IA_API_KEY.")
            return
        except anthropic.APIError as exc:
            print(f"Erreur API avec {model} : {exc}")
            return
        print(f"  {runs[model]['cost']:.4f} $ en {runs[model]['seconds']:.0f} s")
    OUT.write_text(report(articles, runs), encoding="utf-8")
    print(f"Comparaison : {OUT}")


if __name__ == "__main__":
    main()
