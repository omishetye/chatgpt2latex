# TeX safety model

LaTeX is a programming language, so conversation text cannot safely be copied into executable TeX without constraints.

## Strategy

Normal prose is escaped. Recognized math delimiters are parsed separately. Math commands are classified into safe symbols, syntax-aware commands, and blocked primitives.

### Safe symbol macros

Harmless zero-argument mathematical symbols can be allowed comprehensively, including the standard AMS symbol vocabulary.

### Syntax-aware commands

Commands such as `\\hspace{...}`, `\\xrightarrow{...}`, `\\frac{...}{...}`, and structured environments are accepted only when their argument form and context are valid.

### Blocked primitives

Commands that can alter TeX state, load files/packages, write files, invoke shell commands, redefine macros, or otherwise escape the rendering sandbox remain blocked.

## Failure behavior

If a math span is malformed or uses an unsupported/dangerous command, only that span falls back to literal readable source. The converter should not let one formula corrupt the rest of the document.
