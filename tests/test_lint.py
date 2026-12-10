from kbtool.indexer import build
from kbtool.lint import has_errors, lint
from tests.conftest import doc_text, write_doc


def issue_codes(issues, severity=None):
    return sorted(i.code for i in issues if severity in (None, i.severity))


def fresh(cfg):
    for r in cfg.roots():
        build(r)


def test_clean_kb(kb):
    write_doc(kb.core, "a-doc", edges=[("related", "b-doc")])
    write_doc(kb.core, "b-doc")
    cfg = kb.cfg(); fresh(cfg)
    assert lint(cfg) == [] and not has_errors([])


def test_stale_index_and_orphan_and_single_doc(kb):
    write_doc(kb.core, "a-doc"); write_doc(kb.core, "b-doc")
    cfg = kb.cfg()
    assert "stale-index" in issue_codes(lint(cfg, ("core",)))
    fresh(cfg)
    out = lint(cfg, ("core",))
    assert issue_codes(out) == ["orphan", "orphan"] and not has_errors(out)
    (kb.core / "docs" / "infra" / "b-doc.md").unlink(); build(cfg.core)
    assert lint(cfg, ("core",)) == []   # single doc is not an orphan


def test_duplicates_domains_edges_cycle(kb):
    write_doc(kb.core, "a-doc", edges=[("requires", "b-doc"), ("related", "ghost")], domains="[nope]")
    write_doc(kb.core, "b-doc", edges=[("requires", "a-doc")])
    (kb.core / "docs" / "infra" / "dup.md").write_text(doc_text("a-doc"))
    cfg = kb.cfg(); fresh(cfg)
    codes = issue_codes(lint(cfg, ("core",)), "error")
    assert {"duplicate-id", "unknown-domain", "broken-edge", "requires-cycle"} <= set(codes)


def test_secret_and_pii_by_layer(kb):
    write_doc(kb.core, "a-doc", body="mail me@example.com\nAKIAABCDEFGHIJKLMNOP\n")
    write_doc(kb.personal, "p-doc", body="mail me@example.com\n")
    cfg = kb.cfg(); fresh(cfg)
    core = lint(cfg, ("core",)); pers = lint(cfg, ("personal",))
    assert "secret" in issue_codes(core, "error") and "pii" in issue_codes(core, "warning")
    assert "pii" not in issue_codes(pers) and "secret" not in issue_codes(pers)


def test_personal_cross_layer(kb):
    write_doc(kb.core, "core-doc"); write_doc(kb.core, "core-two", edges=[("related", "core-doc")])
    write_doc(kb.personal, "mine", edges=[("related", "core-doc")], domains="[infra]")
    write_doc(kb.personal, "core-doc", sub="infra")                                 # collision
    write_doc(kb.personal, "ov-ok", overrides="core-two")
    write_doc(kb.personal, "ov-bad", overrides="ghost")
    cfg = kb.cfg(); fresh(cfg)
    codes = issue_codes(lint(cfg, ("personal",)), "error")
    assert "id-collision" in codes and "override-missing" in codes
    assert "broken-edge" not in codes and "unknown-domain" not in codes


def test_personal_without_core_has_broken_edge(kb):
    write_doc(kb.personal, "mine", edges=[("related", "core-doc")])
    cfg = kb.cfg(CLAUDE_KB_CORE_DIR=""); fresh(cfg)
    assert "broken-edge" in issue_codes(lint(cfg))


def test_core_rules_surface_through_scan(kb):
    write_doc(kb.core, "a-doc", sensitivity="private")
    cfg = kb.cfg(); fresh(cfg)
    assert "private-in-core" in issue_codes(lint(cfg, ("core",)))


def test_default_layers_and_missing_layer(kb):
    write_doc(kb.core, "a-doc")
    cfg = kb.cfg(CLAUDE_KB_PERSONAL_DIR="")
    fresh(cfg)
    assert lint(cfg) == []
