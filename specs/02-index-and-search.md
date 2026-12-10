# Spec 02: Index and search

## Index files (`<root>/_index/`)

All output is deterministic (sorted keys, sorted records, no timestamps) so committed indexes diff cleanly and CI can compare byte-for-byte.

| File | Content |
|---|---|
| `index.jsonl` | one JSON object per valid doc, sorted by `id`: `id, path (posix, relative to root), layer, title, summary, type, domains, tags, status, updated, lines, hash (sha256 of file bytes), load, edges:[{rel,to}]` |
| `edges.jsonl` | one object per edge: `{from, rel, to, inferred}`; inferred inverses included; sorted |
| `domains.json` | `{domain_id: {"description", "parent", "docs": [ids]}}` |
| `manifest.json` | `{"kb_schema":1, "count":N, "files": {path: hash}}` |

Docs that fail frontmatter/schema validation are excluded from the index and reported as errors by `lint`.
Incremental: records are reused when a file's hash is unchanged; `--full` rebuilds everything.
Fresh = a rebuild would produce identical manifest `files`; stale otherwise (including added/removed files).

## Search (keyword + links)

1. Tokenise query and fields on `[a-z0-9]+`, lowercase.
2. BM25 (k1=1.5, b=0.75) over a weighted bag: `title` x3, `id` x2, `tags` x2, `summary` x1, `domains` x1.
3. Filters: `--domain`, `--type`, `--layer`, `--status` (deprecated docs hidden unless requested).
4. Layers are searched together; the result carries `layer`. A personal doc whose `overrides` names a core id hides that core doc.
5. `--hops N` (default 0, max 3) expands from the top hits along edges (declared and inferred), adding neighbours with `via` info and no score.
6. Output is index data only (id, layer, title, summary, path). Bodies come from `get`.
