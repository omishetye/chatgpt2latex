# Contributing

Thanks for contributing to `chatgpt2latex`.

## Development setup

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Linux/macOS:

```bash
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
```

Run the test suite:

```bash
python -m pytest -q
```

Tests that require `pdflatex` skip automatically when no TeX engine is installed. The converter itself must remain independent of a TeX runtime.

## Pull-request expectations

- Preserve the public-share-only scope unless a proposal explicitly changes it.
- Do not weaken the lossless archive layer to simplify reader rendering.
- Add a regression test for every parser/sanitizer/rendering bug.
- Unknown or unsafe TeX must fail closed into a readable fallback rather than execute arbitrary commands.
- Keep generated `conversation.tex` lean; do not embed the full source JSON.
- Avoid adding a browser or LaTeX runtime dependency to the converter.

## Math sanitizer changes

When adding math support, prefer these categories:

1. harmless zero-argument symbol macros: add to the comprehensive safe-symbol vocabulary;
2. argument-taking commands: validate their argument grammar explicitly;
3. environments: validate allowed environment names and context;
4. stateful/file/network/shell primitives: keep blocked.

Do not solve an unsupported command by allowing arbitrary unknown control sequences.
