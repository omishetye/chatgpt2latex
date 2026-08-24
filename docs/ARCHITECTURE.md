# Architecture

`chatgpt2latex` deliberately separates preservation from presentation.

```text
public ChatGPT share URL
        |
        v
URL acquisition
        |
        +--> raw source bytes + hashes
        |
        v
structured conversation object
        |
        +--> source.json / archive (lossless)
        |
        v
active-branch + visibility filter
        |
        v
Markdown / math renderer
        |
        v
conversation.tex (reader-facing)
```

## Invariants

1. The public share source is archived before rendering.
2. Unknown structured fields are preserved in the archive.
3. Reader filtering never deletes source data.
4. `conversation.tex` contains only rendering material and small provenance metadata, not a full embedded JSON payload.
5. Chat-provided TeX is not blindly executed. Math is parsed and statically constrained.
6. The converter never requires or invokes a TeX engine.

## Main modules

- `urlsource.py`: public-share URL validation and acquisition.
- `source.py`: source parsing and source-shape helpers.
- `model.py`: conversation graph helpers and active-path behavior.
- `archive.py`: preservation, manifests, hashes, validation, and bundle layout.
- `latex.py`: Markdown/reader rendering and math sanitization.
- `style.py`: self-contained LaTeX reader-view preamble/macros.
- `cli.py`: `convert`, `build`, and `validate` commands.

## Reader-view policy

The reader view aims to resemble what a human sees in the shared ChatGPT transcript. It hides system/developer/tool plumbing, hidden nodes, intermediate analysis/commentary, and redacted plugin placeholders while preserving all of them in the source archive.
