"""Keyword (BM25) search with link expansion (specs/02-index-and-search.md)."""

from __future__ import annotations

import math
import re
from collections import Counter

from .indexer import read_index
from .paths import Config
from .schema import INVERSE

_TOKEN = re.compile(r"[a-z0-9]+")
WEIGHTS = (("title", 3), ("id", 2), ("tags", 2), ("summary", 1), ("domains", 1))
K1, B = 1.5, 0.75
MAX_HOPS = 3


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def load_records(cfg: Config) -> list[dict]:
    """All indexed docs from every layer; personal overrides hide their core targets."""
    records: list[dict] = []
    for root in cfg.roots():
        records.extend(read_index(root))
    alias = {r["overrides"]: r["id"] for r in records if r["layer"] == "personal" and r.get("overrides")}
    kept = [r for r in records if not (r["layer"] == "core" and r["id"] in alias)]
    # edges that targeted an overridden core doc now resolve to the overriding personal doc
    return [{**r, "edges": [{**e, "to": alias.get(e["to"], e["to"])} for e in r["edges"]]} for r in kept]


def _bag(rec: dict) -> Counter:
    bag: Counter = Counter()
    for fld, weight in WEIGHTS:
        val = rec.get(fld, "")
        text = " ".join(val) if isinstance(val, list) else str(val)
        for t in tokens(text):
            bag[t] += weight
    return bag


def search(
    records: list[dict],
    query: str,
    *,
    domain: str | None = None,
    doc_type: str | None = None,
    layer: str | None = None,
    include_deprecated: bool = False,
    limit: int = 10,
) -> list[dict]:
    pool = [
        r
        for r in records
        if (domain is None or domain in r["domains"])
        and (doc_type is None or r["type"] == doc_type)
        and (layer is None or r["layer"] == layer)
        and (include_deprecated or r["status"] != "deprecated")
    ]
    q = list(dict.fromkeys(tokens(query)))
    if not q or not pool:
        return []
    bags = [_bag(r) for r in pool]
    lengths = [sum(b.values()) for b in bags]
    avg = (sum(lengths) / len(lengths)) or 1.0
    n = len(pool)
    scored = []
    for rec, bag, ln in zip(pool, bags, lengths, strict=True):
        score = 0.0
        for term in q:
            tf = bag.get(term, 0)
            if not tf:
                continue
            df = sum(1 for b in bags if term in b)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            score += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * ln / avg))
        if score > 0:
            scored.append({**rec, "score": round(score, 4)})
    scored.sort(key=lambda r: (-r["score"], r["id"]))
    return scored[:limit]


def neighbors(records: list[dict], doc_id: str) -> list[dict]:
    """Declared and inferred edges touching ``doc_id``: [{rel, id, direction}]."""
    out = []
    by_id = {r["id"]: r for r in records}
    for r in records:
        for e in r["edges"]:
            if r["id"] == doc_id and e["to"] in by_id:
                out.append({"rel": e["rel"], "id": e["to"], "direction": "out"})
            if e["to"] == doc_id:
                out.append({"rel": INVERSE[e["rel"]], "id": r["id"], "direction": "in"})
    seen, uniq = set(), []
    for n in sorted(out, key=lambda x: (x["rel"], x["id"])):
        key = (n["rel"], n["id"])
        if key not in seen:
            seen.add(key)
            uniq.append(n)
    return uniq


def expand(records: list[dict], hits: list[dict], hops: int) -> list[dict]:
    """Add neighbours of ``hits`` up to ``hops`` away, tagged with `via`."""
    hops = max(0, min(hops, MAX_HOPS))
    by_id = {r["id"]: r for r in records}
    seen = {h["id"] for h in hits}
    frontier = [h["id"] for h in hits]
    extra: list[dict] = []
    for _ in range(hops):
        nxt = []
        for did in frontier:
            for n in neighbors(records, did):
                if n["id"] in seen or n["id"] not in by_id:
                    continue
                seen.add(n["id"])
                nxt.append(n["id"])
                extra.append({**by_id[n["id"]], "via": f"{n['rel']} {did}"})
        frontier = nxt
    return extra
