---
description: Opt-in git sync (commit, pull --rebase, push) for a KB layer that is a git repo
argument-hint: <core|personal>
allowed-tools: Bash
---

Layer: `$ARGUMENTS`

1. Run `python3 ${CLAUDE_PLUGIN_ROOT}/bin/kbtool sync <layer> -m "kb: sync" --dry-run` and show the user the plan and the remote visibility result.
2. Show `git -C <root> status --short` (root from `kbtool doctor`).
3. Ask the user to confirm and to approve or edit the commit message. Only then run the same command without `--dry-run`.
4. Never pass `--allow-public` or `--allow-unknown-visibility` unless the user explicitly asks for it in this conversation. A personal KB is never pushed to a public remote.
