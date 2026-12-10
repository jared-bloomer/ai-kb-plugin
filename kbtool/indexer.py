"""Scan a KB root and build deterministic index files (specs/02-index-and-search.md)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .frontmatter import FrontmatterError, parse, parse_mapping
from .paths import KB_SCHEMA, Root
from .schema import ID_RE, INVERSE, MAX_LINES, Issue, validate_meta

INDEX_FILES = ("index.jsonl", "edges.jsonl", "domains.json", "manifest.json")


@dataclass
class Scan:
    records: list[dict] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    texts: dict[str, str] = field(default_factory=dict)  # rel path -> raw text (all docs)
    hashes: dict[str, str] = field(default_factory=dict)  # rel path -> sha256 (all docs)
    domains: dict[str, dict] = field(default_factory=dict)


def _dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def doc_files(root: Root) -> list[Path]:
    if not root.docs.is_dir():
        return []
    return sorted(p for p in root.docs.rglob("*.md") if p.is_file() and not p.is_symlink())


def rel(root: Root, path: Path) -> str:
    return path.relative_to(root.path).as_posix()


def load_domains(root: Root) -> tuple[dict[str, dict], list[Issue]]:
    """Parse <root>/domains.yml into {id: {description, parent}}."""
    out: dict[str, dict] = {}
    issues: list[Issue] = []
    f = root.path / "domains.yml"
    label = f"{root.layer}:domains.yml"
    if not f.is_file():
        return out, [Issue(label, "schema", "domains.yml is missing")]
    try:
        meta = parse_mapping(f.read_text(encoding="utf-8"))
    except (FrontmatterError, OSError, UnicodeDecodeError) as exc:
        return out, [Issue(label, "schema", f"cannot parse: {exc}")]
    entries = meta.get("domains") or []
    if not isinstance(entries, list) or set(meta) - {"domains"}:
        return out, [Issue(label, "schema", "expected a single top-level 'domains' list")]
    for e in entries:
        if not isinstance(e, dict) or not isinstance(e.get("id"), str) or not ID_RE.match(e["id"]):
            issues.append(Issue(label, "schema", f"invalid domain entry: {e!r}"))
            continue
        if e["id"] in out:
            issues.append(Issue(label, "schema", f"duplicate domain '{e['id']}'"))
            continue
        out[e["id"]] = {"description": e.get("description") or "", "parent": e.get("parent")}
    for did, d in out.items():
        if d["parent"] is not None and d["parent"] not in out:
            issues.append(Issue(label, "schema", f"domain '{did}' has unknown parent '{d['parent']}'"))
    return out, issues


def _record(root: Root, relpath: str, meta: dict, nlines: int, digest: str) -> dict:
    rec = {
        "id": meta["id"],
        "path": relpath,
        "layer": root.layer,
        "title": meta["title"],
        "summary": meta["summary"],
        "type": meta["type"],
        "domains": list(meta["domains"]),
        "tags": list(meta.get("tags") or []),
        "status": meta["status"],
        "updated": meta["updated"],
        "lines": nlines,
        "hash": digest,
        "load": meta.get("load") or "on-demand",
        "edges": [{"rel": e["rel"], "to": e["to"]} for e in (meta.get("edges") or [])],
    }
    if meta.get("overrides"):
        rec["overrides"] = meta["overrides"]
    return rec


def read_index(root: Root) -> list[dict]:
    f = root.index_dir / "index.jsonl"
    if not f.is_file():
        return []
    try:
        return [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (json.JSONDecodeError, OSError):
        return []


def scan(root: Root, *, reuse: bool = False) -> Scan:
    """Parse every doc. With ``reuse`` unchanged docs reuse their cached index record."""
    result = Scan()
    cached = {r["path"]: r for r in read_index(root)} if reuse else {}
    for path in doc_files(root):
        relpath = rel(root, path)
        label = f"{root.layer}:{relpath}"
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            result.issues.append(Issue(label, "frontmatter", f"unreadable: {exc}"))
            continue
        digest = hashlib.sha256(raw).hexdigest()
        result.texts[relpath] = text
        result.hashes[relpath] = digest
        nlines = len(text.splitlines())
        if nlines > MAX_LINES:
            result.issues.append(Issue(label, "line-limit", f"{nlines} lines (max {MAX_LINES})"))
            continue
        if relpath in cached and cached[relpath].get("hash") == digest:
            result.records.append(cached[relpath])
            continue
        try:
            meta, _body = parse(text)
        except FrontmatterError as exc:
            result.issues.append(Issue(label, "frontmatter", str(exc)))
            continue
        problems = validate_meta(meta, root.layer)
        for code, msg in problems:
            result.issues.append(Issue(label, code, msg))
        if problems:
            continue
        result.records.append(_record(root, relpath, meta, nlines, digest))
    result.domains, dom_issues = load_domains(root)
    result.issues.extend(dom_issues)
    return result


def _unique(records: list[dict]) -> list[dict]:
    """Drop duplicate ids (first by path wins); lint reports the duplicates."""
    seen: set[str] = set()
    out = []
    for r in sorted(records, key=lambda r: (r["id"], r["path"])):
        if r["id"] not in seen:
            seen.add(r["id"])
            out.append(r)
    return out


def edge_rows(records: list[dict]) -> list[dict]:
    rows = []
    for r in records:
        for e in r["edges"]:
            rows.append({"from": r["id"], "rel": e["rel"], "to": e["to"], "inferred": False})
            rows.append({"from": e["to"], "rel": INVERSE[e["rel"]], "to": r["id"], "inferred": True})
    return sorted(rows, key=lambda x: (x["from"], x["rel"], x["to"], x["inferred"]))


def render(root: Root, sc: Scan) -> dict[str, str]:
    """Return the four index files' content for a scan."""
    records = _unique(sc.records)
    domains = {
        did: {**d, "docs": sorted(r["id"] for r in records if did in r["domains"])}
        for did, d in sorted(sc.domains.items())
    }
    manifest = {"kb_schema": KB_SCHEMA, "count": len(records), "files": dict(sorted(sc.hashes.items()))}
    return {
        "index.jsonl": "".join(_dumps(r) + "\n" for r in records),
        "edges.jsonl": "".join(_dumps(e) + "\n" for e in edge_rows(records)),
        "domains.json": json.dumps(domains, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        "manifest.json": json.dumps(manifest, indent=2, sort_keys=True) + "\n",
    }


def build(root: Root, *, full: bool = False) -> Scan:
    """(Re)build the index files for ``root`` and return the scan."""
    sc = scan(root, reuse=not full)
    root.index_dir.mkdir(exist_ok=True)
    for name, content in render(root, sc).items():
        target = root.index_dir / name
        if not target.exists() or target.read_text(encoding="utf-8") != content:
            target.write_text(content, encoding="utf-8")
    return sc


def is_fresh(root: Root) -> bool:
    """True when the on-disk index equals what a rebuild would produce."""
    sc = scan(root)
    for name, content in render(root, sc).items():
        f = root.index_dir / name
        if not f.is_file() or f.read_text(encoding="utf-8") != content:
            return False
    return True
