---
description: Show resolved KB configuration, document counts, and index freshness
allowed-tools: Bash
---

Run `python3 ${CLAUDE_PLUGIN_ROOT}/bin/kbtool doctor` and report the result. If a layer is "not available", explain which env var in Claude settings (`CLAUDE_KB_CORE_DIR` / `CLAUDE_KB_PERSONAL_DIR`) is missing or invalid, using the printed notes, and offer `/kb-init`.
