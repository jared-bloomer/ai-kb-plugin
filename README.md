# ai-kb: layered knowledge base plugin for Claude Code

A Claude Code plugin that adds a **core** (shared, curated) and a **personal** (private) knowledge base, a librarian agent for lookups, a curator agent for writes, a CLI (`kbtool`) for indexing and linting, and hooks that gate every interaction with the KB.

This repository holds **tooling only**. KB content lives in separate repositories or directories that you clone or create anywhere.

| Piece | Where |
|---|---|
| Plugin (this repo, public, AGPL-3.0-or-later) | installed through the marketplace |
| Core KB (your private repo, no content shipped here) | any directory; `CLAUDE_KB_CORE_DIR` |
| Personal KB (plain directory; git is opt-in) | any directory; `CLAUDE_KB_PERSONAL_DIR` |

## Install

```
/plugin marketplace add Jared-Bloomer/ai-kb-plugin
/plugin install ai-kb@ai-kb-marketplace
```

Requires Python 3.12+ (developed and tested on 3.14) and `git`. No pip packages. `gh` is optional (used to check remote visibility before a sync).

## Configure (no default locations)

Create or clone your KBs anywhere, then point Claude at them in `settings.json` (user, project, or local scope):

```json
{
  "env": {
    "CLAUDE_KB_CORE_DIR": "/path/to/core-kb",
    "CLAUDE_KB_PERSONAL_DIR": "/path/to/personal-kb"
  }
}
```

Either variable may be omitted. `~` and `$VARS` are expanded. Scaffold new KBs with `/kb-init <core|personal> <path>`; it prints the snippet to paste. Check everything with `/kb-doctor`.

| Variable | Default | Meaning |
|---|---|---|
| `CLAUDE_KB_CORE_DIR` | unset | core KB root (needs `kb.yml` with `layer: core`) |
| `CLAUDE_KB_PERSONAL_DIR` | unset | personal KB root (`layer: personal`) |
| `CLAUDE_KB_CORE_WRITABLE` | `1` | `0` makes core read-only for every agent |
| `CLAUDE_KB_WRITE_GATE` | `curator` | `curator`: only kb-curator writes docs; `validate`: anyone may write but content is validated; `off` |
| `CLAUDE_KB_STRICT` | unset | `1`: read-side hook failures block instead of failing open |

## Use

- Ask questions normally; Claude delegates lookups to **kb-librarian** (search, follow links, cite ids).
- Ask Claude to remember or record something; it delegates to **kb-curator** (dedupe, choose layer, write, lint, reindex).
- Slash commands: `/kb-init`, `/kb-doctor`, `/kb-lint`, `/kb-reindex`, `/kb-sync`.
- CLI: `bin/kbtool {doctor,init,reindex,lint,search,get,neighbors,new,sync}`; the SessionStart hook tells Claude the exact path.

## Document format (summary)

Markdown under `<root>/docs/<domain>/<id>.md`, at most **200 lines**, YAML-subset frontmatter with `id, title, summary, type, domains, status, updated`, optional `tags, edges, load, ...`. Full rules: [specs/01-document-schema.md](specs/01-document-schema.md) and [docs/authoring.md](docs/authoring.md).

## More

[docs/architecture.md](docs/architecture.md) · [docs/security.md](docs/security.md) · [docs/development.md](docs/development.md) · [specs/](specs/)

## License

AGPL-3.0-or-later (see `LICENSE`). KB content repositories are separate and carry their own terms.
