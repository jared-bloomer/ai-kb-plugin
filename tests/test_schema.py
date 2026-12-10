import pytest

from kbtool.schema import Issue, validate_meta

GOOD = {
    "id": "a-b", "title": "T", "summary": "S", "type": "concept", "domains": ["d"],
    "status": "draft", "updated": "2026-01-01",
}


def codes(meta, layer="personal"):
    return [m for _c, m in validate_meta(meta, layer)]


def test_valid_minimal():
    assert validate_meta(GOOD, "core") == []


def test_full_optional_valid():
    meta = {**GOOD, "tags": ["x-y"], "sources": ["u"], "load": "always", "sensitivity": "private",
            "overrides": "core-doc", "edges": [{"rel": "requires", "to": "other"}]}
    assert validate_meta(meta, "personal") == []


@pytest.mark.parametrize("key", list(GOOD))
def test_missing_required(key):
    meta = {k: v for k, v in GOOD.items() if k != key}
    assert any(f"'{key}'" in m for m in codes(meta))


@pytest.mark.parametrize("patch,needle", [
    ({"id": "Bad_Id"}, "kebab-case"),
    ({"summary": "x" * 201}, "max 200"),
    ({"type": "nope"}, "'type'"),
    ({"status": "nope"}, "'status'"),
    ({"updated": "2026-13-45"}, "ISO date"),
    ({"domains": "str"}, "list of non-empty"),
    ({"domains": []}, "non-empty list"),
    ({"tags": ["Bad Tag"]}, "kebab-case"),
    ({"tags": "x"}, "list of non-empty"),
    ({"load": "sometimes"}, "'load'"),
    ({"sensitivity": "secret"}, "'sensitivity'"),
    ({"overrides": "Bad"}, "'overrides'"),
    ({"edges": "x"}, "list of {rel, to}"),
    ({"edges": [{"rel": "requires"}]}, "exactly"),
    ({"edges": [{"rel": "bogus", "to": "x"}]}, "must be one of"),
    ({"edges": [{"rel": "requires", "to": "Bad Id"}]}, "not a valid id"),
    ({"edges": [{"rel": "requires", "to": "a-b"}]}, "itself"),
    ({"mystery": 1}, "unknown key"),
    ({"title": 5}, "must be a string"),
])
def test_invalid(patch, needle):
    assert any(needle in m for m in codes({**GOOD, **patch}))


def test_core_layer_rules():
    out = validate_meta({**GOOD, "sensitivity": "private", "load": "always", "overrides": "x"}, "core")
    assert {c for c, _ in out} == {"private-in-core", "load-always-in-core", "schema"}


def test_issue_render():
    assert "core:a.md:3" in Issue("core:a.md", "x", "m", "warning", 3).render()
    assert "core:a.md:" in Issue("core:a.md", "x", "m").render()
