# Architecture

```
Claude Code session
  ├─ hooks (hooks/hooks.json → hooks/scripts/kbhook.py <event> → kbtool.hooks)
  │    SessionStart  → reindex stale writable layers, inject bootstrap + load:always docs
  │    PreToolUse    → write gate (Write/Edit/MultiEdit), shell guard (Bash)
  │    PostToolUse   → lint + incremental reindex after KB edits, feed issues back
  │    SubagentStop  → block kb-curator from finishing with lint errors / stale index
  ├─ agents: kb-librarian (read-only) , kb-curator (writes)
  └─ commands: /kb-init /kb-doctor /kb-lint /kb-reindex /kb-sync

kbtool (stdlib-only Python)
  paths.py      sole reader of CLAUDE_KB_* env; validates roots via kb.yml
  frontmatter.py strict YAML subset      schema.py  field rules
  indexer.py    index.jsonl/edges.jsonl/domains.json/manifest.json (deterministic)
  lint.py       schema, links, cycles, domains, secrets, freshness, cross-layer rules
  search.py     BM25 keyword + edge expansion; personal overrides hide core docs
  secrets.py    secret/PII patterns        context.py  bootstrap text
  hooks.py      pure handlers (payload, config) → JSON      cli.py  entrypoint
```

## Layers

Core and personal share one schema and tool path but live in separate roots (`kb.yml` marks each). Search merges both. Personal docs may link to core ids; core never links to personal. A personal doc with `overrides: <core-id>` replaces that core doc in results, and edges to the core id resolve to the override.

## Index

Per root, in `_index/`. Deterministic so a committed core index diffs cleanly and CI can verify freshness. Personal `_index/` is gitignored by the template. Hashes drive incremental rebuilds.

## Retrieval

Keyword (BM25 over title/id/tags/summary/domains) plus link expansion. Embeddings are deliberately out of scope for v1; the index format leaves room for them.

## Gate behaviour

Read-side hooks fail open (a broken KB never blocks a session). `pre_write` and `pre_bash` fail closed. The curator is recognised by `agent_type` matching `kb-curator` or `<plugin>:kb-curator`. If your Claude Code version does not populate `agent_type` for subagent tool calls, set `CLAUDE_KB_WRITE_GATE=validate`.
