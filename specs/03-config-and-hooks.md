# Spec 03: Configuration, hooks, agents

## Configuration (no defaults, no forced locations)

| Env var | Meaning |
|---|---|
| `CLAUDE_KB_CORE_DIR` | root of the core KB (any path) |
| `CLAUDE_KB_PERSONAL_DIR` | root of the personal KB (any path) |
| `CLAUDE_KB_CORE_WRITABLE` | `0` makes core read-only (default `1`) |
| `CLAUDE_KB_WRITE_GATE` | `curator` (default): only the kb-curator agent may write KB docs; `validate`: any agent may write but content is validated; `off`: no write gate |
| `CLAUDE_KB_STRICT` | `1`: read-side hook failures become blocking |

`~` and `$VARS` are expanded; the result must be absolute; it is `realpath`-resolved.
Each layer is optional. A root is valid only if it exists, contains `kb.yml` with the matching `layer`, and is not equal to or nested inside the other root. Invalid roots are reported and skipped, never fatal (unless STRICT).
CLI flags `--core-dir` / `--personal-dir` override env vars.
`kbtool/paths.py` is the only module that reads these variables.

## Hook gates

Read-side hooks fail open; write-side hooks fail closed.

| Event | Handler (`kbtool.hooks`, dispatched by `hooks/scripts/kbhook.py <name>`) | Behaviour |
|---|---|---|
| SessionStart (startup, resume, clear, compact) | `session_start` | resolve config; reindex stale writable layers; inject bootstrap context (KBTOOL command, layers, domains, `load: always` docs, size-capped); export `KBTOOL` via `CLAUDE_ENV_FILE` if available |
| PreToolUse Write/Edit/MultiEdit | `pre_write` | path outside any KB root: allow. Inside: deny `_index/` writes; `ask` for `kb.yml`/`domains.yml`; deny core when read-only; enforce write-gate mode; for `docs/**/*.md` validate the proposed full content (frontmatter, schema, 200 lines, secrets) |
| PreToolUse Bash | `pre_bash` | best-effort guard (not a security boundary). The command is tokenised (shlex); per simple command (split on `; && \|\| \| &`) it denies known mutating verbs (`rm mv cp tee touch mkdir sed -i git clean/reset ...`) and output redirects (`> >> 2> &>`) whose *path arguments* resolve (via `~`, `$VARS`, relative paths, `cd` tracking, symlinks) inside a KB root, plus `_index/` for everyone. Mentioning a KB path in reads, env assignments, `2>/dev/null` or `2>&1` is allowed; sibling directories sharing a name prefix are not KB paths. Unparseable commands fall back to a conservative substring check. Does not see inside scripts or interpreters (`python -c`, `node -e`) |
| PostToolUse Write/Edit/MultiEdit | `post_write` | on KB doc/domains change: lint the layer, reindex incrementally, feed issues back as context |
| SubagentStop | `subagent_stop` | for `kb-curator`: block stop while the layer has lint errors or a stale index (honours `stop_hook_active`) |

Hooks treat payload fields as untrusted: paths are canonicalised, symlink escapes rejected, no `shell=True`.

## Agents

- `kb-librarian`: read-only lookup via `kbtool search/get/neighbors`; cites ids; says so when nothing is found.
- `kb-curator`: intake, dedupe, layer choice, write valid docs, lint, reindex, report. Core writes go into the configured core clone; sharing is a git concern for the user.

Both learn the kbtool command and resolved roots from the SessionStart context; their prompts contain no paths.

## Personal sync (opt-in)

The personal KB is a plain directory by default. `kbtool init personal --git [--remote URL]` is opt-in. `kbtool sync` never runs implicitly; it refuses to push personal to a public remote and refuses to push anything when remote visibility cannot be determined unless `--allow-unknown-visibility` is given. Core push to a public remote needs `--allow-public`.

## Notes verified against Claude Code docs (2026-12)

- Hook payloads carry `agent_id`/`agent_type` when fired inside a subagent. The curator is matched on `(^|:)kb-curator$` to accept bare and plugin-scoped names.
- Plugin agents cannot define hooks in their own frontmatter, so all gates live in `hooks/hooks.json`.
- `${CLAUDE_PLUGIN_ROOT}` is not exported to the Bash tool; the SessionStart hook injects the absolute `KBTOOL` command (and exports `KBTOOL` through `CLAUDE_ENV_FILE`).
