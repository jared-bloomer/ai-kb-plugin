from kbtool.indexer import build
from kbtool.search import expand, load_records, neighbors, search, tokens
from tests.conftest import write_doc


def setup(kb):
    write_doc(kb.core, "terraform-state", title="Terraform State", summary="Remote backends and locking",
              tags="[backend, locking]", edges=[("requires", "terraform-basics")])
    write_doc(kb.core, "terraform-basics", summary="Intro to terraform", edges=[("related", "ansible-intro")])
    write_doc(kb.core, "ansible-intro", sub="infra", summary="Ansible hosts", type="how-to")
    write_doc(kb.core, "old-thing", summary="terraform legacy", status="deprecated")
    write_doc(kb.personal, "my-notes", summary="my terraform notes", overrides="terraform-basics")
    cfg = kb.cfg()
    for r in cfg.roots():
        build(r)
    return cfg, load_records(cfg)


def test_ranking_and_filters(kb):
    cfg, recs = setup(kb)
    hits = search(recs, "terraform state locking")
    assert hits[0]["id"] == "terraform-state" and hits[0]["score"] > 0
    assert "old-thing" not in [h["id"] for h in hits]
    assert "old-thing" in [h["id"] for h in search(recs, "legacy", include_deprecated=True)]
    assert [h["id"] for h in search(recs, "ansible", doc_type="how-to")] == ["ansible-intro"]
    assert search(recs, "terraform", layer="personal")[0]["id"] == "my-notes"
    assert search(recs, "terraform", domain="nope") == []
    assert search(recs, "!!!") == [] and search([], "x") == []
    assert len(search(recs, "terraform", limit=1)) == 1


def test_personal_override_hides_core(kb):
    cfg, recs = setup(kb)
    ids = [(r["id"], r["layer"]) for r in recs]
    assert ("terraform-basics", "core") not in ids and ("my-notes", "personal") in ids


def test_neighbors_and_expand(kb):
    cfg, recs = setup(kb)
    n = neighbors(recs, "terraform-state")
    assert {"rel": "requires", "id": "my-notes", "direction": "out"} in n   # edge follows the override
    back = neighbors(recs, "my-notes")
    assert {"rel": "required-by", "id": "terraform-state", "direction": "in"} in back
    hits = search(recs, "ansible")
    assert expand(recs, hits, 0) == []
    out = expand(recs, search(recs, "locking"), 3)
    assert [(e["id"], e["via"]) for e in out] == [("my-notes", "requires terraform-state")]
    assert expand(recs, search(recs, "locking"), -5) == []
    assert neighbors(recs, "ghost") == []


def test_tokens():
    assert tokens("Hello, World-42!") == ["hello", "world", "42"]
