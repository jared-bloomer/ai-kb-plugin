"""Strict YAML-subset frontmatter parser (see specs/01-document-schema.md)."""

from __future__ import annotations

import re

DELIM = "---"
_INT = re.compile(r"^-?\d+$")
_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:(?:\s+(.*)|$)")


class FrontmatterError(ValueError):
    """Raised for any construct outside the supported subset."""


def _strip_comment(s: str) -> str:
    """Drop a trailing ' # comment' from an unquoted value."""
    s = s.strip()
    if s[:1] in ('"', "'"):
        return s
    idx = s.find(" #")
    return s[:idx].rstrip() if idx != -1 else s


def _scalar(s: str):
    s = s.strip()
    if s == "" or s == "null" or s == "~":
        return None
    if s == "true":
        return True
    if s == "false":
        return False
    if _INT.match(s):
        return int(s)
    if s[0] in ('"', "'"):
        if len(s) < 2 or s[-1] != s[0]:
            raise FrontmatterError(f"unterminated quoted string: {s}")
        return s[1:-1]
    return s


def _split_top(s: str) -> list[str]:
    """Split on commas that are outside quotes and brackets."""
    parts, depth, quote, cur = [], 0, "", []
    for ch in s:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = ""
        elif ch in ('"', "'"):
            quote = ch
            cur.append(ch)
        elif ch in "[{":
            depth += 1
            cur.append(ch)
        elif ch in "]}":
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if quote or depth != 0:
        raise FrontmatterError(f"unbalanced quotes/brackets: {s}")
    tail = "".join(cur)
    if tail.strip() or parts:
        parts.append(tail)
    return parts


def _inline_map(s: str) -> dict:
    out: dict = {}
    for part in _split_top(s):
        m = _KEY.match(part.strip())
        if not m:
            raise FrontmatterError(f"bad inline map entry: {part.strip()}")
        out[m.group(1)] = _scalar(_strip_comment(m.group(2) or ""))
    return out


def _value(s: str):
    s = _strip_comment(s)
    if s.startswith("[") and s.endswith("]"):
        return [_value(p) for p in _split_top(s[1:-1])]
    if s.startswith("{") and s.endswith("}"):
        return _inline_map(s[1:-1])
    if s[:1] in "[{":
        raise FrontmatterError(f"unterminated flow collection: {s}")
    return _scalar(s)


def parse_mapping(text: str) -> dict:
    """Parse the strict subset from ``text`` into a dict."""
    meta: dict = {}
    open_key: str | None = None  # key whose block list may still receive items
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[0] in " \t":
            item = raw.strip()
            if not (item.startswith("- ") or item == "-"):
                raise FrontmatterError(f"unsupported indented line: {item}")
            if open_key is None:
                raise FrontmatterError(f"list item without a list key: {item}")
            if meta[open_key] is None:
                meta[open_key] = []
            meta[open_key].append(_value(item[1:].strip()))
            continue
        m = _KEY.match(raw)
        if not m:
            raise FrontmatterError(f"cannot parse line: {raw}")
        key, rest = m.group(1), m.group(2)
        if key in meta:
            raise FrontmatterError(f"duplicate key: {key}")
        if rest is None or _strip_comment(rest) == "":
            meta[key] = None
            open_key = key
        else:
            meta[key] = _value(rest)
            open_key = None
    return meta


def split(text: str) -> tuple[str, str]:
    """Return (frontmatter_text, body). Raises if there is no frontmatter block."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != DELIM:
        raise FrontmatterError("missing opening '---' on line 1")
    for i in range(1, len(lines)):
        if lines[i].strip() == DELIM:
            return "\n".join(lines[1:i]), "\n".join(lines[i + 1 :])
    raise FrontmatterError("missing closing '---'")


def parse(text: str) -> tuple[dict, str]:
    """Parse a whole document into (meta, body)."""
    fm, body = split(text)
    return parse_mapping(fm), body
