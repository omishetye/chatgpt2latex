# chatgpt2latex 0.4.16 - compact reader view + comprehensive AMS symbols + real tables

`chatgpt2latex` converts a **public ChatGPT share link** into a losslessly archived, manually renderable LaTeX transcript.

## Quick start on Windows

The repository includes a self-bootstrapping Windows launcher. After downloading/extracting or cloning the repository, open PowerShell in the project folder and run:

```powershell
.\chatgpt2latex.cmd "https://chatgpt.com/share/YOUR-SHARE-ID"
```

If you omit `-o`, the output directory is automatically named from the ChatGPT conversation title. For example, a chat titled `Tensor Spherical Harmonics` produces:

```text
.\Tensor Spherical Harmonics\
```

The title is made filesystem-safe for Windows (forbidden path characters, reserved DOS names, trailing dots/spaces, and excessive length are handled automatically). If the share has no usable title, the fallback is `chatgpt-<share-id>`.

That is the recommended Windows workflow. On the **first run only**, the launcher:

1. finds Python 3;
2. creates a private `.venv` inside the repository;
3. installs `chatgpt2latex` and its Python dependencies into that environment;
4. runs the converter.

Subsequent runs reuse the environment automatically. You do **not** activate the venv and you do **not** call `.venv\Scripts\chatgpt2latex.exe` yourself.

To override the title-derived output folder:

```powershell
.\chatgpt2latex.cmd "https://chatgpt.com/share/YOUR-SHARE-ID" -o ".\my-chat"
```

You can also double-click `chatgpt2latex.cmd`. With no command-line arguments it prompts you to paste a public ChatGPT share URL.

If the package is already installed in a Python environment, the launcher-independent form is:

```powershell
py -m chatgpt2latex "https://chatgpt.com/share/YOUR-SHARE-ID" -o ".\my-chat"
```

### Manual developer installation

If you are modifying the source code and want direct control of the environment:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```



This repository is intentionally **public-share-only**. It does not authenticate to private ChatGPT chats and the converter itself never invokes a TeX engine.

The key design is now explicit:

```text
public ChatGPT share URL
        |
        +--> LOSSLESS ARCHIVE
        |      raw share-page bytes
        |      complete source.json
        |      every graph node / branch / tool message / metadata field
        |      SHA-256-validated source.json sidecar (not embedded in TeX)
        |
        +--> READER VIEW
               conversation.tex
               only the user-facing transcript
```


### Math symbol compatibility

Version 0.4.16 no longer adds ordinary AMS glyphs one at a time. The sanitizer contains a static allow-list mirroring every zero-argument symbol declared by the standard `amssymb` package, plus harmless `amsfonts` aliases. This includes symbols such as `\Box`, `\Diamond`, `\sqcup`, `\sqcap`, `\lesssim`, `\gtrsim`, `\rightsquigarrow`, `\blacktriangleleft`, `\nsubseteq`, `\therefore`, and `\checkmark`.

This broad compatibility applies to **symbol macros only**. Argument-taking commands such as `\overset{...}{...}`, `\xrightarrow{...}`, spacing commands, and alignment environments remain syntax-aware and explicitly validated so the sanitizer does not become an unrestricted TeX executor.


## Math rendering

Reader-visible math is now emitted as actual LaTeX math rather than monospace source. The converter recognizes:

```text
\( inline math \)
\[ display math \]
$ inline math $
$$ display math $$
```

The generated TeX loads `amsmath` and `amssymb`, so common ChatGPT output such as `aligned`, matrices, `\text{}`, `\boxed{}`, `\mathbb{}`, sums, integrals, Greek letters, subscripts, and superscripts renders normally.

The renderer recognizes display math at the **Markdown block level before paragraph splitting**, including the forms ChatGPT actually emits:

```text
\[
formula
\]

\[ formula

more formula \]
```

The second form is important: ChatGPT sometimes places math content on the same physical lines as `\[` and `\]`. CommonMark otherwise splits internal blank lines into separate paragraphs, causing literal `[`, `\Pi`, `\boxed`, and `]` text in the PDF. 0.4.16 captures both forms as one display-math object before Markdown can split them. It also handles a real ChatGPT edge case where a display opener is preceded by an ATX heading marker, for example `# \[ N^{(2)}_{\rm HH}...`. Without precedence over heading parsing, CommonMark turns the first equation line into a large bold heading and escapes the remaining TeX literally.

To preserve compile robustness, each math span is statically checked before it is emitted as executable TeX. Common LaTeX/AMS math is allowed. Dangerous primitives, unsupported environments/commands, or malformed spans are rendered literally instead of being allowed to break the entire document. The exact original source is preserved losslessly in `source.json` and the archive; it is no longer duplicated inside `conversation.tex`.

### Script alphabets and long equations

0.4.16 retains first-class support for `\mathscr`, which appears frequently in generating-function and representation-theory chats. The generated preamble uses the conventional `mathrsfs` package when it is installed and falls back to `\mathcal` if that optional package is absent, so `\mathscr` no longer forces the whole equation into literal fallback mode.

Display equations are also width-aware. They are typeset at their natural size first. If the resulting formula is wider than the current reader-message width, the renderer scales it **down only as much as necessary** to fit; short equations are never enlarged. This is particularly useful for long boxed expressions, which cannot be line-broken internally in a visually faithful way. The fit operation uses the standard LaTeX `graphicx` package.

If a future equation is rejected by the safety sanitizer, its literal diagnostic fallback is now fully line-breakable rather than one unbreakable monospaced run, preventing fallback source from spilling into the right margin.

### Legacy combinatorics and arrays

0.4.16 normalizes the Plain-TeX infix form `{a\choose b}` to the modern AMS-LaTeX form `\binom{a}{b}` before safety validation. This prevents older-paper notation copied by ChatGPT from dropping into literal fallback mode.

Math arrays are supported as genuine alignment environments, including common forms such as:

```tex
\begin{array}{c@{\quad}c}
  a & b \\ 
  c & d
\end{array}
```

The sanitizer preserves `&` and `\\` only while inside an alignment-capable math environment and accepts standard array helpers including `\hline`, `\cline`, and `\multicolumn`. This keeps array syntax executable without making ordinary prose alignment characters dangerous.

0.4.16 also accepts common AMS symbols and extensible-arrow constructs that appeared in real shared chats. In particular, `\checkmark` is rendered through `amssymb`, while `\xrightarrow{...}` and `\xleftarrow{...}` are accepted from `amsmath`. Tagged boxed arrays such as `\boxed{\begin{array}...\end{array}}\tag{22}` are routed through a true AMS display environment so the manual tag, row spacing (`\\[1mm]`), and extensible arrows all remain valid.


### Markdown tables

Markdown pipe tables are now rendered as genuine LaTeX tables rather than visually printing `|` separators. For example, a ChatGPT table like:

```text
| Sphere | TSH family | Explicit differential construction |
|---|---|---|
| \(S^3\) | \(T^{12}_{IJ}\) | \(\mathcal B^{12}_{IJ}[Y_{\ell\vec m}]\) |
```

is emitted as a real `tabular` with bold headers, horizontal rules, `&` cell alignment, and `\\` row breaks. Table column specifications are generated by the converter from the number of columns; chat content never controls the LaTeX table preamble.

Three-column tables use a reader-oriented width split that keeps the first two identifier columns compact and gives most of the page width to the explanatory/construction column. Cells are paragraph columns, so prose can wrap within the current chat-message width. The table width also accounts for `ChatMessage` indentation and the compact 12 mm page margins.

The generated preamble loads the standard `array` package for these paragraph-column definitions.

### Compact page geometry

The generated reader view now uses a **12 mm symmetric page margin** by default, implemented entirely with LaTeX kernel lengths (no `geometry` package dependency). This increases usable line width and reduces page count for long conversations. The setting is intentionally easy to edit in `conversation.tex`:

```tex
\ChatPageMargin=12mm
```

Display-equation width fitting uses the resulting `\linewidth`, so over-wide equations remain constrained to the tighter reader area.

## Lean TeX in 0.4.16

Earlier releases embedded a Base64 copy of the complete conversation JSON in TeX comments. That made `conversation.tex` unnecessarily large and forced TeX to scan data that could never affect the rendered document. 0.4.16 retains that lean-TeX behavior; the payload remains removed entirely.

The generated TeX now contains only:

- the reader-visible transcript;
- the rendering macros/preamble needed to typeset it;
- a few short provenance comments, including the `source.json` SHA-256.

The full conversation remains in `source.json` and the validated archive.

## Reader-view behavior

`conversation.tex` is now a **reader-facing transcript**, not a dump of every active-path node.

It renders:

- visible user turns as **You**
- final user-facing assistant answers as **ChatGPT**
- Markdown headings, emphasis, lists, tables, code, and ordinary text
- concise `[Image]`, `[Audio]`, `[Video]`, and `[Attachment: ...]` markers for visible multimodal inputs
- ChatGPT citation/UI markers in readable form instead of leaking their internal private-use serialization

It omits from the PDF/visible TeX body:

- `system` and `developer` messages
- all `tool` messages and plugin/tool results
- assistant tool calls addressed to recipients other than `all`
- assistant `analysis` and `commentary` channel messages
- `thoughts`, `reasoning_recap`, model/user editable context, execution output, browsing-display plumbing, and similar internal content types
- any message marked `metadata.is_visually_hidden_from_conversation = true`
- user-system/context messages marked `is_user_system_message`
- placeholders such as `The output of this plugin was redacted.`
- conversation IDs, node IDs, archive paths, branch-count notices, and validation/debug notes

**Nothing omitted from the reader view is deleted.** It remains in `source.json`, the archive, and raw-message sidecars. The full JSON is deliberately not embedded in `conversation.tex`.

## Scope

Supported:

- `https://chatgpt.com/share/<id>` public snapshots only
- exact source-page preservation
- complete structured conversation JSON preservation
- alternate graph branches and unknown metadata preservation
- clean reader-view TeX generation
- source-only integrity validation

Not supported:

- private `https://chatgpt.com/c/...` URLs
- authentication, browser automation, cookies, Playwright, browser profiles
- PDF compilation

The converter itself never invokes TeX and has no TeX runtime dependency.

## Python requirements

- Python 3.10+
- `requests>=2.31`
- `markdown-it-py>=3.0`

Firefox/Chrome are irrelevant to public-link conversion; the converter does not automate them.

## Windows installation

For repository users, no manual environment setup is required:

```powershell
.\chatgpt2latex.cmd "https://chatgpt.com/share/YOUR-SHARE-ID"
```

The launcher creates and manages `.venv` automatically. The only prerequisite is Python 3.10+ installed on Windows.

For a wheel installation, you can still use:

```powershell
py -m pip install --upgrade "C:\Users\YOURNAME\Downloads\chatgpt2latex-0.4.16-py3-none-any.whl"
py -m chatgpt2latex "https://chatgpt.com/share/YOUR-SHARE-ID"
```


## Convert a public chat

```powershell
chatgpt2latex `
  "https://chatgpt.com/share/6a88247c-5e54-83eb-968d-22a211307939" `
  -o "C:\ChatGPT-LaTeX\Tensor-Spherical-Harmonics"
```

Output:

```text
Tensor-Spherical-Harmonics/
├── conversation.tex       <- clean reader-facing transcript; self-contained
├── chatgpt-chat.sty       <- reference copy; conversation.tex does not require it
├── source.json            <- complete, unfiltered conversation object
├── render-assets/         <- archival sidecars; not required to compile
└── archive/
    ├── manifest.json
    ├── validation.json
    ├── source/
    └── conversations/
```

## Manual rendering

For a diagnostic compile:

```powershell
pdflatex -interaction=nonstopmode -halt-on-error conversation.tex
```

0.4.16 retains the compile-hardening introduced in 0.4.2:

- generated TeX source is ASCII-only
- no `fontspec`
- no `tcolorbox`
- no `fvextra`, `\Verb`, or `\VerbatimInput`
- no `hyperref` / `\href`
- no `ulem`
- no LaTeX `itemize`/`enumerate` nesting
- no `\section*{...}` moving arguments
- no compile-time reads from render sidecars
- no execution of chat-provided raw TeX/HTML

Common scientific Unicode is converted to classic TeX equivalents. Unknown Unicode is rendered conservatively as a visible code-point marker such as `[U+1F602]`; the exact original Unicode remains in the lossless source layer.

## Reader-view policy

The renderer first selects the conversation's **active branch**, then applies the visibility policy. In simplified form:

```text
show user message
  if not visually hidden / user-system context

show assistant message
  if not visually hidden
  and recipient is absent or "all"
  and channel is absent or "final"
  and content is not reasoning/context/tool plumbing

hide system / developer / tool messages
```

This intentionally favors the readable transcript over debugging traces. `analysis` and `commentary` are excluded because they are intermediate/internal rather than the final assistant answer.

## Fidelity model

There are deliberately two different guarantees:

1. **Lossless archive fidelity**: all supplied structured data is preserved and hash/round-trip validated.
2. **Reader-view fidelity**: the visible TeX approximates what a human sees as the conversational transcript rather than exposing backend plumbing.

That means a tool result can be absent from the PDF while still being exactly recoverable from the archive.

## Validate the archive

```powershell
chatgpt2latex validate "C:\ChatGPT-LaTeX\Tensor-Spherical-Harmonics\archive"
```

The manifest records the active-path node count, reader-visible node count, and how many active-path nodes were omitted by reader-view filtering.

## Lossless source location

The full conversation is **not embedded in `conversation.tex`**. This keeps TeX parsing and memory use proportional to the visible transcript rather than to the entire ChatGPT conversation graph.

The complete, unfiltered conversation object is stored directly beside the TeX file as:

```text
source.json
```

`conversation.tex` contains only a lightweight SHA-256 pointer comment such as:

```tex
% CG2L-LOSSLESS-SOURCE: source.json
% CG2L-SOURCE-SHA256: <sha256>
```

The archive validator verifies the sidecar bytes and semantic equality against the preserved acquisition source.

## Public-link-only behavior

A private URL fails before networking or output mutation:

```powershell
chatgpt2latex "https://chatgpt.com/c/PRIVATE-ID"
```

```text
Error: Only public ChatGPT share links are supported; expected https://chatgpt.com/share/<id>
```


## Math spacing safety

Version 0.4.16 supports fixed-dimension horizontal spacing inside math, including `\hspace{1em}`, `\hspace{6pt}`, and `\hspace*{-0.5em}`. The converter validates the dimension syntax before emitting executable TeX; macro-valued or otherwise arbitrary `\hspace` arguments fall back to literal source rather than executing.

## Repository documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — preservation/rendering architecture and invariants
- [`docs/SAFETY_MODEL.md`](docs/SAFETY_MODEL.md) — TeX sanitizer security model
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — development and pull-request rules
- [`SECURITY.md`](SECURITY.md) — vulnerability reporting and security boundary
- [`RELEASE_CHECKLIST.md`](RELEASE_CHECKLIST.md) — maintainer release steps

## License

MIT. See [`LICENSE`](LICENSE).

