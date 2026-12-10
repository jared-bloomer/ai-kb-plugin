"""Frontmatter schema validation (specs/01-document-schema.md)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

MAX_LINES = 200
MAX_SUMMARY = 200
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TAG_RE = ID_RE

TYPES = ("concept", "how-to", "reference", "decision", "runbook")
STATUSES = ("draft", "stable", "deprecated")
RELS = ("requires", "part-of", "related", "supersedes", "see-also")
LOADS = ("on-demand", "always")
SENSITIVITIES = ("shared", "private")
REQUIRED = ("id", "title", "summary", "type", "domains", "status", "updated")
OPTIONAL = ("tags", "edges", "sources", "load", "sensitivity", "overrides")
INVERSE = {
    "requires": "required-by",
    "part-of": "has-part",
    "supersedes": "superseded-by",
    "related": "related",
    "see-also": "see-also",
}


@dataclass(frozen=True)
class Issue:
    path: str
    code: str
    message: str
    severity: str = "error"
    line: int | None = None

    def render(self) -> str:
        loc = f"{self.path}:{self.line}" if self.line else self.path
        return f"{self.severity.upper():7} {self.code:18} {loc}: {self.message}"


def _str_list(meta: dict, key: str, errs: list[str], *, required: bool = False, pattern=None):
    val = meta.get(key)
    if val is None:
        if required:
            errs.append(f"'{key}' must be a non-empty list")
        return []
    if not isinstance(val, list) or not all(isinstance(v, str) and v for v in val):
        errs.append(f"'{key}' must be a list of non-empty strings")
        return []
    if required and not val:
        errs.append(f"'{key}' must be a non-empty list")
    if pattern:
        for v in val:
            if not pattern.match(v):
                errs.append(f"'{key}' entry '{v}' must be lowercase kebab-case")
    return val


def validate_meta(meta: dict, layer: str) -> list[tuple[str, str]]:
    """Return (code, message) pairs for every schema problem in ``meta``."""
    errs: list[str] = []
    out: list[tuple[str, str]] = []
    for key in meta:
        if key not in REQUIRED and key not in OPTIONAL:
            errs.append(f"unknown key '{key}'")
    for key in REQUIRED:
        if meta.get(key) in (None, "", []):
            errs.append(f"missing required key '{key}'")

    for key in ("id", "title", "summary", "type", "status", "updated"):
        if key in meta and meta[key] is not None and not isinstance(meta[key], str):
            errs.append(f"'{key}' must be a string")
    doc_id = meta.get("id")
    if isinstance(doc_id, str) and doc_id and not ID_RE.match(doc_id):
        errs.append(f"'id' must be lowercase kebab-case, got '{doc_id}'")
    summary = meta.get("summary")
    if isinstance(summary, str) and len(summary) > MAX_SUMMARY:
        errs.append(f"'summary' is {len(summary)} chars (max {MAX_SUMMARY})")
    for key, allowed in (("type", TYPES), ("status", STATUSES)):
        v = meta.get(key)
        if isinstance(v, str) and v and v not in allowed:
            errs.append(f"'{key}' must be one of {', '.join(allowed)}")
    upd = meta.get("updated")
    if isinstance(upd, str) and upd:
        try:
            date.fromisoformat(upd)
        except ValueError:
            errs.append("'updated' must be an ISO date YYYY-MM-DD")

    _str_list(meta, "domains", errs, required=True)
    _str_list(meta, "tags", errs, pattern=TAG_RE)
    _str_list(meta, "sources", errs)

    edges = meta.get("edges")
    if edges is not None:
        if not isinstance(edges, list):
            errs.append("'edges' must be a list of {rel, to} maps")
        else:
            for e in edges:
                if not isinstance(e, dict) or set(e) != {"rel", "to"}:
                    errs.append("each edge must be a map with exactly 'rel' and 'to'")
                elif e["rel"] not in RELS:
                    errs.append(f"edge rel '{e['rel']}' must be one of {', '.join(RELS)}")
                elif not isinstance(e["to"], str) or not ID_RE.match(e["to"]):
                    errs.append(f"edge target '{e['to']}' is not a valid id")
                elif e["to"] == doc_id:
                    errs.append("edge points at the document itself")

    load = meta.get("load")
    if load is not None and load not in LOADS:
        errs.append(f"'load' must be one of {', '.join(LOADS)}")
    sens = meta.get("sensitivity")
    if sens is not None and sens not in SENSITIVITIES:
        errs.append(f"'sensitivity' must be one of {', '.join(SENSITIVITIES)}")
    ov = meta.get("overrides")
    if ov is not None and (not isinstance(ov, str) or not ID_RE.match(ov)):
        errs.append("'overrides' must be a valid id")

    out.extend(("schema", e) for e in errs)
    if layer == "core":
        if sens == "private":
            out.append(("private-in-core", "sensitivity 'private' documents are not allowed in core"))
        if load == "always":
            out.append(("load-always-in-core", "'load: always' is only allowed in the personal layer"))
        if ov is not None:
            out.append(("schema", "'overrides' is only allowed in the personal layer"))
    return out
