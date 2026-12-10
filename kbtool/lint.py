"""Lint a configured KB (specs/01-document-schema.md, "Lint rules")."""

from __future__ import annotations

from collections import defaultdict

from .indexer import Scan, is_fresh, scan
from .paths import Config, Root
from .schema import Issue
from .secrets import scan_text


def _cycles(requires: dict[str, set[str]]) -> list[list[str]]:
    """Return one cycle per back-edge found by DFS over `requires` edges."""
    found: list[list[str]] = []
    state: dict[str, int] = {}

    def visit(node: str, stack: list[str]) -> None:
        state[node] = 1
        for nxt in sorted(requires.get(node, ())):
            if state.get(nxt) == 1:
                found.append(stack[stack.index(nxt):] + [nxt] if nxt in stack else [node, nxt])
            elif nxt not in state:
                visit(nxt, stack + [nxt])
        state[node] = 2

    for n in sorted(requires):
        if n not in state:
            visit(n, [n])
    return found


def lint_root(root: Root, core_scan: Scan | None, cfg: Config) -> list[Issue]:
    sc = scan(root)
    issues = list(sc.issues)
    layer = root.layer
    own_ids: dict[str, str] = {}
    for rec in sorted(sc.records, key=lambda r: r["path"]):
        label = f"{layer}:{rec['path']}"
        if rec["id"] in own_ids:
            issues.append(Issue(label, "duplicate-id", f"id '{rec['id']}' also used by {own_ids[rec['id']]}"))
        else:
            own_ids[rec["id"]] = rec["path"]

    core_ids = {r["id"] for r in core_scan.records} if core_scan is not None and layer == "personal" else set()
    known_domains = set(sc.domains) | (set(core_scan.domains) if core_scan is not None and layer == "personal" else set())
    known_ids = set(own_ids) | core_ids

    inbound: dict[str, int] = defaultdict(int)
    for rec in sc.records:
        for e in rec["edges"]:
            inbound[e["to"]] += 1
    requires: dict[str, set[str]] = defaultdict(set)

    for rec in sc.records:
        label = f"{layer}:{rec['path']}"
        for d in rec["domains"]:
            if d not in known_domains:
                issues.append(Issue(label, "unknown-domain", f"domain '{d}' is not in domains.yml"))
        for e in rec["edges"]:
            if e["to"] not in known_ids:
                issues.append(Issue(label, "broken-edge", f"{e['rel']} -> '{e['to']}' does not exist"))
            if e["rel"] == "requires" and e["to"] in own_ids:
                requires[rec["id"]].add(e["to"])
        ov = rec.get("overrides")
        if ov and core_scan is not None and ov not in core_ids:
            issues.append(Issue(label, "override-missing", f"overrides '{ov}' which is not a core document"))
        if layer == "personal" and core_scan is not None and rec["id"] in core_ids and ov != rec["id"]:
            issues.append(Issue(label, "id-collision", f"id '{rec['id']}' exists in core; add 'overrides: {rec['id']}'"))
        if len(sc.records) > 1 and not rec["edges"] and inbound[rec["id"]] == 0:
            issues.append(Issue(label, "orphan", "no edges in or out", "warning"))

    for cyc in _cycles(requires):
        issues.append(Issue(f"{layer}:docs", "requires-cycle", " -> ".join(cyc)))

    for relpath, text in sorted(sc.texts.items()):
        for line, name, sev in scan_text(text, pii=(layer == "core")):
            code, severity = ("secret", "error") if sev == "error" else ("pii", "warning")
            issues.append(Issue(f"{layer}:{relpath}", code, f"possible {name}", severity, line))

    if not is_fresh(root):
        issues.append(Issue(f"{layer}:_index", "stale-index", "index is stale; run `kbtool reindex`"))
    return issues


def lint(cfg: Config, layers: tuple[str, ...] = ("core", "personal")) -> list[Issue]:
    core_scan = scan(cfg.core) if cfg.core else None
    out: list[Issue] = []
    for layer in layers:
        root = cfg.get(layer)
        if root is not None:
            out.extend(lint_root(root, core_scan, cfg))
    return out


def has_errors(issues: list[Issue]) -> bool:
    return any(i.severity == "error" for i in issues)
