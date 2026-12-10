# Security model

- **Separation is the main control.** The plugin repo is public and contains no KB content. The core KB is a separate private repository. The personal KB is a plain local directory with no remote unless you opt in. Keeping repositories apart limits blast radius; real protection comes from repository access control, not from locations being hard to guess.
- **No network access** in the plugin. `sync` runs `git` (and optionally `gh repo view`) only when you invoke `/kb-sync`.
- **Sync guard:** personal KB is never pushed to a public remote; core needs `--allow-public`; unknown visibility needs `--allow-unknown-visibility`. Lint must pass first. Remote URLs are never printed.
- **Secrets scanning** (AWS keys, private keys, GitHub/Slack/Anthropic tokens, JWTs, credential assignments) runs in lint, in the write gate, and in core CI. Matches never echo the secret. Email and private-IP findings are warnings in core only.
- **Write gate:** direct KB writes are denied unless made by kb-curator; content is validated before it lands; `_index/` is protected; `kb.yml` and `domains.yml` changes ask for confirmation; core can be forced read-only.
- **Shell guard is best effort**, a guard rail against accidents, not a sandbox. It tokenises the command and checks whether mutating verbs or output redirects target paths inside a KB root. It cannot see inside scripts or interpreters (`python -c`, `node -e`, a script file). Rely on repository permissions and review for real enforcement.
- Hooks canonicalise paths (symlinks resolved), treat payloads as untrusted, and never use a shell.
- Always-loaded personal docs are injected into the model context each session: keep them free of anything you would not paste into a prompt.
