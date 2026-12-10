"""SessionStart bootstrap context."""

from __future__ import annotations

import json
from pathlib import Path

from .frontmatter import FrontmatterError, split
from .indexer import read_index
from .paths import ENV_CORE, ENV_PERSONAL, Config

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
ALWAYS_BUDGET = 6000


def kbtool_command() -> str:
    return f"python3 {PLUGIN_ROOT / 'bin' / 'kbtool'}"


def _domain_summary(root) -> str:
    f = root.index_dir / "domains.json"
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "none indexed"
    parts = [f"{d}({len(v['docs'])})" for d, v in sorted(data.items())]
    return ", ".join(parts) or "none yet"


def _always_docs(cfg: Config) -> str:
    chunks, used = [], 0
    for root in cfg.roots():
        for rec in read_index(root):
            if rec.get("load") != "always":
                continue
            try:
                _fm, body = split((root.path / rec["path"]).read_text(encoding="utf-8"))
            except (OSError, FrontmatterError):
                continue
            chunk = f"### {rec['title']} [{rec['id']}]\n{body.strip()}\n"
            if used + len(chunk) > ALWAYS_BUDGET:
                chunks.append(f"(further always-load docs omitted; budget {ALWAYS_BUDGET} chars)")
                return "\n".join(chunks)
            chunks.append(chunk)
            used += len(chunk)
    return "\n".join(chunks)


def bootstrap(cfg: Config, kbtool_cmd: str | None = None) -> str:
    cmd = kbtool_cmd or kbtool_command()
    if not cfg.roots():
        return (
            "[ai-kb] No knowledge base is configured. Set "
            f"{ENV_CORE} and/or {ENV_PERSONAL} in Claude settings `env`, then run /kb-init. "
            + " ".join(cfg.notices)
        )
    lines = ["[ai-kb] Knowledge base available.", f"KBTOOL: {cmd}"]
    for root in cfg.roots():
        n = len(read_index(root))
        mode = "writable" if root.writable else "read-only"
        lines.append(f"- {root.layer} KB '{root.name}' at {root.path}: {n} docs, {mode}. Domains: {_domain_summary(root)}")
    lines.append(
        "Look things up through the kb-librarian agent; add or change KB content only through the "
        "kb-curator agent. Do not edit KB files directly."
    )
    for note in cfg.notices:
        lines.append(f"Note: {note}")
    always = _always_docs(cfg)
    if always:
        lines += ["", "## Always-loaded personal context", always]
    return "\n".join(lines)
