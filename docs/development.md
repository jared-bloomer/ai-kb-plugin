# Development

```
uv run --python 3.14 --with pytest --with pytest-cov python -m pytest   # coverage gate: 95%
uv run --python 3.14 --with ruff ruff check .
```

Method: specs first (`specs/`), tests first, then code. Update specs and docs in the same change as the code. The hook layer is exercised with captured payload shapes in `tests/test_hooks.py`.

Release: bump `kbtool.__version__` and `.claude-plugin/plugin.json`, tag `vX.Y.Z`. Core KB CI pins the plugin by tag (`kbtool init --plugin-ref`).
