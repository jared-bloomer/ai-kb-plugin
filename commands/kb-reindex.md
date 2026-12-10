---
description: Rebuild the KB index files (all layers or one)
argument-hint: [core|personal] [--full]
allowed-tools: Bash
---

Run `python3 ${CLAUDE_PLUGIN_ROOT}/bin/kbtool reindex` with the user's arguments (`$ARGUMENTS`; a layer must be passed as `--layer <layer>`). Report counts and any excluded documents.
