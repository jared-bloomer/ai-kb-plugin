---
description: Validate KB documents, links, secrets, and index freshness
argument-hint: [--layer core|personal] [--strict]
allowed-tools: Bash
---

Run `python3 ${CLAUDE_PLUGIN_ROOT}/bin/kbtool lint $ARGUMENTS`. Summarise errors first, then warnings. Offer to delegate fixes to the kb-curator agent; do not edit KB files yourself.
