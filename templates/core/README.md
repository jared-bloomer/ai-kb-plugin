# {{NAME}} (core knowledge base)

Curated knowledge consumed by the [ai-kb plugin](https://github.com/{{PLUGIN_REPO}}).

- **Visibility:** keep this repository private.
- **License:** none. Content is curated from mixed sources and may not be original; do not redistribute.
- **Layout:** `kb.yml` (root marker), `domains.yml` (domain registry), `docs/` (documents, max 200 lines each, YAML frontmatter), `_index/` (generated; commit it).
- **Never commit** secrets, credentials, or personal data. CI and the plugin's write gate both scan for them.

## Use

1. Clone this repository anywhere.
2. In Claude `settings.json`: `{"env": {"CLAUDE_KB_CORE_DIR": "/path/to/this/clone"}}`
3. Install the plugin, then run `/kb-doctor` to verify.

Change content through the `kb-curator` agent, then review and commit with normal git. Rebuild the index with `kbtool reindex` (CI fails if `_index/` is stale).
