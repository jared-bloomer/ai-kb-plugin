from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kbtool.paths import Config, resolve  # noqa: E402


def doc_text(id="doc-a", *, domains="[infra]", edges="", extra="", summary="A summary.", body="Body.\n", **over):
    meta = {
        "id": id, "title": id.replace("-", " ").title(), "summary": summary, "type": "concept",
        "domains": domains, "status": "stable", "updated": "2026-01-02", "tags": "[t1]",
    }
    meta.update(over)
    lines = [f"{k}: {v}" for k, v in meta.items() if v is not None]
    if edges:
        lines.append("edges:")
        lines += [f"  - {{rel: {r}, to: {t}}}" for r, t in edges]
    if extra:
        lines.append(extra)
    return "---\n" + "\n".join(lines) + "\n---\n" + body


def make_root(path: Path, layer: str, domains=("infra",)) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "kb.yml").write_text(f"kb_schema: 1\nlayer: {layer}\nname: {layer}-kb\n")
    dom = "domains:\n" + "".join(f"  - {{id: {d}, description: \"{d} desc\"}}\n" for d in domains)
    (path / "domains.yml").write_text(dom)
    (path / "docs").mkdir(exist_ok=True)
    return path


def write_doc(root: Path, id: str, sub="infra", **kw) -> Path:
    f = root / "docs" / sub / f"{id}.md"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(doc_text(id, **kw))
    return f


@dataclass
class KB:
    core: Path
    personal: Path
    env: dict

    def cfg(self, **extra) -> Config:
        return resolve({**self.env, **extra})


@pytest.fixture
def kb(tmp_path) -> KB:
    core = make_root(tmp_path / "core", "core")
    personal = make_root(tmp_path / "personal", "personal")
    env = {"CLAUDE_KB_CORE_DIR": str(core), "CLAUDE_KB_PERSONAL_DIR": str(personal)}
    return KB(core, personal, env)
