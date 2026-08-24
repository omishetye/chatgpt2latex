# Release checklist

1. Update `src/chatgpt2latex/__init__.py` version.
2. Update `project.version` in `pyproject.toml`.
3. Update `CHANGELOG.md` and README version references.
4. Run `python -m pytest -q`.
5. Build with `python -m build`.
6. Smoke-install the wheel in a clean virtual environment.
7. Tag the release, e.g. `git tag -a v0.4.14 -m "chatgpt2latex 0.4.14"`.
8. Push the tag: `git push origin v0.4.14`.
9. Create a GitHub Release from that tag and attach the wheel/source archive if desired.
