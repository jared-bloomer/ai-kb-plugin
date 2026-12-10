# {{NAME}} (personal knowledge base)

Personal layer for the ai-kb plugin. This is a plain directory, not a git repository.
Opt in to git yourself if you want history or a private remote: `kbtool init personal <path> --git [--remote URL]`.
`/kb-sync` refuses to push to a public remote.

Configure with `{"env": {"CLAUDE_KB_PERSONAL_DIR": "/path/to/this/directory"}}` in Claude `settings.json`.
Documents: `docs/`, max 200 lines, YAML frontmatter. `_index/` is generated and gitignored.
