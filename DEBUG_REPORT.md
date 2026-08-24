# chatgpt2latex 0.4.15 verification notes

## Windows bootstrap simplification

- Added `chatgpt2latex.cmd`; first run creates `.venv`, installs the package, and forwards arguments through `python -m chatgpt2latex`.
- Added `src/chatgpt2latex/__main__.py`, so the package can be invoked without relying on a generated Windows console-script `.exe`.
- Added static launcher regression coverage plus a subprocess test for `python -m chatgpt2latex --help`.
- Full repository test suite: **44 passed**.
- Built wheel `chatgpt2latex-0.4.15-py3-none-any.whl` and smoke-tested its module entry point.
- GitHub Actions includes a Windows job that runs `chatgpt2latex.cmd --help` on a fresh checkout.

---

# chatgpt2latex 0.4.14 debug / regression report

## Scope of this release

This release consolidates two recurring reader-rendering problems:

1. valid AMS glyph commands were being rejected one by one by the math sanitizer; and
2. Markdown pipe tables were being flattened to text containing visible `|` separators rather than typeset as tables.

## Comprehensive AMS symbol policy

The sanitizer now carries a static list matching all 210 zero-argument `\DeclareMathSymbol`/`\DeclareMathDelimiter` entries in the standard TeX Live `amssymb.sty`, plus eight harmless zero-argument aliases/symbols from `amsfonts` (`\Box`, `\Diamond`, `\checkmark`, `\circledR`, `\dasharrow`, `\leadsto`, `\maltese`, `\yen`).

The resulting symbol set is accepted as inert math atoms. Representative regressions include:

```tex
A\sqcup B,\quad C\sqcap D,\quad \Box\,\Diamond,
x\lesssim y,\quad u\gtrsim v,\quad p\rightsquigarrow q,\quad X\nsubseteq Y.
```

This does **not** broadly allow all unknown commands. Commands that take arguments or control layout/state remain structurally validated. Existing restrictions on file I/O, macro definition, category-code changes, shell escape, and other stateful primitives are unchanged.

## Real Markdown tables

The old renderer emitted each row as paragraph text separated by `\textbar{}`. 0.4.14 emits genuine `tabular` syntax:

```tex
\begin{ChatMarkdownTable}{<trusted generated column spec>}
\textbf{Sphere} & \textbf{TSH family} & \textbf{Explicit differential construction}\\
\ChatTableHeaderRule{}
\ChatInlineMath{S^3} & \ChatInlineMath{T^{12}_{IJ}} & \ChatInlineMath{...}\\
...
\end{ChatMarkdownTable}
```

The column specification is generated solely from the column count. For three columns the width budget is 14% / 20% / 62%, with two 2% inter-column gaps. The total therefore stays exactly within the current reader-message width. The `array` package provides `p{...}` columns with `\raggedright\arraybackslash`, allowing prose to wrap naturally.

## Reported TSH table regression

A regression based on the supplied Sphere / TSH family / Explicit differential construction table was generated and compiled with:

```text
pdflatex -interaction=nonstopmode -halt-on-error conversation.tex
```

Result:

```text
exit code: 0
fatal TeX errors: 0
Overfull \hbox warnings: 0
```

The rendered page was visually inspected: headers and rows align as a real table, empty Sphere cells preserve grouping, and the long differential-construction column remains inside the compact reader margins.

## Tests

```text
42 passed
```

The Python converter still does not invoke TeX; pdfLaTeX is used only by release regression tests.
