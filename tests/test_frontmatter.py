import pytest

from kbtool.frontmatter import FrontmatterError, parse, parse_mapping, split


def test_scalars_and_types():
    m = parse_mapping("a: x\nb: 'q: z'\nc: \"w\"\nd: true\ne: false\nf: 42\ng: null\nh:\n")
    assert m == {"a": "x", "b": "q: z", "c": "w", "d": True, "e": False, "f": 42, "g": None, "h": None}


def test_comments_and_blank_lines():
    m = parse_mapping("# full\n\na: val # trailing\nb: '#kept'\n")
    assert m == {"a": "val", "b": "#kept"}


def test_inline_list_and_quotes():
    assert parse_mapping('t: [a, "b,c", \'d\']\ne: []')["t"] == ["a", "b,c", "d"]
    assert parse_mapping("e: []")["e"] == []


def test_block_list_and_inline_map_items():
    m = parse_mapping("tags:\n  - x\n  - y\nedges:\n  - {rel: requires, to: z}\n  - {rel: related, to: w}\n")
    assert m["tags"] == ["x", "y"]
    assert m["edges"][1] == {"rel": "related", "to": "w"}


def test_empty_key_stays_none_without_items():
    assert parse_mapping("domains:\n")["domains"] is None


@pytest.mark.parametrize("text", [
    "a: 1\na: 2",              # duplicate
    "  - orphan item",          # item with no key
    "a: 1\n  - x",              # item under a scalar key
    "a:\n  b: nested",          # nested map
    "not a mapping line",       # garbage
    "a: [1, 2",                 # unterminated flow
    "a: {k: v",                 # unterminated map
    "a: 'open",                 # unterminated quote
    "a: {nokey}",               # bad inline map entry
    "a: [x, 'y]",               # unbalanced quote
])
def test_rejects_unsupported(text):
    with pytest.raises(FrontmatterError):
        parse_mapping(text)


def test_split_and_parse():
    meta, body = parse("---\nid: a\n---\nhello\nworld")
    assert meta == {"id": "a"} and body == "hello\nworld"
    assert split("---\n---\n")[0] == ""


@pytest.mark.parametrize("text", ["", "no frontmatter", "---\nid: a\nno close"])
def test_split_errors(text):
    with pytest.raises(FrontmatterError):
        split(text)


def test_nested_flow_collections():
    m = parse_mapping("a: [{k: v, n: 1}, {k: w}]\nb: {x: [1, 2]}")
    assert m["a"] == [{"k": "v", "n": 1}, {"k": "w"}]
