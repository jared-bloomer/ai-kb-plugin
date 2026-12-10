from kbtool.context import ALWAYS_BUDGET, bootstrap, kbtool_command
from kbtool.indexer import build
from kbtool.paths import resolve
from tests.conftest import write_doc


def test_not_configured():
    text = bootstrap(resolve({}))
    assert "No knowledge base is configured" in text and "/kb-init" in text


def test_configured_summary(kb):
    write_doc(kb.core, "a-doc")
    cfg = kb.cfg(CLAUDE_KB_CORE_WRITABLE="0", CLAUDE_KB_PERSONAL_DIR="/nope")
    for r in cfg.roots():
        build(r)
    text = bootstrap(cfg, "CMD")
    assert "KBTOOL: CMD" in text and "infra(1)" in text and "read-only" in text and "Note:" in text
    assert kbtool_command().startswith("python3 ")


def test_always_budget_and_missing_files(kb):
    for i in range(8):
        write_doc(kb.personal, f"p{i}", load="always", body="x" * 900 + "\n")
    cfg = kb.cfg(); [build(r) for r in cfg.roots()]
    text = bootstrap(cfg)
    assert "omitted" in text and len(text) < ALWAYS_BUDGET + 3000
    (kb.personal / "docs" / "infra" / "p0.md").unlink()
    assert "Always-loaded" in bootstrap(cfg)           # stale index entry skipped silently


def test_no_domains_file(kb):
    write_doc(kb.core, "a-doc")
    cfg = kb.cfg(CLAUDE_KB_PERSONAL_DIR="")
    assert "none indexed" in bootstrap(cfg)
    build(cfg.core)
    (kb.core / "_index" / "domains.json").write_text("{}")
    assert "none yet" in bootstrap(cfg)
