import os

import pytest

from kbtool.paths import KBConfigError, expand, load_root, resolve
from tests.conftest import make_root


def test_expand_rules(monkeypatch, tmp_path):
    monkeypatch.setenv("KBX", str(tmp_path))
    assert expand("$KBX/sub") == tmp_path.resolve() / "sub"
    assert str(expand("~/x")).startswith(os.path.realpath(os.path.expanduser("~")))
    with pytest.raises(KBConfigError):
        expand("relative/path")


def test_load_root_errors(tmp_path):
    with pytest.raises(KBConfigError, match="does not exist"):
        load_root(str(tmp_path / "nope"), "core")
    with pytest.raises(KBConfigError, match="no kb.yml"):
        load_root(str(tmp_path), "core")
    (tmp_path / "kb.yml").write_text("a: [unterminated")
    with pytest.raises(KBConfigError, match="unreadable"):
        load_root(str(tmp_path), "core")
    (tmp_path / "kb.yml").write_text("kb_schema: 9\nlayer: core\n")
    with pytest.raises(KBConfigError, match="kb_schema"):
        load_root(str(tmp_path), "core")
    (tmp_path / "kb.yml").write_text("kb_schema: 1\nlayer: personal\n")
    with pytest.raises(KBConfigError, match="declares layer"):
        load_root(str(tmp_path), "core")


def test_resolve_ok(kb):
    cfg = kb.cfg()
    assert cfg.core.name == "core-kb" and cfg.personal.layer == "personal"
    assert cfg.write_gate == "curator" and not cfg.strict and cfg.notices == []
    assert cfg.get("core") is cfg.core and cfg.get("personal") is cfg.personal


def test_resolve_unset_and_invalid():
    cfg = resolve({"CLAUDE_KB_WRITE_GATE": "bogus", "CLAUDE_KB_STRICT": "1"})
    assert cfg.roots() == [] and cfg.write_gate == "curator" and cfg.strict
    assert len(cfg.notices) == 3
    cfg2 = resolve({"CLAUDE_KB_CORE_DIR": "/definitely/not/here"})
    assert cfg2.core is None and "does not exist" in cfg2.notices[0]


def test_overrides_and_flags(kb):
    cfg = resolve({}, core_dir=str(kb.core), personal_dir=str(kb.personal))
    assert cfg.core and cfg.personal
    ro = kb.cfg(CLAUDE_KB_CORE_WRITABLE="0", CLAUDE_KB_WRITE_GATE="validate")
    assert ro.core.writable is False and ro.personal.writable and ro.write_gate == "validate"


def test_nested_roots_rejected(tmp_path):
    core = make_root(tmp_path / "core", "core")
    inner = make_root(core / "inner", "personal")
    cfg = resolve({"CLAUDE_KB_CORE_DIR": str(core), "CLAUDE_KB_PERSONAL_DIR": str(inner)})
    assert cfg.personal is None and "nested" in cfg.notices[-1]
    same = resolve({"CLAUDE_KB_CORE_DIR": str(core), "CLAUDE_KB_PERSONAL_DIR": str(core)})
    assert same.core and same.personal is None or same.core is None


def test_classify_and_symlink(kb, tmp_path):
    cfg = kb.cfg()
    assert cfg.classify(kb.core / "docs" / "x.md") is cfg.core
    assert cfg.classify(kb.core) is cfg.core
    assert cfg.classify(tmp_path / "elsewhere.md") is None
    link = tmp_path / "link"
    link.symlink_to(kb.personal)
    assert cfg.classify(link / "docs" / "x.md") is cfg.personal
    assert cfg.classify("~/definitely-outside-kb") is None
