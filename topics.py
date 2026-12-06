"""Regroupe les articles qui parlent de la même affaire.

Chaque article devient un vecteur de mots pondérés par leur rareté (TF-IDF, titre compté double) ;
deux articles se ressemblent selon le cosinus de leurs vecteurs. Réglages mesurés le 06/12/2026 sur
150 articles : la même affaire est à 0,19-0,45, des sujets sans rapport restent sous 0,15.
"""
import math
import re
from collections import Counter
from datetime import timedelta

STOPWORDS = set("""dans avoir sont pour avec plus leur leurs cette ces mais elle elles ils être fait faire
selon entre aussi après avant sans sous vers dont comme tout tous toute toutes très peut doit encore déjà
deux trois disent assure assurent affirme affirment annonce annoncent veut veulent nouveau nouvelle
nouveaux nouvelles billet commenté commentée discussion lance lancent présente publie propose version
outil outils modèle modèles intelligence artificielle disponible permet""".split())
MEMBER = 0.22  # ressemblance minimale avec l'article le plus proche du groupe
LEADER = 0.12  # et avec l'article de tête, pour éviter les chaînes A~B~C sans rapport entre A et C
WINDOW = timedelta(hours=72)


class Similarity:
    def __init__(self, items):
        source_words = {w for it in items for w in re.findall(r"\w+", it["source"].lower())}

        def words(text):
            out = []
            for w in re.findall(r"\w+", text.lower()):
                if len(w) > 3 and w not in STOPWORDS and w not in source_words:
                    out.append(w[:-1] if w.endswith(("s", "x")) and len(w) > 4 else w)
            return out

        docs = {}
        for it in items:
            s = it["s"]
            title, body = (s["titre"], s["resume"]) if s else (it["title"], "")
            docs[it["id"]] = Counter(words(title) * 2) + Counter(words(body))
        df = Counter(w for d in docs.values() for w in d)
        n = max(len(docs), 1)
        self.vec = {k: {w: tf * math.log(n / df[w]) for w, tf in d.items()} for k, d in docs.items()}
        self.norm = {k: math.sqrt(sum(x * x for x in v.values())) or 1.0 for k, v in self.vec.items()}

    def __call__(self, a, b) -> float:
        va, vb = self.vec[a["id"]], self.vec[b["id"]]
        return sum(va[w] * vb[w] for w in va.keys() & vb.keys()) / (self.norm[a["id"]] * self.norm[b["id"]])


def importance(it) -> int:
    return it["s"]["importance"] if it["s"] else 0


def group(items, sim=None):
    """Liste de groupes [tête, autres…]. La tête est l'article le plus important (puis le plus récent)."""
    sim = sim or Similarity(items)
    groups = []
    for it in sorted(items, key=lambda i: (importance(i), i["dt"]), reverse=True):
        best, score = None, 0.0
        for g in groups:
            if abs(g[0]["dt"] - it["dt"]) > WINDOW or sim(it, g[0]) < LEADER:
                continue
            s = max(sim(it, m) for m in g)
            if s > score:
                best, score = g, s
        if best and score >= MEMBER:
            best.append(it)
        else:
            groups.append([it])
    return groups
