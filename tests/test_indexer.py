import json

from kbtool.indexer import build, doc_files, edge_rows, is_fresh, load_domains, read_index, scan
from tests.conftest import doc_text, write_doc


def test_build_outputs_deterministic(kb):
    cfg = kb.cfg()
    write_doc(kb.core, "b-doc", edges=[("requires", "a-doc")])
    write_doc(kb.core, "a-doc")
    build(cfg.core)
    files = {n: (cfg.core.index_dir / n).read_text() for n in ("index.jsonl", "edges.jsonl", "domains.json", "manifest.json")}
    recs = [json.loads(line) for line in files["index.jsonl"].splitlines()]
    assert [r["id"] for r in recs] == ["a-doc", "b-doc"]
    assert recs[0]["layer"] == "core" and recs[0]["lines"] > 5 and recs[0]["load"] == "on-demand"
    edges = [json.loads(line) for line in files["edges.jsonl"].splitlines()]
    assert {(e["from"], e["rel"], e["to"], e["inferred"]) for e in edges} == {
        ("b-doc", "requires", "a-doc", False), ("a-doc", "required-by", "b-doc", True)}
    assert json.loads(files["domains.json"])["infra"]["docs"] == ["a-doc", "b-doc"]
    assert json.loads(files["manifest.json"])["count"] == 2
    build(cfg.core, full=True)
    assert {n: (cfg.core.index_dir / n).read_text() for n in files} == files


def test_incremental_reuses_and_freshness(kb):
    cfg = kb.cfg()
    f = write_doc(kb.core, "a-doc")
    assert not is_fresh(cfg.core)
    build(cfg.core)
    assert is_fresh(cfg.core)
    # tamper with cache: unchanged hash => reused record (title preserved from cache)
    idx = cfg.core.index_dir / "index.jsonl"
    rec = json.loads(idx.read_text()); rec["title"] = "Cached"; idx.write_text(json.dumps(rec) + "\n")
    assert scan(cfg.core, reuse=True).records[0]["title"] == "Cached"
    assert scan(cfg.core).records[0]["title"] == "A Doc"
    f.write_text(doc_text("a-doc", summary="changed"))
    assert not is_fresh(cfg.core)
    build(cfg.core)
    assert read_index(cfg.core)[0]["summary"] == "changed"


def test_invalid_docs_excluded_with_issues(kb):
    cfg = kb.cfg()
    write_doc(kb.core, "ok-doc")
    (kb.core / "docs" / "bad.md").write_text("no frontmatter")
    write_doc(kb.core, "schema-bad", type="nope")
    (kb.core / "docs" / "long.md").write_text("---\n" + "x: y\n" * 250 + "---\n")
    (kb.core / "docs" / "bin.md").write_bytes(b"\xff\xfe\x00bad")
    sc = scan(cfg.core)
    assert [r["id"] for r in sc.records] == ["ok-doc"]
    codes = {i.code for i in sc.issues}
    assert {"frontmatter", "schema", "line-limit"} <= codes


def test_duplicate_ids_first_wins(kb):
    cfg = kb.cfg()
    write_doc(kb.core, "same-id", sub="infra")
    write_doc(kb.core, "other", sub="infra")
    (kb.core / "docs" / "infra" / "other.md").write_text(doc_text("same-id"))
    build(cfg.core)
    assert [r["id"] for r in read_index(cfg.core)] == ["same-id"]


def test_read_index_corrupt_and_missing(kb):
    cfg = kb.cfg()
    assert read_index(cfg.core) == []
    cfg.core.index_dir.mkdir()
    (cfg.core.index_dir / "index.jsonl").write_text("{broken")
    assert read_index(cfg.core) == []


def test_doc_files_skips_symlinks_and_missing_dir(kb, tmp_path):
    cfg = kb.cfg()
    write_doc(kb.core, "a-doc")
    (kb.core / "docs" / "link.md").symlink_to(tmp_path / "outside.md")
    assert len(doc_files(cfg.core)) == 1
    (kb.core / "docs" / "infra" / "a-doc.md").unlink()
    import shutil; shutil.rmtree(kb.core / "docs")
    assert doc_files(cfg.core) == []


def test_domains_loading(kb):
    cfg = kb.cfg()
    doms, issues = load_domains(cfg.core)
    assert "infra" in doms and issues == []
    (kb.core / "domains.yml").write_text(
        "domains:\n  - {id: a}\n  - {id: a}\n  - {id: b, parent: zzz}\n  - {id: Bad Id}\n  - plain\n")
    _d, issues = load_domains(cfg.core)
    assert len(issues) == 4
    (kb.core / "domains.yml").write_text("other: 1\n")
    assert "single top-level" in load_domains(cfg.core)[1][0].message
    (kb.core / "domains.yml").write_text("domains: [unterminated")
    assert "cannot parse" in load_domains(cfg.core)[1][0].message
    (kb.core / "domains.yml").unlink()
    assert "missing" in load_domains(cfg.core)[1][0].message
    (kb.core / "domains.yml").write_text("# only comments\ndomains:\n")
    assert load_domains(cfg.core) == ({}, [])


def test_edge_rows_empty():
    assert edge_rows([]) == []
