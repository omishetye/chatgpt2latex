# Changelog

## 0.4.16

- When `-o/--output` is omitted, the default output folder now comes from the public conversation title instead of the share ID.
- Default title folders preserve Unicode while sanitizing Windows-forbidden characters, DOS device names, trailing dots/spaces, and excessive length; missing titles fall back to `chatgpt-<share-id>`.
- The title is obtained from the same single acquisition used to build the archive; the public share is not fetched twice.
- Prevent TeX control-word fusion around `\quad` and `\qquad` by emitting an explicit zero-width lexical terminator (`{}`).
- Recover the common malformed transcript form `\quads_a` as `\quad{} s_a` (and the analogous `\qquad` form) without rewriting longer command names such as `\quadratic`.
- Added a regression for the reported `\substack{s_1+\cdots+s_m=n\quads_a\in\{1,2\}}` expression and a real pdfLaTeX compile check.

## 0.4.15

- Added `chatgpt2latex.cmd`, a self-bootstrapping Windows launcher.
- First run automatically creates `.venv` and installs runtime dependencies.
- Normal Windows usage no longer requires venv activation or a generated `chatgpt2latex.exe` console launcher.
- Added `python -m chatgpt2latex` support via `__main__.py`.
- Added CI coverage for the Windows bootstrap launcher.

## 0.4.14

- Replaced one-off AMS glyph additions with a comprehensive static allow-list for every zero-argument symbol declared by the standard `amssymb` package, plus harmless `amsfonts` aliases such as `\Box`, `\Diamond`, `\leadsto`, and `\checkmark`.
- Standard symbols such as `\sqcup`, `\sqcap`, `\lesssim`, `\gtrsim`, `\rightsquigarrow`, `\blacktriangleleft`, and `\nsubseteq` now remain in real math mode without requiring future case-by-case patches.
- Argument-taking AMS commands and environments remain syntax-validated; the broad symbol compatibility does not turn unknown TeX into executable source.
- Replaced the old Markdown-table reader view (literal pipe-separated paragraphs) with genuine LaTeX `tabular` output.
- Markdown table headers are bold with rules, rows use real `&`/`\\` alignment, and column widths are generated from column count. Three-column tables reserve most width for the explanatory/construction column.
- Table width follows the current `ChatMessage` reader width and uses wrapped paragraph columns, preventing wide construction text from spilling beyond the compact 12 mm margins.
- Added `array` as a generated-TeX dependency for safe paragraph-column definitions; the Python converter still has no TeX runtime dependency.
- Added regressions for the reported TSH-family table, representative AMS symbols including `\Box`/`\sqcup`, and real pdfLaTeX compilation with no overfull-box warnings in the table case.
- Full test suite: 42 passing tests.

## 0.4.13

- Added compile-safe support for `\hspace{<dimension>}` and `\hspace*{<dimension>}` inside recognized math spans.
- Accepted fixed TeX dimensions include `pt`, `pc`, `in`, `bp`, `cm`, `mm`, `dd`, `cc`, `sp`, `em`, `ex`, and `mu`, including signed/decimal values such as `-0.5em`.
- `\hspace` arguments containing macros, arbitrary TeX, glue/stretch, or malformed dimensions are rejected to the existing literal-math fallback instead of being executed.
- Added a real pdfLaTeX regression for `\hspace{1em}`, `\hspace*{-0.5em}`, and `\hspace{6pt}`.

## 0.4.12

- Added `\checkmark` to the safe math vocabulary; it is supplied by the already-loaded `amssymb` package.
- Added AMS extensible arrows `\xrightarrow{...}` and `\xleftarrow{...}` to the safe math vocabulary.
- Added a regression for a four-column `array` containing `\checkmark`, `\operatorname`, vertical rules, and `\hline`.
- Added a regression mirroring a boxed `array` with `\xrightarrow`, `\mathscr`, `\\[1mm]` row spacing, Greek indices, and `\tag{22}`.
- Tagged displays continue to use the true AMS display path (`ChatDisplayMathRaw`) rather than the fit-to-width measurement box, preserving `\tag` semantics.
- Real pdfLaTeX smoke tests compile both reported patterns with no fatal errors or `Overfull \hbox` warnings.
- Full test suite: 37 passing tests.

## 0.4.11

- Normalize legacy Plain-TeX `{a\choose b}` forms to AMS `\binom{a}{b}` before math safety validation.
- Added explicit support for common math-array helpers: `\hline`, `\cline`, and `\multicolumn`.
- Preserve `&` and row-break `\\` semantics only inside alignment-capable math environments such as `array`, `aligned`, and matrix environments.
- Added a compact reader layout with a 12 mm symmetric page margin using only LaTeX kernel lengths; no `geometry` package dependency was introduced.
- Fit-to-width display math automatically follows the tighter `\linewidth`.
- Added real pdfLaTeX regressions for legacy `\choose`, compact margins, and an `array` containing `@{...}`, `\multicolumn`, row spacing, `&`, `\\`, `\hline`, and fractions.
- Full test suite: 35 passing tests.

## 0.4.10

- Added `\mathscr` to the safe math command set.
- Generated TeX uses `mathrsfs` when available; on minimal TeX installations `\mathscr{X}` degrades safely to `\mathcal{X}` instead of causing a compile failure.
- Added fit-to-width display math. Equations are measured at natural size and only over-wide displays are scaled down to the available reader-message width.
- Fit calculations account for the `ChatMessage` left/right indentation, not just the document `\linewidth`.
- Added `graphicx` as a generated-TeX dependency solely for conditional down-scaling of over-wide equations. The Python converter still does not invoke or depend on a TeX installation.
- Reworked rejected-math fallback rendering so literal source has break opportunities throughout and cannot create a single enormous overfull monospaced line.
- Preserved a raw AMS display path for constructs such as `split` and `\tag` that should not be measured in an inline math box.
- Added regressions based on the generating-function formulas containing `\mathscr P_{\ell,2}`, `\boxed`, derivatives, and a long total-trace expression.
- Added an overlong rejected-math regression to verify fallback source remains inside the margins.
- Full test suite: 32 passing tests, including real pdfLaTeX compilation and zero `Overfull \hbox` warnings for the new cases.

## 0.4.9

- Fixed display-math precedence for ChatGPT output of the form `# \[ ... \]`.
- Formula-prefixed ATX markers no longer become large/bold headings.

## 0.4.8

- Removed the complete JSON payload from generated `conversation.tex` files.
- `source.json` and the archive remain the lossless source of truth.
- Removed the obsolete `extract` CLI path for embedded TeX payloads.
