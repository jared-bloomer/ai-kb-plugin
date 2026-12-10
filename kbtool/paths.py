"""KB root resolution. The only module that reads the CLAUDE_KB_* variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .frontmatter import FrontmatterError, parse_mapping

ENV_CORE = "CLAUDE_KB_CORE_DIR"
ENV_PERSONAL = "CLAUDE_KB_PERSONAL_DIR"
ENV_CORE_WRITABLE = "CLAUDE_KB_CORE_WRITABLE"
ENV_WRITE_GATE = "CLAUDE_KB_WRITE_GATE"
ENV_STRICT = "CLAUDE_KB_STRICT"
LAYERS = ("core", "personal")
WRITE_GATES = ("curator", "validate", "off")
KB_SCHEMA = 1


class KBConfigError(ValueError):
    """A configured root is unusable."""


@dataclass(frozen=True)
class Root:
    layer: str
    path: Path
    name: str
    writable: bool = True

    @property
    def docs(self) -> Path:
        return self.path / "docs"

    @property
    def index_dir(self) -> Path:
        return self.path / "_index"


@dataclass
class Config:
    core: Root | None = None
    personal: Root | None = None
    notices: list[str] = field(default_factory=list)
    write_gate: str = "curator"
    strict: bool = False

    def roots(self) -> list[Root]:
        return [r for r in (self.core, self.personal) if r is not None]

    def get(self, layer: str) -> Root | None:
        return self.core if layer == "core" else self.personal

    def classify(self, path: str | os.PathLike) -> Root | None:
        """Return the root containing ``path`` (symlinks resolved), else None."""
        real = Path(os.path.realpath(os.path.expanduser(str(path))))
        for root in self.roots():
            if real == root.path or root.path in real.parents:
                return root
        return None


def expand(raw: str) -> Path:
    expanded = os.path.expanduser(os.path.expandvars(raw.strip()))
    if not expanded or not os.path.isabs(expanded):
        raise KBConfigError(f"path must be absolute after expansion: '{raw}'")
    return Path(os.path.realpath(expanded))


def load_root(raw: str, expected_layer: str, *, writable: bool = True) -> Root:
    path = expand(raw)
    if not path.is_dir():
        raise KBConfigError(f"{expected_layer} KB directory does not exist: {path}")
    marker = path / "kb.yml"
    if not marker.is_file():
        raise KBConfigError(f"{path} has no kb.yml (run: kbtool init {expected_layer} {path})")
    try:
        meta = parse_mapping(marker.read_text(encoding="utf-8"))
    except (FrontmatterError, OSError, UnicodeDecodeError) as exc:
        raise KBConfigError(f"unreadable kb.yml in {path}: {exc}") from exc
    if meta.get("kb_schema") != KB_SCHEMA:
        raise KBConfigError(f"{path}/kb.yml: unsupported kb_schema {meta.get('kb_schema')!r}")
    if meta.get("layer") != expected_layer:
        raise KBConfigError(
            f"{path}/kb.yml declares layer '{meta.get('layer')}' but it is configured as {expected_layer}"
        )
    return Root(expected_layer, path, str(meta.get("name") or path.name), writable)


def resolve(env: dict | None = None, *, core_dir: str | None = None, personal_dir: str | None = None) -> Config:
    """Build a Config from env (or the overrides). Problems become notices, not exceptions."""
    env = os.environ if env is None else env
    cfg = Config()
    cfg.strict = env.get(ENV_STRICT) == "1"
    gate = env.get(ENV_WRITE_GATE, "curator")
    if gate not in WRITE_GATES:
        cfg.notices.append(f"{ENV_WRITE_GATE}='{gate}' is invalid; using 'curator'")
        gate = "curator"
    cfg.write_gate = gate
    core_writable = env.get(ENV_CORE_WRITABLE, "1") != "0"

    for layer, raw, writable in (
        ("core", core_dir or env.get(ENV_CORE), core_writable),
        ("personal", personal_dir or env.get(ENV_PERSONAL), True),
    ):
        if not raw:
            cfg.notices.append(f"{layer} KB not configured (set {ENV_CORE if layer == 'core' else ENV_PERSONAL})")
            continue
        try:
            setattr(cfg, layer, load_root(raw, layer, writable=writable))
        except KBConfigError as exc:
            cfg.notices.append(str(exc))

    if cfg.core and cfg.personal:
        a, b = cfg.core.path, cfg.personal.path
        if a == b or a in b.parents or b in a.parents:
            cfg.notices.append("core and personal KB roots must not be equal or nested; personal skipped")
            cfg.personal = None
    return cfg
