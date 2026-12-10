# ai-kb-plugin

Public Claude Code plugin (AGPL-3.0-or-later). Tooling only: never commit KB content, personal data, or secrets here.
- Specs first (`specs/`), tests first, 95% coverage gate. Python 3.12+ stdlib only (no runtime deps).
- Run: `uv run --python 3.14 --with pytest --with pytest-cov python -m pytest` and `--with ruff ruff check .`
- Keep README/docs/specs in sync with any behaviour change.
- Core KB content lives in a separate private repo; personal KB is a local directory (no remote by default).
