---
description: Scaffold a core or personal KB at a path you choose (optionally with git) and print the settings.json snippet
argument-hint: <core|personal> <absolute-path> [--git [--remote URL]]
allowed-tools: Bash
---

Arguments: `$ARGUMENTS`

1. If the layer or path is missing, ask the user for them. Never choose a location for them.
2. For `personal`, ask whether they want `git init` (and a remote). Default is no git; pass `--git` only if they opt in.
3. Run `python3 ${CLAUDE_PLUGIN_ROOT}/bin/kbtool init <layer> <path> [--git] [--remote <url>]`. Existing files are never overwritten.
4. Show the printed `settings.json` env snippet and tell the user to add it themselves (do not edit their settings unless they ask). Remind them that the change takes effect in a new session.
