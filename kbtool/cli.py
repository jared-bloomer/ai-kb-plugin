"""kbtool command line interface."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .context import PLUGIN_ROOT
from .indexer import build, is_fresh, read_index
from .lint import has_errors, lint
from .paths import ENV_CORE, ENV_PERSONAL, LAYERS, Config, KBConfigError, expand, resolve
from .schema import ID_RE, TYPES
from .search import MAX_HOPS, load_records, neighbors, search
from .search import expand as expand_hops

TEMPLATES = PLUGIN_ROOT / "templates"
DEFAULT_PLUGIN_REPO = "Jared-Bloomer/ai-kb-plugin"
DEFAULT_PLUGIN_REF = f"v{__version__}"


def _cfg(args) -> Config:
    return resolve(core_dir=args.core_dir, personal_dir=args.personal_dir)


def _layers(args, cfg: Config) -> tuple[str, ...]:
    return (args.layer,) if getattr(args, "layer", None) in LAYERS else tuple(r.layer for r in cfg.roots())


# ---------------------------------------------------------------- commands


def cmd_doctor(args) -> int:
    cfg = _cfg(args)
    for layer in LAYERS:
        root = cfg.get(layer)
        if root is None:
            print(f"{layer:9} not available")
            continue
        fresh = "fresh" if is_fresh(root) else "STALE"
        mode = "writable" if root.writable else "read-only"
        print(f"{layer:9} {root.path}  docs={len(read_index(root))} index={fresh} {mode}")
    for n in cfg.notices:
        print(f"note: {n}")
    print(f"write-gate: {cfg.write_gate}")
    return 0 if cfg.roots() else 1


def cmd_reindex(args) -> int:
    cfg = _cfg(args)
    if not cfg.roots():
        print("no KB configured", file=sys.stderr)
        return 1
    rc = 0
    for layer in _layers(args, cfg):
        root = cfg.get(layer)
        if root is None:
            print(f"{layer}: not configured", file=sys.stderr)
            rc = 1
            continue
        sc = build(root, full=args.full)
        bad = [i for i in sc.issues if i.severity == "error"]
        print(f"{layer}: indexed {len(sc.records)} docs, {len(bad)} excluded/invalid")
        for i in bad:
            print("  " + i.render())
    return rc


def cmd_lint(args) -> int:
    cfg = _cfg(args)
    if not cfg.roots():
        print("no KB configured", file=sys.stderr)
        return 1
    issues = lint(cfg, _layers(args, cfg))
    if args.json:
        print(json.dumps([i.__dict__ for i in issues], sort_keys=True))
    else:
        for i in issues:
            print(i.render())
        print(f"{sum(i.severity == 'error' for i in issues)} errors, {sum(i.severity == 'warning' for i in issues)} warnings")
    failing = has_errors(issues) or (args.strict and issues)
    return 1 if failing else 0


def cmd_search(args) -> int:
    cfg = _cfg(args)
    records = load_records(cfg)
    hits = search(
        records, " ".join(args.query), domain=args.domain, doc_type=args.type, layer=args.layer,
        include_deprecated=args.deprecated, limit=args.limit,
    )
    extra = expand_hops(records, hits, min(args.hops, MAX_HOPS))
    if args.json:
        print(json.dumps({"hits": hits, "linked": extra}, sort_keys=True))
        return 0 if hits else 1
    for h in hits:
        print(f"{h['score']:7.2f}  {h['id']} [{h['layer']}] {h['title']} - {h['summary']}  ({h['path']})")
    for e in extra:
        print(f"   link  {e['id']} [{e['layer']}] {e['title']} - {e['summary']}  via {e['via']}")
    if not hits:
        print("no matches")
    return 0 if hits else 1


def _find(records: list[dict], doc_id: str) -> dict | None:
    matches = [r for r in records if r["id"] == doc_id]
    return sorted(matches, key=lambda r: r["layer"] != "personal")[0] if matches else None


def cmd_get(args) -> int:
    cfg = _cfg(args)
    records = load_records(cfg)
    rc = 0
    for doc_id in args.ids:
        rec = _find(records, doc_id)
        if rec is None:
            print(f"not found: {doc_id}", file=sys.stderr)
            rc = 1
            continue
        text = (cfg.get(rec["layer"]).path / rec["path"]).read_text(encoding="utf-8")
        print(f"=== {rec['id']} [{rec['layer']}] {rec['path']} ===\n{text}")
    return rc


def cmd_neighbors(args) -> int:
    records = load_records(_cfg(args))
    if _find(records, args.id) is None:
        print(f"not found: {args.id}", file=sys.stderr)
        return 1
    for n in neighbors(records, args.id):
        print(f"{n['direction']:3} {n['rel']:14} {n['id']}")
    return 0


def cmd_new(args) -> int:
    cfg = _cfg(args)
    root = cfg.get(args.layer)
    if root is None:
        print(f"{args.layer} KB not configured", file=sys.stderr)
        return 1
    if not ID_RE.match(args.id):
        print("id must be lowercase kebab-case", file=sys.stderr)
        return 1
    target = root.docs / args.domain / f"{args.id}.md"
    if target.exists() or any(r["id"] == args.id for r in read_index(root)):
        print(f"document id '{args.id}' already exists", file=sys.stderr)
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "---\n"
        f"id: {args.id}\ntitle: {args.title}\nsummary: {args.summary}\ntype: {args.type}\n"
        f"domains: [{args.domain}]\ntags: []\nstatus: draft\nupdated: {date.today().isoformat()}\n"
        "edges: []\n---\n\n# " + args.title + "\n\nTODO\n",
        encoding="utf-8",
    )
    print(target)
    return 0


_SUBS = ("{{NAME}}", "{{PLUGIN_REPO}}", "{{PLUGIN_REF}}")


def cmd_init(args) -> int:
    try:
        dest = expand(args.path)
    except KBConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    src = TEMPLATES / args.layer
    dest.mkdir(parents=True, exist_ok=True)
    subs = dict(zip(_SUBS, (args.name or dest.name, args.plugin_repo, args.plugin_ref), strict=True))
    created, kept = [], []
    for f in sorted(p for p in src.rglob("*") if p.is_file()):
        out = dest / f.relative_to(src)
        if out.exists():
            kept.append(out.relative_to(dest).as_posix())
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        text = f.read_text(encoding="utf-8")
        for k, v in subs.items():
            text = text.replace(k, v)
        out.write_text(text, encoding="utf-8")
        created.append(out.relative_to(dest).as_posix())
    cfg = resolve({}, **{("core_dir" if args.layer == "core" else "personal_dir"): str(dest)})
    root = cfg.get(args.layer)
    if root is None:
        print("scaffold failed validation: " + "; ".join(cfg.notices), file=sys.stderr)
        return 1
    build(root)
    if args.git:
        if shutil.which("git") is None:
            print("git not found; skipping git init", file=sys.stderr)
        else:
            if not (dest / ".git").exists():
                subprocess.run(["git", "init", "-b", "main"], cwd=dest, check=True, capture_output=True)
            if args.remote:
                subprocess.run(["git", "remote", "add", "origin", args.remote], cwd=dest, check=False, capture_output=True)
    var = ENV_CORE if args.layer == "core" else ENV_PERSONAL
    print(f"{args.layer} KB ready at {dest} (created {len(created)}, kept {len(kept)} existing files)")
    print("Add to Claude settings.json:")
    print(json.dumps({"env": {var: str(dest)}}, indent=2))
    return 0


def _git(root_path: Path, *argv: str, run=subprocess.run):
    return run(["git", *argv], cwd=root_path, capture_output=True, text=True)


def visibility(root_path: Path, run=subprocess.run) -> str:
    """'public' | 'private' | 'unknown' for origin (never prints the URL)."""
    url = _git(root_path, "remote", "get-url", "origin", run=run)
    if url.returncode != 0:
        return "none"
    remote = url.stdout.strip()
    if "github.com" not in remote or shutil.which("gh") is None:
        return "unknown"
    res = run(["gh", "repo", "view", remote, "--json", "visibility", "-q", ".visibility"],
              capture_output=True, text=True)
    value = res.stdout.strip().lower() if res.returncode == 0 else ""
    return value if value in ("public", "private", "internal") else "unknown"


def cmd_sync(args, run=subprocess.run) -> int:
    cfg = _cfg(args)
    root = cfg.get(args.layer)
    if root is None:
        print(f"{args.layer} KB not configured", file=sys.stderr)
        return 1
    if _git(root.path, "rev-parse", "--is-inside-work-tree", run=run).returncode != 0:
        print(f"{args.layer} KB is not a git repository (opt in with: kbtool init {args.layer} <path> --git)", file=sys.stderr)
        return 1
    vis = visibility(root.path, run=run)
    if vis == "none":
        print("no 'origin' remote configured; nothing to sync", file=sys.stderr)
        return 1
    if vis == "public" and (args.layer == "personal" or not args.allow_public):
        print("refusing: remote is PUBLIC", file=sys.stderr)
        return 1
    if vis == "unknown" and not args.allow_unknown_visibility:
        print("refusing: cannot determine remote visibility (use --allow-unknown-visibility)", file=sys.stderr)
        return 1
    if has_errors(lint(cfg, (args.layer,))):
        print("refusing: lint errors; run `kbtool lint`", file=sys.stderr)
        return 1
    steps = [("add", "-A"), ("commit", "-m", args.message), ("pull", "--rebase"), ("push",)]
    if args.dry_run:
        print(f"dry-run ({args.layer}, remote visibility: {vis}): " + " | ".join("git " + " ".join(s) for s in steps))
        return 0
    if _git(root.path, "diff", "--cached", "--quiet", run=run).returncode == 0 and \
            _git(root.path, "status", "--porcelain", run=run).stdout.strip() == "":
        steps = [s for s in steps if s[0] != "commit" and s[0] != "add"]
    for step in steps:
        res = _git(root.path, *step, run=run)
        if res.returncode != 0 and step[0] == "commit" and "nothing to commit" in res.stdout:
            continue
        if res.returncode != 0:
            print(f"git {step[0]} failed: {(res.stderr or res.stdout).strip()}", file=sys.stderr)
            return 1
    print(f"{args.layer} synced (remote visibility: {vis})")
    return 0


# ---------------------------------------------------------------- parser


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kbtool", description="Knowledge base tooling")
    p.add_argument("--version", action="version", version=f"kbtool {__version__}")
    p.add_argument("--core-dir", help="override CLAUDE_KB_CORE_DIR")
    p.add_argument("--personal-dir", help="override CLAUDE_KB_PERSONAL_DIR")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="show resolved configuration").set_defaults(fn=cmd_doctor)

    s = sub.add_parser("reindex", help="rebuild index files")
    s.add_argument("--layer", choices=LAYERS)
    s.add_argument("--full", action="store_true")
    s.set_defaults(fn=cmd_reindex)

    s = sub.add_parser("lint", help="validate documents and index")
    s.add_argument("--layer", choices=LAYERS)
    s.add_argument("--strict", action="store_true", help="warnings fail too")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_lint)

    s = sub.add_parser("search", help="keyword search with link expansion")
    s.add_argument("query", nargs="+")
    s.add_argument("--domain")
    s.add_argument("--type", choices=TYPES)
    s.add_argument("--layer", choices=LAYERS)
    s.add_argument("--hops", type=int, default=0)
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--deprecated", action="store_true")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_search)

    s = sub.add_parser("get", help="print documents by id")
    s.add_argument("ids", nargs="+")
    s.set_defaults(fn=cmd_get)

    s = sub.add_parser("neighbors", help="list edges touching a document")
    s.add_argument("id")
    s.set_defaults(fn=cmd_neighbors)

    s = sub.add_parser("new", help="scaffold a document")
    s.add_argument("layer", choices=LAYERS)
    s.add_argument("id")
    s.add_argument("--title", required=True)
    s.add_argument("--summary", required=True)
    s.add_argument("--domain", required=True)
    s.add_argument("--type", choices=TYPES, default="concept")
    s.set_defaults(fn=cmd_new)

    s = sub.add_parser("init", help="scaffold a KB root")
    s.add_argument("layer", choices=LAYERS)
    s.add_argument("path")
    s.add_argument("--name")
    s.add_argument("--git", action="store_true", help="opt in: git init the directory")
    s.add_argument("--remote", help="with --git: add this as 'origin'")
    s.add_argument("--plugin-repo", default=DEFAULT_PLUGIN_REPO)
    s.add_argument("--plugin-ref", default=DEFAULT_PLUGIN_REF)
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("sync", help="commit, pull --rebase, push (opt-in)")
    s.add_argument("layer", choices=LAYERS)
    s.add_argument("--message", "-m", required=True)
    s.add_argument("--allow-public", action="store_true")
    s.add_argument("--allow-unknown-visibility", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_sync)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.fn(args)
