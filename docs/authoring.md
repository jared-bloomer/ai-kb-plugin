# Authoring KB documents

Normally the **kb-curator** agent does this. To do it by hand: `kbtool new <layer> <id> --title ... --summary ... --domain ...`, edit, then `kbtool lint` and `kbtool reindex`.

## Rules

- Max 200 lines including frontmatter. Split with `part-of` edges.
- `summary` is what search shows (<= 200 chars): write it with the words a reader would search for. Use `tags` for synonyms.
- Every domain must exist in `domains.yml`. Add new domains deliberately.
- Edges: `requires` (must read first, acyclic), `part-of`, `related`, `supersedes`, `see-also`. Inverses are automatic.
- Replace, don't delete: set `status: deprecated` and add `supersedes` on the new doc.
- `load: always` (personal only) injects the doc body into every session; keep those docs short.
- Core docs must not contain secrets or `sensitivity: private`; personal-only facts belong in the personal layer.
- A line containing `kb-allow-secret` is exempt from the secret/PII scan (use for documented fake examples only).

## Frontmatter subset

Scalars, `[inline, lists]`, block lists, `{inline: maps}` inside lists, `#` comments. No nested block maps, anchors, or multi-line scalars. See specs/01.
