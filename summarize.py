"""Résume en français, avec l'API Claude, les articles de data/items.json pas encore résumés.

Les résumés sont stockés dans data/summaries.json (clé = id de l'article) : chaque article
n'est résumé qu'une fois. Sans clé API, le script ne fait rien et le site affiche les titres
originaux.

Variables d'environnement :
  FIL_IA_API_KEY     clé API du projet (obligatoire pour résumer ; ANTHROPIC_API_KEY marche aussi)
  FIL_IA_MODEL       modèle à utiliser (défaut : claude-opus-5-5 ; claude-haiku-5-5 pour ~30x moins cher)
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
ITEMS_FILE = ROOT / "data" / "items.json"
SUMMARIES_FILE = ROOT / "data" / "summaries.json"

MODEL = os.environ.get("FIL_IA_MODEL", "claude-opus-5-5")
# Modèles qui acceptent le repli automatique côté serveur en cas de refus.
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}
BATCH_SIZE = 10


def api_key():
    """Clé du projet. Un nom à part évite qu'une ANTHROPIC_API_KEY définie pour tout Windows
    soit reprise par Claude Code et facture son usage sur ces crédits."""
    return os.environ.get("FIL_IA_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")


CATEGORIES = ["Modèles", "Outils", "Recherche", "Business", "Régulation", "Société"]

SYSTEM = """Tu rédiges « Le Fil IA », une veille en français sur l'intelligence artificielle, pour des lecteurs curieux mais pas techniciens : étudiants, cadres, entrepreneurs.

Tu reçois des articles (source, titre, extrait). Pour chacun, écris :
- titre : un titre français clair et factuel, 90 caractères au plus, sans racolage.
- resume : deux phrases au plus qui disent ce qui s'est passé.
- pourquoi : une phrase sur ce que ça change concrètement, pour le lecteur ou pour le secteur.
- categorie : Modèles (nouveau modèle ou mise à jour), Outils (produit, application, fonctionnalité), Recherche (étude, article scientifique), Business (levée de fonds, rachat, résultats, emploi), Régulation (loi, justice, politique publique), Société (usages, éthique, culture).
- importance : 5 pour une annonce dont tout le secteur parlera (modèle phare, rachat majeur, loi), 3 pour une info utile pour suivre le secteur, 1 pour un sujet mineur ou très technique.
- pertinent : false si l'article ne parle pas vraiment d'IA ; il sera masqué.

Tu ne disposes que de l'extrait : n'ajoute aucun chiffre, aucune date, aucun nom ni aucune citation qui n'y figure pas. Si l'extrait est pauvre, reste bref. Le lecteur ne voit jamais l'extrait : n'en parle pas et ne signale pas ce qui y manque (« l'extrait ne précise pas… ») ; dis seulement ce que l'on sait. Quand un terme technique est indispensable, explique-le en quelques mots. Ton neutre, phrases courtes."""

SCHEMA = {
    "type": "object",
    "properties": {
        "articles": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "titre": {"type": "string"},
                    "resume": {"type": "string"},
                    "pourquoi": {"type": "string"},
                    "categorie": {"type": "string", "enum": CATEGORIES},
                    "importance": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
                    "pertinent": {"type": "boolean"},
                },
                "required": ["id", "titre", "resume", "pourquoi", "categorie", "importance", "pertinent"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["articles"],
    "additionalProperties": False,
}


def load_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def summarize_batch(client, batch: list[dict], model: str = MODEL):
    """Résume un lot d'articles. Renvoie (résumés, usage de tokens de la requête)."""
    payload = [
        {"id": i["id"], "source": i["source"], "titre": i["title"], "extrait": i["excerpt"]}
        for i in batch
    ]
    params = dict(
        model=model,
        max_tokens=16000,
        system=SYSTEM,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
    )
    if model in FALLBACK_MODELS:
        params.update(betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    response = client.beta.messages.create(**params)

    if response.stop_reason == "refusal":
        print(f"  ! lot refusé par le modèle ({response.stop_details}) : ignoré", file=sys.stderr)
        return [], response.usage
    if response.stop_reason == "max_tokens":
        print("  ! réponse coupée (max_tokens) : lot ignoré", file=sys.stderr)
        return [], response.usage
    text = next((b.text for b in response.content if b.type == "text"), "")
    return json.loads(text)["articles"], response.usage


def main() -> None:
    items = load_json(ITEMS_FILE, [])
    summaries = load_json(SUMMARIES_FILE, {})
    todo = [i for i in items if i["id"] not in summaries]
    if not todo:
        print("Résumés : rien de nouveau.")
        return
    key = api_key()
    if not key:
        print(f"Résumés : pas de clé API, {len(todo)} articles restent en version originale.")
        return

    import anthropic

    client = anthropic.Anthropic(api_key=key)
    known_ids = {i["id"] for i in todo}
    done = 0
    for start in range(0, len(todo), BATCH_SIZE):
        batch = todo[start : start + BATCH_SIZE]
        try:
            results, _usage = summarize_batch(client, batch)
        except anthropic.AuthenticationError:
            print("  ! clé API refusée : vérifie FIL_IA_API_KEY", file=sys.stderr)
            return
        except anthropic.RateLimitError:
            print("  ! limite de débit atteinte : on reprendra au prochain passage", file=sys.stderr)
            break
        except anthropic.APIStatusError as exc:
            print(f"  ! erreur API {exc.status_code} : lot ignoré", file=sys.stderr)
            continue
        except anthropic.APIConnectionError:
            print("  ! pas de connexion à l'API : on reprendra au prochain passage", file=sys.stderr)
            break
        except (json.JSONDecodeError, KeyError) as exc:
            print(f"  ! réponse illisible ({exc}) : lot ignoré", file=sys.stderr)
            continue

        stamp = datetime.now(timezone.utc).isoformat()
        for r in results:
            if r["id"] in known_ids:
                summaries[r.pop("id")] = {**r, "model": MODEL, "at": stamp}
                done += 1
        # On enregistre après chaque lot pour ne rien perdre si la suite échoue.
        SUMMARIES_FILE.write_text(json.dumps(summaries, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  lot {start // BATCH_SIZE + 1} : {len(results)} résumés")

    print(f"Résumés : {done} nouveaux ({MODEL}).")


if __name__ == "__main__":
    main()
