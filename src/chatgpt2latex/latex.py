from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt

from .model import active_path_ids, reader_path_ids
from .style import STYLE_PREAMBLE
from .util import encode_text_lossless


# Text representations intentionally use ASCII TeX source. Known Unicode is
# rendered with standard TeX commands; everything else becomes \ChatUnicode{HEX}.
# The latter renders the scalar on Xe/LuaTeX and a visible U+ marker on pdfTeX.
_UNICODE_TEX: dict[int, str] = {
    0x00A0: r"~",
    0x00B0: r"\ensuremath{^{\circ}}",
    0x00B1: r"\ensuremath{\pm}",
    0x00B2: r"\ensuremath{^{2}}",
    0x00B3: r"\ensuremath{^{3}}",
    0x00B5: r"\ensuremath{\mu}",
    0x00B7: r"\ensuremath{\cdot}",
    0x00D7: r"\ensuremath{\times}",
    0x00F7: r"\ensuremath{\div}",
    0x0131: r"\i{}",
    0x0141: r"\L{}",
    0x0142: r"\l{}",
    0x0152: r"\OE{}",
    0x0153: r"\oe{}",
    0x00C6: r"\AE{}",
    0x00E6: r"\ae{}",
    0x00D8: r"\O{}",
    0x00F8: r"\o{}",
    0x00DF: r"\ss{}",
    0x2013: r"--",
    0x2014: r"---",
    0x2018: r"`",
    0x2019: r"'",
    0x201A: r",",
    0x201C: r"``",
    0x201D: r"''",
    0x201E: r",,",
    0x2020: r"\ensuremath{\dagger}",
    0x2021: r"\ensuremath{\ddagger}",
    0x2022: r"\ensuremath{\bullet}",
    0x2026: r"\ldots{}",
    0x2032: r"\ensuremath{^{\prime}}",
    0x2033: r"\ensuremath{^{\prime\prime}}",
    0x2044: r"/",
    0x2113: r"\ensuremath{\ell}",
    0x0127: r"\ensuremath{\hbar}",
    0x210F: r"\ensuremath{\hbar}",
    0x2126: r"\ensuremath{\Omega}",
    0x2190: r"\ensuremath{\leftarrow}",
    0x2191: r"\ensuremath{\uparrow}",
    0x2192: r"\ensuremath{\rightarrow}",
    0x2193: r"\ensuremath{\downarrow}",
    0x2194: r"\ensuremath{\leftrightarrow}",
    0x21D0: r"\ensuremath{\Leftarrow}",
    0x21D1: r"\ensuremath{\Uparrow}",
    0x21D2: r"\ensuremath{\Rightarrow}",
    0x21D3: r"\ensuremath{\Downarrow}",
    0x21D4: r"\ensuremath{\Leftrightarrow}",
    0x2200: r"\ensuremath{\forall}",
    0x2202: r"\ensuremath{\partial}",
    0x2203: r"\ensuremath{\exists}",
    0x2205: r"\ensuremath{\emptyset}",
    0x2207: r"\ensuremath{\nabla}",
    0x2208: r"\ensuremath{\in}",
    0x2209: r"\ensuremath{\not\in}",
    0x220B: r"\ensuremath{\ni}",
    0x220F: r"\ensuremath{\prod}",
    0x2211: r"\ensuremath{\sum}",
    0x2212: r"-",
    0x2213: r"\ensuremath{\mp}",
    0x2217: r"\ensuremath{\ast}",
    0x221A: r"\ensuremath{\sqrt{\vphantom{x}}}",
    0x221D: r"\ensuremath{\propto}",
    0x221E: r"\ensuremath{\infty}",
    0x2227: r"\ensuremath{\wedge}",
    0x2228: r"\ensuremath{\vee}",
    0x2229: r"\ensuremath{\cap}",
    0x222A: r"\ensuremath{\cup}",
    0x222B: r"\ensuremath{\int}",
    0x222C: r"\ensuremath{\int\!\int}",
    0x222D: r"\ensuremath{\int\!\int\!\int}",
    0x223C: r"\ensuremath{\sim}",
    0x2243: r"\ensuremath{\simeq}",
    0x2248: r"\ensuremath{\approx}",
    0x2260: r"\ensuremath{\neq}",
    0x2261: r"\ensuremath{\equiv}",
    0x2264: r"\ensuremath{\leq}",
    0x2265: r"\ensuremath{\geq}",
    0x226A: r"\ensuremath{\ll}",
    0x226B: r"\ensuremath{\gg}",
    0x2282: r"\ensuremath{\subset}",
    0x2283: r"\ensuremath{\supset}",
    0x2286: r"\ensuremath{\subseteq}",
    0x2287: r"\ensuremath{\supseteq}",
    0x2295: r"\ensuremath{\oplus}",
    0x2297: r"\ensuremath{\otimes}",
    0x22A5: r"\ensuremath{\perp}",
    0x22C5: r"\ensuremath{\cdot}",
    0x22C6: r"\ensuremath{\star}",
    0x27E8: r"\ensuremath{\langle}",
    0x27E9: r"\ensuremath{\rangle}",
}

# Greek letters.
_GREEK = {
    0x0393: r"\Gamma", 0x0394: r"\Delta", 0x0398: r"\Theta", 0x039B: r"\Lambda",
    0x039E: r"\Xi", 0x03A0: r"\Pi", 0x03A3: r"\Sigma", 0x03A6: r"\Phi",
    0x03A8: r"\Psi", 0x03A9: r"\Omega",
    0x03B1: r"\alpha", 0x03B2: r"\beta", 0x03B3: r"\gamma", 0x03B4: r"\delta",
    0x03B5: r"\epsilon", 0x03B6: r"\zeta", 0x03B7: r"\eta", 0x03B8: r"\theta",
    0x03B9: r"\iota", 0x03BA: r"\kappa", 0x03BB: r"\lambda", 0x03BC: r"\mu",
    0x03BD: r"\nu", 0x03BE: r"\xi", 0x03C0: r"\pi", 0x03C1: r"\rho",
    0x03C2: r"\varsigma", 0x03C3: r"\sigma", 0x03C4: r"\tau", 0x03C5: r"\upsilon",
    0x03C6: r"\phi", 0x03C7: r"\chi", 0x03C8: r"\psi", 0x03C9: r"\omega",
    0x03D1: r"\vartheta", 0x03D5: r"\varphi", 0x03D6: r"\varpi",
    0x03F1: r"\varrho", 0x03F5: r"\varepsilon",
}
_UNICODE_TEX.update({cp: rf"\ensuremath{{{macro}}}" for cp, macro in _GREEK.items()})

# Unicode subscript digits and superscript digits/signs.
for cp, digit in zip(range(0x2080, 0x208A), "0123456789"):
    _UNICODE_TEX[cp] = rf"\ensuremath{{_{{{digit}}}}}"
for cp, digit in {0x2070: "0", 0x00B9: "1", 0x00B2: "2", 0x00B3: "3", 0x2074: "4", 0x2075: "5", 0x2076: "6", 0x2077: "7", 0x2078: "8", 0x2079: "9"}.items():
    _UNICODE_TEX[cp] = rf"\ensuremath{{^{{{digit}}}}}"
_UNICODE_TEX.update({0x207A: r"\ensuremath{^{+}}", 0x207B: r"\ensuremath{^{-}}", 0x208A: r"\ensuremath{_{+}}", 0x208B: r"\ensuremath{_{-}}"})

_COMBINING_ACCENTS = {
    0x0300: "`", 0x0301: "'", 0x0302: "^", 0x0303: "~", 0x0304: "=",
    0x0306: "u", 0x0307: ".", 0x0308: '"', 0x030A: "r", 0x030B: "H",
    0x030C: "v", 0x0327: "c", 0x0328: "k",
}

_ASCII_REPL = {
    "\\": r"\ChatBackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&",
    "#": r"\#", "%": r"\%", "_": r"\_", "^": r"\ChatCaret{}", "~": r"\ChatTilde{}",
}


def _unicode_char_tex(ch: str) -> str:
    cp = ord(ch)
    if 0xD800 <= cp <= 0xDFFF:
        return rf"\ChatInvalidUnicode{{{cp:04X}}}"
    if cp in _UNICODE_TEX:
        return _UNICODE_TEX[cp]
    # Render precomposed Latin letters through classic TeX accents where possible.
    decomp = unicodedata.normalize("NFD", ch)
    if len(decomp) >= 2 and ord(decomp[0]) < 128 and decomp[0].isalpha():
        expr = decomp[0]
        ok = True
        for mark in decomp[1:]:
            accent = _COMBINING_ACCENTS.get(ord(mark))
            if accent is None:
                ok = False
                break
            expr = rf"\{accent}{{{expr}}}"
        if ok:
            return expr
    return rf"\ChatUnicode{{{cp:X}}}"


def _token_for_char(ch: str, *, literal: bool = False, metadata: bool = False) -> str:
    cp = ord(ch)
    if ch in "\r\n":
        if literal:
            return r"\ChatCodeEOL{}"
        return " " if metadata else r"\ChatHardBreak{}"
    if ch == "\t":
        return r"\ChatCodeTab{}" if literal else (" " if metadata else r"\ChatControl{09}")
    if cp < 32 or cp == 127:
        return rf"\ChatControl{{{cp:02X}}}"
    if ch == " " and literal:
        return r"\ChatCodeSpace{}"
    if cp < 128:
        return _ASCII_REPL.get(ch, ch)
    return _unicode_char_tex(ch)


def _join_source_wrapped(tokens: list[str], limit: int = 1200) -> str:
    # Break generated source lines with TeX comments so no rendered whitespace is
    # introduced. This also avoids TeX input-buffer failures on giant paragraphs.
    out: list[str] = []
    col = 0
    for token in tokens:
        if col and col + len(token) > limit:
            out.append("%\n")
            col = 0
        out.append(token)
        col += len(token)
    return "".join(out)


def tex_escape(text: str) -> str:
    return _join_source_wrapped([_token_for_char(ch) for ch in text])


def tex_escape_metadata(text: str) -> str:
    # Metadata is displayed in one paragraph; collapse all whitespace to avoid
    # accidental blank paragraphs inside command arguments.
    compact = " ".join(text.split())
    return _join_source_wrapped([_token_for_char(ch, metadata=True) for ch in compact])


def tex_literal(text: str) -> str:
    return _join_source_wrapped([_token_for_char(ch, literal=True) for ch in text])



# Complete zero-argument symbol vocabulary exported by the AMS symbol/font
# packages that the generated document already loads (amssymb -> amsfonts).
# These are safe math atoms: they take no user-controlled argument and cannot
# perform assignments, file I/O, macro definition, or other TeX side effects.
#
# Source for this static release list: the \DeclareMathSymbol/\DeclareMathDelimiter
# declarations in TeX Live's amssymb.sty, plus the zero-argument aliases/symbols
# defined by amsfonts.sty (Box, Diamond, leadsto, checkmark, etc.). Keeping the
# complete set here means ordinary AMS symbols do not need one-off sanitizer
# patches. Argument-taking AMS commands remain syntax-validated separately.
_AMS_ZERO_ARG_SYMBOLS = {
    'Bbbk', 'Box', 'Bumpeq', 'Cap', 'Cup', 'Diamond', 'Finv', 'Game',
    'Lleftarrow', 'Lsh', 'Rrightarrow', 'Rsh', 'Subset', 'Supset', 'Vdash', 'Vvdash',
    'angle', 'approxeq', 'backepsilon', 'backprime', 'backsim', 'backsimeq', 'barwedge', 'because',
    'beth', 'between', 'bigstar', 'blacklozenge', 'blacksquare', 'blacktriangle', 'blacktriangledown', 'blacktriangleleft',
    'blacktriangleright', 'boxdot', 'boxminus', 'boxplus', 'boxtimes', 'bumpeq', 'centerdot', 'checkmark',
    'circeq', 'circlearrowleft', 'circlearrowright', 'circledR', 'circledS', 'circledast', 'circledcirc', 'circleddash',
    'complement', 'curlyeqprec', 'curlyeqsucc', 'curlyvee', 'curlywedge', 'curvearrowleft', 'curvearrowright', 'daleth',
    'dasharrow', 'diagdown', 'diagup', 'digamma', 'divideontimes', 'doteqdot', 'dotplus', 'doublebarwedge',
    'downdownarrows', 'downharpoonleft', 'downharpoonright', 'eqcirc', 'eqsim', 'eqslantgtr', 'eqslantless', 'eth',
    'fallingdotseq', 'geqq', 'geqslant', 'ggg', 'gimel', 'gnapprox', 'gneq', 'gneqq',
    'gnsim', 'gtrapprox', 'gtrdot', 'gtreqless', 'gtreqqless', 'gtrless', 'gtrsim', 'gvertneqq',
    'hbar', 'hslash', 'intercal', 'leadsto', 'leftarrowtail', 'leftleftarrows', 'leftrightarrows', 'leftrightharpoons',
    'leftrightsquigarrow', 'leftthreetimes', 'leqq', 'leqslant', 'lessapprox', 'lessdot', 'lesseqgtr', 'lesseqqgtr',
    'lessgtr', 'lesssim', 'lll', 'lnapprox', 'lneq', 'lneqq', 'lnsim', 'looparrowleft',
    'looparrowright', 'lozenge', 'ltimes', 'lvertneqq', 'maltese', 'measuredangle', 'mho', 'multimap',
    'nLeftarrow', 'nLeftrightarrow', 'nRightarrow', 'nVDash', 'nVdash', 'ncong', 'nexists', 'ngeq',
    'ngeqq', 'ngeqslant', 'ngtr', 'nleftarrow', 'nleftrightarrow', 'nleq', 'nleqq', 'nleqslant',
    'nless', 'nmid', 'nparallel', 'nprec', 'npreceq', 'nrightarrow', 'nshortmid', 'nshortparallel',
    'nsim', 'nsubseteq', 'nsubseteqq', 'nsucc', 'nsucceq', 'nsupseteq', 'nsupseteqq', 'ntriangleleft',
    'ntrianglelefteq', 'ntriangleright', 'ntrianglerighteq', 'nvDash', 'nvdash', 'pitchfork', 'precapprox', 'preccurlyeq',
    'precnapprox', 'precneqq', 'precnsim', 'precsim', 'rightarrowtail', 'rightleftarrows', 'rightleftharpoons', 'rightrightarrows',
    'rightsquigarrow', 'rightthreetimes', 'risingdotseq', 'rtimes', 'shortmid', 'shortparallel', 'smallfrown', 'smallsetminus',
    'smallsmile', 'sphericalangle', 'sqsubset', 'sqsupset', 'square', 'subseteqq', 'subsetneq', 'subsetneqq',
    'succapprox', 'succcurlyeq', 'succnapprox', 'succneqq', 'succnsim', 'succsim', 'supseteqq', 'supsetneq',
    'supsetneqq', 'therefore', 'thickapprox', 'thicksim', 'triangledown', 'trianglelefteq', 'triangleq', 'trianglerighteq',
    'twoheadleftarrow', 'twoheadrightarrow', 'upharpoonleft', 'upharpoonright', 'upuparrows', 'vDash', 'varkappa', 'varnothing',
    'varpropto', 'varsubsetneq', 'varsubsetneqq', 'varsupsetneq', 'varsupsetneqq', 'vartriangle', 'vartriangleleft', 'vartriangleright',
    'veebar', 'yen',
}

# Common LaTeX/AMS commands accepted inside chat math.  The renderer executes
# math only inside a tightly bounded math context; unknown or structurally
# dangerous control sequences make that individual span fall back to literal
# source instead of risking a document-wide TeX failure.
_SAFE_MATH_COMMANDS = {
    # Fractions, roots, combinatorics, layout.
    "frac", "dfrac", "tfrac", "cfrac", "sqrt", "binom", "dbinom", "tbinom", "choose",
    "genfrac", "overset", "underset", "stackrel", "substack", "underbrace",
    "overbrace", "boxed", "phantom", "hphantom", "vphantom", "smash",
    # Array/alignment helpers used inside \begin{array}...\end{array}.
    "hline", "cline", "multicolumn",
    # Text/font commands commonly emitted by ChatGPT.
    "text", "textrm", "textsf", "texttt", "textnormal", "textbf", "textit",
    "mathrm", "mathbf", "mathit", "mathsf", "mathtt", "mathbb", "mathcal",
    "mathfrak", "mathscr", "boldsymbol",
    # Legacy TeX/AMS font switches still occur in older papers and ChatGPT output.
    # They are obsolete but harmless in math mode with the standard LaTeX/AMS stack.
    "rm", "bf", "it", "cal", "mit", "Bbb", "frak", "operatorname", "mathop", "mathrel", "mathbin", "mathord",
    "mathopen", "mathclose", "mathpunct", "mathinner",
    # Accents.
    "hat", "widehat", "check", "breve", "acute", "grave", "tilde", "widetilde",
    "bar", "vec", "dot", "ddot", "dddot", "ddddot", "overline", "underline",
    # Delimiter sizing / styles.
    "left", "right", "middle", "big", "Big", "bigg", "Bigg", "bigl", "bigr",
    "Bigl", "Bigr", "biggl", "biggr", "Biggl", "Biggr", "displaystyle",
    "textstyle", "scriptstyle", "scriptscriptstyle", "limits", "nolimits", "quad", "qquad",
    "enspace", "thinspace", "negthinspace",
    # Standard functions and operators.
    "sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan",
    "sinh", "cosh", "tanh", "coth", "log", "ln", "exp", "lim", "limsup",
    "liminf", "max", "min", "sup", "inf", "arg", "det", "dim", "gcd", "deg",
    "hom", "ker", "Pr", "mod", "bmod", "pmod", "pod", "diag", "Tr",
    # Large operators / calculus.
    "sum", "prod", "coprod", "int", "iint", "iiint", "iiiint", "oint", "bigcap",
    "bigcup", "bigsqcup", "bigvee", "bigwedge", "bigodot", "bigotimes", "bigoplus",
    "biguplus", "partial", "nabla", "infty",
    # Greek.
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta",
    "theta", "vartheta", "iota", "kappa", "lambda", "mu", "nu", "xi", "pi",
    "varpi", "rho", "varrho", "sigma", "varsigma", "tau", "upsilon", "phi",
    "varphi", "chi", "psi", "omega", "Gamma", "Delta", "Theta", "Lambda", "Xi",
    "Pi", "Sigma", "Upsilon", "Phi", "Psi", "Omega",
    # Relations / set theory.
    "le", "leq", "leqslant", "ge", "geq", "geqslant", "neq", "ne", "equiv",
    "approx", "simeq", "sim", "cong", "propto", "ll", "gg", "prec", "succ",
    "preceq", "succeq", "subset", "supset", "subseteq", "supseteq", "sqsubset",
    "sqsupset", "sqsubseteq", "sqsupseteq", "in", "ni", "notin", "owns", "perp",
    "parallel", "mid", "nmid", "models", "vdash", "dashv", "smile", "frown", "asymp",
    "lesssim", "gtrsim", "lessapprox", "gtrapprox", "doteq", "triangleq", "bowtie", "Join",
    # Logic / sets / binary symbols.
    "forall", "exists", "nexists", "neg", "lnot", "land", "lor", "wedge", "vee",
    "cap", "cup", "sqcap", "sqcup", "setminus", "smallsetminus", "emptyset", "varnothing", "aleph",
    "hbar", "ell", "imath", "jmath", "Re", "Im", "wp", "top", "bot", "angle",
    "triangle", "triangleleft", "triangleright", "therefore", "because", "checkmark",
    "pm", "mp", "times", "div", "cdot", "cdotp", "ast", "star", "circ", "bullet", "diamond",
    "not", "prime",
    "oplus", "ominus", "otimes", "oslash", "odot", "dagger", "ddagger", "amalg",
    # Arrows.
    "leftarrow", "rightarrow", "leftrightarrow", "Leftarrow", "Rightarrow",
    "Leftrightarrow", "longleftarrow", "longrightarrow", "longleftrightarrow",
    "Longleftarrow", "Longrightarrow", "Longleftrightarrow", "mapsto", "longmapsto",
    "hookleftarrow", "hookrightarrow", "leftharpoonup", "leftharpoondown",
    "overrightarrow", "overleftarrow", "overleftrightarrow", "underrightarrow", "underleftarrow",
    "rightharpoonup", "rightharpoondown", "rightleftharpoons", "leftrightharpoons",
    "uparrow", "downarrow", "updownarrow", "Uparrow", "Downarrow", "Updownarrow",
    "nearrow", "searrow", "swarrow", "nwarrow", "to", "gets", "xrightarrow", "xleftarrow",
    # Delimiters / dots.
    "langle", "rangle", "lvert", "rvert", "lVert", "rVert", "vert", "Vert",
    "lfloor", "rfloor", "lceil", "rceil", "backslash", "colon", "ldots", "cdots",
    "vdots", "ddots", "dots", "dotsb", "dotsc", "dotsi", "dotsm", "dotso",
    # AMS equation helper that is valid in our equation* display wrapper.
    "tag",
    # Small convenience macros defined in our preamble.
    "ket", "bra", "braket", "abs", "norm",
} | _AMS_ZERO_ARG_SYMBOLS

_SAFE_MATH_ENVS = {
    "aligned", "alignedat", "gathered", "split", "cases", "matrix", "pmatrix",
    "bmatrix", "Bmatrix", "vmatrix", "Vmatrix", "smallmatrix", "array", "subarray",
}
_ALIGNMENT_MATH_ENVS = {
    "aligned", "alignedat", "split", "cases", "matrix", "pmatrix", "bmatrix",
    "Bmatrix", "vmatrix", "Vmatrix", "smallmatrix", "array", "subarray",
}
_SAFE_HSPACE_RE = re.compile(
    r"(?P<star>\*)?\s*\{\s*(?P<dim>[+-]?(?:(?:\d+(?:\.\d*)?)|(?:\.\d+))\s*(?:pt|pc|in|bp|cm|mm|dd|cc|sp|em|ex|mu))\s*\}"
)


_BLOCKED_MATH_COMMANDS = {
    "input", "include", "includeonly", "usepackage", "documentclass", "begin_document",
    "write", "write18", "openout", "openin", "read", "closeout", "closein", "special",
    "directlua", "catcode", "csname", "endcsname", "def", "gdef", "edef", "xdef",
    "let", "futurelet", "newcommand", "renewcommand", "providecommand", "newenvironment",
    "renewenvironment", "loop", "repeat", "shipout", "everyjob", "everypar", "everymath",
    "errmessage", "message", "immediate", "afterassignment", "aftergroup",
}


def _unicode_math_tex(ch: str) -> str:
    """Return an ASCII TeX representation suitable *inside* math mode."""
    cp = ord(ch)
    if 0xD800 <= cp <= 0xDFFF:
        return rf"\text{{[INVALID-U+{cp:04X}]}}"
    mapped = _UNICODE_TEX.get(cp)
    if mapped:
        prefix = r"\ensuremath{"
        if mapped.startswith(prefix) and mapped.endswith("}"):
            return mapped[len(prefix):-1]
        return mapped
    if cp < 128:
        return ch
    # Preserve compile safety for characters that do not have a portable
    # pdfLaTeX math mapping. Their exact scalar remains in source.json.
    return rf"\text{{[U+{cp:X}]}}"


def _literal_math_fallback(raw: str) -> str:
    r"""Render rejected math as visibly literal, but always line-breakable.

    Earlier versions used ``\ChatCodeSpace`` (an unbreakable ``\hspace*``) for
    every source space, so one rejected equation could run far beyond the right
    margin.  This path deliberately inserts cheap break opportunities throughout
    the diagnostic source.  The exact original remains in source.json.
    """
    normalized = raw.replace("\r\n", "\n").replace("\r", "\n")
    out: list[str] = [r"\begin{ChatMathFallback}"]
    for ch in normalized:
        if ch in " \t":
            out.append(r"\ChatFallbackSpace{}")
            continue
        if ch == "\n":
            out.append(r"\ChatCodeEOL{}")
            continue
        out.append(_token_for_char(ch, literal=True))
        # A fallback is for diagnosis, so allowing a line break between source
        # glyphs is preferable to an overfull page. TeX only takes these breaks
        # when needed.
        out.append(r"\ChatFallbackBreak{}")
    out.append(r"\end{ChatMathFallback}")
    return _join_source_wrapped(out)



def _normalize_accidental_spacing_command_merges(source: str) -> str:
    r"""Repair TeX control-word fusion after ``\quad``/``\qquad``.

    TeX control words consume consecutive ASCII letters.  Consequently, if a
    transport/normalization step ever drops the separator in ``\quad s_a``, TeX
    sees the nonexistent command ``\quads`` rather than ``\quad`` followed by
    ``s_a``.  ChatGPT transcripts occasionally contain exactly this fused form.

    Repair only the narrow, unambiguous spacing-command case where ``quad`` or
    ``qquad`` is immediately followed by *one* identifier letter and then a
    non-letter boundary (``_``, ``^``, ``\\``, punctuation, end-of-string, ...).
    Longer alphabetic command names such as ``\quadratic`` are deliberately not
    rewritten.  The emitted empty group is a TeX lexical terminator and has no
    visual width in the emitted TeX: ``\quads_a`` -> ``\quad{} s_a``.
    """
    return re.sub(
        r"\\(qquad|quad)([A-Za-z])(?![A-Za-z@])",
        lambda m: "\\" + m.group(1) + " " + m.group(2),
        source,
    )


def _normalize_legacy_choose(source: str) -> str:
    r"""Rewrite braced Plain-TeX ``{a\choose b}`` forms to ``\binom{a}{b}``.

    ChatGPT sometimes reproduces equations from older literature using the
    Plain-TeX infix primitive ``\choose``.  AMS-LaTeX's ``\binom`` is the
    semantically equivalent modern form and is easier to validate/render.

    The rewriter is brace-aware and recursive, so nested groups are preserved.
    Unbraced ``\choose`` is left intact (and is separately allow-listed) rather
    than guessing at its intended grouping.
    """

    def command_at(text: str, i: int) -> tuple[str | None, int]:
        if i >= len(text) or text[i] != "\\" or i + 1 >= len(text):
            return None, i + 1
        j = i + 1
        if text[j].isalpha() or text[j] == "@":
            j += 1
            while j < len(text) and (text[j].isalpha() or text[j] == "@"):
                j += 1
            return text[i + 1:j], j
        return text[j], min(j + 1, len(text))

    def split_top_level_choose(text: str) -> tuple[str, str] | None:
        depth = 0
        i = 0
        found: tuple[int, int] | None = None
        while i < len(text):
            ch = text[i]
            if ch == "\\":
                name, j = command_at(text, i)
                if name == "choose" and depth == 0:
                    if found is not None:
                        return None  # ambiguous: multiple top-level infix choices
                    found = (i, j)
                i = j
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
            i += 1
        if found is None:
            return None
        a, b = found
        left = text[:a].strip()
        right = text[b:].strip()
        if not left or not right:
            return None
        return left, right

    def rewrite_segment(text: str) -> str:
        out: list[str] = []
        i = 0
        while i < len(text):
            ch = text[i]
            if ch == "\\":
                _, j = command_at(text, i)
                out.append(text[i:j])
                i = j
                continue
            if ch != "{":
                out.append(ch)
                i += 1
                continue

            # Find this group's matching closing brace while respecting nested
            # groups and escaped/control-sequence characters.
            depth = 1
            j = i + 1
            while j < len(text) and depth:
                if text[j] == "\\":
                    _, j2 = command_at(text, j)
                    j = j2
                    continue
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1

            if depth != 0:
                # Let the regular sanitizer report the unbalanced brace later.
                out.append(text[i:])
                break

            inner = rewrite_segment(text[i + 1:j])
            choose = split_top_level_choose(inner)
            if choose is None:
                out.append("{" + inner + "}")
            else:
                numerator, denominator = choose
                out.append(r"\binom{" + numerator + "}{" + denominator + "}")
            i = j + 1
        return "".join(out)

    return rewrite_segment(source)


def _sanitize_math_source(source: str) -> tuple[str | None, str | None]:
    """Convert one math payload to compile-safe ASCII TeX.

    Returns ``(tex, None)`` when the payload is safe to execute.  On malformed,
    unknown, or dangerous TeX, returns ``(None, reason)`` so only that span is
    rendered literally instead of making the whole document fail.
    """
    source = _normalize_accidental_spacing_command_merges(source)
    source = _normalize_legacy_choose(source)

    out: list[str] = []
    env_stack: list[str] = []
    brace_depth = 0
    i = 0
    n = len(source)

    while i < n:
        ch = source[i]
        cp = ord(ch)

        if ch == "\\":
            if i + 1 >= n:
                return None, "trailing backslash"
            nxt = source[i + 1]
            if nxt.isalpha() or nxt == "@":
                j = i + 2
                while j < n and (source[j].isalpha() or source[j] == "@"):
                    j += 1
                name = source[i + 1:j]
                lname = name.lower()
                if lname in _BLOCKED_MATH_COMMANDS or lname.startswith("pdf"):
                    return None, f"blocked command \\{name}"
                if name == "hspace":
                    # ``\hspace`` is a LaTeX kernel command and is useful in
                    # ChatGPT-generated arrays/equations, but unlike ordinary
                    # symbol commands it accepts a dimension.  Parse that
                    # dimension here instead of merely allow-listing the name,
                    # so constructs such as ``\hspace{\input{...}}`` never
                    # cross the safety boundary.  Supported units are fixed
                    # TeX dimensions; stretch/glue and macro-valued lengths are
                    # deliberately rejected.
                    m = _SAFE_HSPACE_RE.match(source, j)
                    if not m:
                        return None, r"unsafe or malformed \hspace length"
                    star = m.group("star") or ""
                    dim = re.sub(r"\s+", "", m.group("dim"))
                    out.append(r"\hspace" + star + "{" + dim + "}")
                    i = j + len(m.group(0))
                    continue
                if name in ("begin", "end"):
                    m = re.match(r"\{([A-Za-z*]+)\}", source[j:])
                    if not m:
                        return None, f"malformed \\{name}"
                    env = m.group(1)
                    if env not in _SAFE_MATH_ENVS:
                        return None, f"unsupported environment {env}"
                    if name == "begin":
                        env_stack.append(env)
                    else:
                        if not env_stack or env_stack[-1] != env:
                            return None, f"unbalanced environment {env}"
                        env_stack.pop()
                    out.append("\\" + name + "{" + env + "}")
                    i = j + len(m.group(0))
                    continue
                if name not in _SAFE_MATH_COMMANDS:
                    return None, f"unsupported command \\{name}"
                # TeX control words are letter-greedy.  Emit an explicit empty
                # group after spacing words so even a later whitespace-normalizer
                # cannot fuse ``\quad s_a`` into the invalid ``\quads_a``.
                if name in {"quad", "qquad"}:
                    out.append("\\" + name + "{}")
                else:
                    out.append("\\" + name)
                i = j
                continue

            # Safe single-character control symbols.  A raw \\ is a row break
            # only in an alignment-capable environment; elsewhere degrade it
            # to visible spacing rather than generating "no line to end".
            if nxt == "\\":
                if env_stack and env_stack[-1] in _ALIGNMENT_MATH_ENVS:
                    out.append(r"\\")
                else:
                    out.append(r"\quad{}")
                i += 2
                continue
            if nxt in ",;:! {}[]()|%#$&_":
                if nxt == "&" and not (env_stack and env_stack[-1] in _ALIGNMENT_MATH_ENVS):
                    out.append(r"\&")
                else:
                    out.append("\\" + nxt)
                i += 2
                continue
            return None, f"unsupported control symbol \\{nxt}"

        if ch == "{":
            brace_depth += 1
            out.append(ch)
        elif ch == "}":
            brace_depth -= 1
            if brace_depth < 0:
                return None, "unbalanced closing brace"
            out.append(ch)
        elif ch == "%":
            out.append(r"\%")
        elif ch == "#":
            out.append(r"\#")
        elif ch == "$":
            out.append(r"\$")
        elif ch == "&":
            out.append("&" if (env_stack and env_stack[-1] in _ALIGNMENT_MATH_ENVS) else r"\&")
        elif ch in "\r\n\t":
            out.append(" ")
        elif cp < 32 or cp == 127:
            out.append(rf"\text{{[CTRL-{cp:02X}]}}")
        elif cp >= 128:
            out.append(_unicode_math_tex(ch))
        else:
            out.append(ch)
        i += 1

    if brace_depth != 0:
        return None, "unbalanced braces"
    if env_stack:
        return None, "unclosed math environment"
    compact = "".join(out).strip()
    if "^^" in compact:
        return None, "TeX superscript escape sequence"
    if not compact:
        return None, "empty math span"
    # Catch the most common malformed script endings before TeX sees them.
    if re.search(r"(?:^|[^\\])[_^]\s*$", compact):
        return None, "dangling subscript/superscript"
    return _join_source_wrapped([compact]), None


def _render_math_token(tok) -> str:
    raw = (tok.meta or {}).get("raw", tok.content)
    sanitized, reason = _sanitize_math_source(tok.content)
    if sanitized is None:
        # Keep the fallback compile-safe, but embed a non-rendering diagnostic in
        # the TeX source so a rejected formula can be diagnosed immediately.
        note = r"\ChatMathFallbackReason{" + tex_escape_metadata(reason or "unknown reason") + "}"
        return note + _literal_math_fallback(raw)
    if tok.type == "chat_math_display":
        # ``split`` and ``\tag`` require a genuine AMS display and cannot be
        # measured in the fit-to-width lrbox used for ordinary displays.
        raw_display_required = (r"\begin{split}" in sanitized or r"\tag" in sanitized)
        env = "ChatDisplayMathRaw" if raw_display_required else "ChatDisplayMath"
        return f"\\begin{{{env}}}\n" + sanitized + f"\n\\end{{{env}}}"
    return r"\ChatInlineMath{" + sanitized + "}"


def _render_inline(children) -> str:
    out: list[str] = []
    # Track emitted formatting groups so pathological Markdown cannot overflow
    # TeX's grouping stack. Formatting deeper than this is flattened, not lost.
    fmt_stack: list[tuple[str, bool, str]] = []
    emitted_depth = 0
    max_format_depth = 24

    opens = {
        "strong_open": ("strong", r"{\bfseries ", "}"),
        "em_open": ("em", r"{\itshape ", "}"),
        "s_open": ("strike", r"{\itshape [struck: ", "]}"),
        "link_open": ("link", r"{\itshape ", "}"),
    }
    closes = {
        "strong_close": "strong", "em_close": "em", "s_close": "strike", "link_close": "link"
    }

    for tok in children or []:
        t = tok.type
        if t == "text":
            out.append(tex_escape(tok.content))
        elif t == "softbreak":
            out.append(r"\ChatSoftBreak{}")
        elif t == "hardbreak":
            out.append(r"\ChatHardBreak{}")
        elif t in opens:
            kind, opening, closing = opens[t]
            emit = emitted_depth < max_format_depth
            fmt_stack.append((kind, emit, closing))
            if emit:
                out.append(opening)
                emitted_depth += 1
        elif t in closes:
            if fmt_stack:
                kind, emit, closing = fmt_stack.pop()
                if emit:
                    out.append(closing)
                    emitted_depth = max(0, emitted_depth - 1)
        elif t == "code_inline":
            out.append(r"{\ttfamily " + tex_literal(tok.content.replace("\n", " ")) + "}")
        elif t == "image":
            alt = tok.content or "image"
            out.append(r"{\itshape [image: " + tex_escape(alt) + "]}")
        elif t in ("chat_math_inline", "chat_math_display"):
            out.append(_render_math_token(tok))
        elif t == "html_inline":
            out.append(r"{\ttfamily " + tex_literal(tok.content) + "}")
        else:
            if tok.content:
                out.append(tex_escape(tok.content))

    # Defensive close in case a malformed/custom token stream is unbalanced.
    while fmt_stack:
        _kind, emit, closing = fmt_stack.pop()
        if emit:
            out.append(closing)
    return "".join(out)


def _find_unescaped(src: str, needle: str, start: int, *, forbid_newline: bool = False) -> int:
    i = start
    while True:
        idx = src.find(needle, i)
        if idx < 0:
            return -1
        if forbid_newline and "\n" in src[start:idx]:
            return -1
        # A delimiter is escaped only when preceded by an odd run of backslashes.
        backslashes = 0
        k = idx - 1
        while k >= 0 and src[k] == "\\":
            backslashes += 1
            k -= 1
        if backslashes % 2 == 0:
            return idx
        i = idx + len(needle)


def _math_rule(state, silent: bool) -> bool:
    pos = state.pos
    src = state.src
    opener = closer = None
    display = False

    if src.startswith(r"\(", pos):
        opener, closer = r"\(", r"\)"
    elif src.startswith(r"\[", pos):
        opener, closer, display = r"\[", r"\]", True
    elif src.startswith("$$", pos):
        opener, closer, display = "$$", "$$", True
    elif src.startswith("$", pos):
        # CommonMark does not assign semantics to '$'.  Use conservative math
        # heuristics so currency such as '$5 and $10' remains ordinary text.
        if pos > 0 and src[pos - 1] == "\\":
            return False
        if pos + 1 >= len(src) or src[pos + 1].isspace() or src[pos + 1] == "$":
            return False
        opener, closer = "$", "$"
    else:
        return False

    content_start = pos + len(opener)
    end = _find_unescaped(src, closer, content_start, forbid_newline=(opener == "$"))
    if end < 0:
        return False
    content = src[content_start:end]
    if not content.strip():
        return False
    if opener == "$":
        if content[-1].isspace():
            return False
        after = src[end + 1:end + 2]
        if after and after.isdigit():
            return False

    if not silent:
        tok = state.push("chat_math_display" if display else "chat_math_inline", "", 0)
        tok.content = content
        tok.meta = {"raw": src[pos:end + len(closer)]}
    state.pos = end + len(closer)
    return True


def _math_block_rule(state, startLine: int, endLine: int, silent: bool) -> bool:
    r"""Recognize display math before CommonMark can split it at blank lines.

    ChatGPT emits several equivalent layouts, including all of these::

        \[
        x+y
        \]

        \[ x+y

        z+w \]

        $$ x+y

        z+w $$

    The older implementation only recognized the first form, where both
    delimiters occupied lines by themselves.  If the opening delimiter shared
    its line with the first formula (or the closing delimiter shared its line
    with the last formula), CommonMark split the internal blank lines first and
    the equation degraded to literal text.

    This rule accepts content on the delimiter lines. It also recognizes the
    ChatGPT/Markdown edge case ``# \[ ...`` (and 2--6 hash variants) before
    CommonMark can consume the hash prefix as a heading. Apart from that narrow
    ATX-prefix exception, the display opener must be the first non-indentation
    token on the block line. This keeps normal prose such as ``price is $$5``
    out of the display-math path.
    """
    if state.is_code_block(startLine):
        return False

    pos = state.bMarks[startLine] + state.tShift[startLine]
    maximum = state.eMarks[startLine]
    first_line = state.src[pos:maximum]

    # ChatGPT occasionally emits an ATX heading marker directly before a
    # display-math opener, e.g. ``# \[ ...``.  CommonMark would otherwise
    # consume the ``#`` first, turning the first equation line into an h1 and
    # leaving the remainder as escaped literal TeX.  When the heading payload
    # itself starts a display-math span, treat the heading marker as transport
    # noise and give display math precedence.  We intentionally recognize only
    # a valid ATX prefix (1--6 hashes followed by horizontal whitespace) and
    # only when the very next non-prefix token is a display opener.
    math_line = first_line
    heading_prefix = re.match(r"#{1,6}[ \t]+", math_line)
    if heading_prefix:
        math_line = math_line[heading_prefix.end():]

    if math_line.startswith(r"\["):
        opener, closer = r"\[", r"\]"
    elif math_line.startswith("$$"):
        opener = closer = "$$"
    else:
        return False

    first_payload = math_line[len(opener):]

    def split_closer(line: str) -> tuple[str, bool]:
        idx = _find_unescaped(line, closer, 0)
        if idx < 0:
            return line, False
        # Do not silently consume prose following a display closer.  Common
        # ChatGPT output places only whitespace after the closer; anything else
        # is left to ordinary Markdown handling.
        if line[idx + len(closer):].strip():
            return line, False
        return line[:idx], True

    first_content, closes_on_first = split_closer(first_payload)
    if closes_on_first and not first_content.strip():
        return False

    # This rule is also a paragraph terminator, so reporting success in silent
    # mode is important when the opener follows ordinary prose on the previous
    # line.
    if silent:
        return True

    lines: list[str] = []
    if first_content:
        lines.append(first_content)

    if closes_on_first:
        nextLine = startLine
        found = True
    else:
        nextLine = startLine + 1
        found = False
        while nextLine < endLine:
            lpos = state.bMarks[nextLine] + state.tShift[nextLine]
            lmax = state.eMarks[nextLine]
            line = state.src[lpos:lmax]
            content, closes_here = split_closer(line)
            if closes_here:
                if content:
                    lines.append(content)
                found = True
                break
            lines.append(line)
            nextLine += 1

    # An unmatched opener is ordinary Markdown text. Do not swallow the rest
    # of the document attempting to repair malformed source.
    if not found:
        return False

    state.line = nextLine + 1
    tok = state.push("chat_math_display", "", 0)
    tok.block = True
    tok.content = "\n".join(lines)
    tok.meta = {"raw": opener + tok.content + closer}
    tok.map = [startLine, state.line]
    return True


def _table_column_count(tokens, table_open_index: int) -> int:
    """Return the number of cells in the first Markdown table row."""
    in_row = False
    count = 0
    for tok in tokens[table_open_index + 1:]:
        if tok.type == "tr_open":
            in_row = True
            continue
        if not in_row:
            continue
        if tok.type in ("th_open", "td_open"):
            count += 1
            continue
        if tok.type == "tr_close":
            break
    return max(count, 1)


def _table_column_spec(columns: int) -> str:
    """Build a trusted, full-width paragraph-column specification.

    The generated specification contains no chat-controlled text.  A small
    explicit inter-column gap is included in the width budget, so the tabular
    stays inside ``ChatTableWidth`` without relying on tabularx or geometry.
    Three-column tables deliberately give the final column most of the space;
    this matches the common ChatGPT pattern ``label | family | explanation``.
    """
    columns = max(int(columns), 1)
    gap = 0.02
    if columns == 1:
        widths = [1.0]
    elif columns == 2:
        widths = [0.30, 0.68]  # + 0.02 gap = 1.00
    elif columns == 3:
        widths = [0.14, 0.20, 0.62]  # + 2 * 0.02 gaps = 1.00
    elif columns == 4:
        widths = [0.12, 0.16, 0.26, 0.40]  # + 3 * 0.02 gaps = 1.00
    else:
        remaining = 1.0 - gap * (columns - 1)
        width = max(remaining / columns, 0.03)
        widths = [width] * columns

    cell = r">{\raggedright\arraybackslash}p{%s\ChatTableWidth}"
    pieces = ["@{}"]
    for idx, width in enumerate(widths):
        # Four decimals is much more precision than TeX layout needs and keeps
        # generated source compact/deterministic.
        pieces.append(cell % f"{width:.4f}")
        if idx != len(widths) - 1:
            pieces.append(r"@{\hspace{0.0200\ChatTableWidth}}")
    pieces.append("@{}")
    return "".join(pieces)


def _heading_env(tag: str) -> str:
    return {"h1": "ChatHeadingOne", "h2": "ChatHeadingTwo", "h3": "ChatHeadingThree"}.get(tag, "ChatHeadingFour")


def render_markdown(markdown: str, scratch_dir: Path, prefix: str) -> str:
    md = MarkdownIt("commonmark", {"html": True, "linkify": False, "typographer": False})
    md.enable(["table", "strikethrough"])
    md.inline.ruler.before("escape", "chat_math", _math_rule)
    md.block.ruler.before("heading", "chat_math_block", _math_block_rule, {"alt": ["paragraph"]})
    tokens = md.parse(markdown)
    out: list[str] = []
    list_stack: list[dict[str, Any]] = []
    fence_i = 0
    table_cell_index = 0
    heading_stack: list[str] = []
    quote_depth = 0

    for token_index, tok in enumerate(tokens):
        t = tok.type
        if t == "paragraph_open":
            pass
        elif t == "paragraph_close":
            out.append("\n\n")
        elif t == "inline":
            out.append(_render_inline(tok.children))
        elif t == "chat_math_display":
            out.append(_render_math_token(tok))
            out.append("\n\n")
        elif t == "heading_open":
            env = _heading_env(tok.tag)
            heading_stack.append(env)
            out.append(r"\begin{" + env + "}\n")
        elif t == "heading_close":
            env = heading_stack.pop() if heading_stack else _heading_env(tok.tag)
            out.append("\n\\end{" + env + "}\n")
        elif t == "bullet_list_open":
            list_stack.append({"kind": "bullet", "next": 1})
        elif t == "bullet_list_close":
            if list_stack:
                list_stack.pop()
        elif t == "ordered_list_open":
            try:
                start = int(tok.attrGet("start") or 1)
            except (TypeError, ValueError):
                start = 1
            list_stack.append({"kind": "ordered", "next": start})
        elif t == "ordered_list_close":
            if list_stack:
                list_stack.pop()
        elif t == "list_item_open":
            depth = min(max(len(list_stack) - 1, 0) * 2, 12)
            marker = r"\ensuremath{\bullet}"
            if list_stack and list_stack[-1]["kind"] == "ordered":
                n = list_stack[-1]["next"]
                list_stack[-1]["next"] = n + 1
                marker = tex_escape_metadata(f"{n}.")
            out.append(r"\ChatListItem{" + str(depth) + "}{" + marker + "}")
        elif t == "list_item_close":
            out.append(r"\ChatListItemEnd{}" + "\n")
        elif t == "blockquote_open":
            quote_depth += 1
            indent = min(max(quote_depth - 1, 0) * 2, 12)
            out.append(r"\ChatQuoteStart{" + str(indent) + "}\n")
        elif t == "blockquote_close":
            out.append("\\ChatQuoteEnd{}\n")
            quote_depth = max(0, quote_depth - 1)
        elif t == "table_open":
            column_count = _table_column_count(tokens, token_index)
            out.append(
                "\\begin{ChatMarkdownTable}{"
                + _table_column_spec(column_count)
                + "}\n"
            )
        elif t == "table_close":
            out.append("\\end{ChatMarkdownTable}\n")
        elif t == "tr_open":
            table_cell_index = 0
        elif t == "tr_close":
            out.append(r"\\" + "\n")
        elif t == "th_open":
            if table_cell_index:
                out.append(" & ")
            out.append(r"\textbf{")
        elif t == "th_close":
            out.append("}")
            table_cell_index += 1
        elif t == "td_open":
            if table_cell_index:
                out.append(" & ")
        elif t == "td_close":
            table_cell_index += 1
        elif t == "thead_close":
            out.append("\\ChatTableHeaderRule{}\n")
        elif t in ("thead_open", "tbody_open", "tbody_close"):
            pass
        elif t in ("fence", "code_block"):
            fence_i += 1
            p = scratch_dir / f"{prefix}-code-{fence_i:04d}.txt"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(encode_text_lossless(tok.content))
            lang = (tok.info or "").strip().split()[0] if tok.info else ""
            out.append(r"\begin{ChatCodeBlock}{" + tex_escape_metadata(lang) + "}\n")
            out.append(tex_literal(tok.content))
            out.append("\n\\end{ChatCodeBlock}\n")
        elif t == "hr":
            out.append("\\ChatRule{}\n")
        elif t == "html_block":
            fence_i += 1
            p = scratch_dir / f"{prefix}-html-{fence_i:04d}.txt"
            p.write_bytes(encode_text_lossless(tok.content))
            out.append("\\begin{ChatLiteralBlock}\n")
            out.append(tex_literal(tok.content))
            out.append("\n\\end{ChatLiteralBlock}\n")
        else:
            if tok.content:
                out.append(tex_escape(tok.content))
    return "".join(out)


def _message_role(message: dict[str, Any]) -> str:
    author = message.get("author")
    if isinstance(author, dict) and isinstance(author.get("role"), str):
        return author["role"]
    return "unknown"


def _structured_literal(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=True, indent=2, sort_keys=False)


_CHATGPT_DISPLAY_MARKUP_RE = re.compile(r"\ue200([A-Za-z_]+)\ue202(.*?)\ue201", re.DOTALL)
_CHATGPT_MEMCITE_RE = re.compile(r"\ue200memcite\ue201")


def _clean_chatgpt_display_markup(text: str) -> str:
    """Turn ChatGPT private-use UI markers into readable transcript text.

    The exact original marker string remains in source.json and the lossless archive.
    This transformation affects only the reader-facing rendering.
    """
    text = _CHATGPT_MEMCITE_RE.sub("", text)

    def repl(match: re.Match[str]) -> str:
        kind = match.group(1).lower()
        payload = match.group(2)
        fields = payload.split("\ue202")
        if kind in {"cite", "filecite"}:
            return " [source]"
        if kind == "url":
            return fields[0].strip() if fields and fields[0].strip() else "[link]"
        if kind in {"image_group", "image"}:
            return "[Images]"
        if kind == "video":
            title = fields[0].strip() if fields else ""
            return f"[Video: {title}]" if title else "[Video]"
        if kind in {"navlist", "filenavlist"}:
            title = fields[0].strip() if fields else ""
            return f"[Sources: {title}]" if title else "[Sources]"
        if kind in {"entity", "product"}:
            try:
                value = json.loads(payload)
                if isinstance(value, list) and len(value) >= 2 and isinstance(value[1], str):
                    return value[1]
            except Exception:
                pass
            return "[item]"
        if kind == "products":
            return "[Products]"
        # Unknown UI widgets are not raw transcript prose. Keep a small visible
        # placeholder rather than exposing their internal serialization.
        return f"[{kind.replace('_', ' ')}]"

    return _CHATGPT_DISPLAY_MARKUP_RE.sub(repl, text)


def _reader_part(part: Any, scratch: Path, prefix: str, *, clean_ui_markup: bool = False) -> str:
    """Render one visible multimodal part without dumping internal JSON."""
    if isinstance(part, str):
        if clean_ui_markup:
            part = _clean_chatgpt_display_markup(part)
        return render_markdown(part, scratch, prefix) if part.strip() else ""
    if not isinstance(part, dict):
        return ""

    # Some multimodal payloads carry a directly displayable text field.
    for key in ("text", "caption"):
        value = part.get(key)
        if isinstance(value, str) and value.strip():
            if clean_ui_markup:
                value = _clean_chatgpt_display_markup(value)
            return render_markdown(value, scratch, prefix)

    ptype = str(part.get("content_type") or part.get("type") or "").lower()
    if "image" in ptype:
        return r"\ChatMediaPlaceholder{Image}"
    if "audio" in ptype:
        return r"\ChatMediaPlaceholder{Audio}"
    if "video" in ptype:
        return r"\ChatMediaPlaceholder{Video}"
    if "file" in ptype or "document" in ptype:
        return r"\ChatMediaPlaceholder{Attachment}"
    return ""


def _render_attachments(message: dict[str, Any]) -> str:
    metadata = message.get("metadata")
    if not isinstance(metadata, dict):
        return ""
    attachments = metadata.get("attachments")
    if not isinstance(attachments, list):
        return ""
    out: list[str] = []
    seen: set[str] = set()
    for attachment in attachments:
        if not isinstance(attachment, dict):
            continue
        name = attachment.get("name") or attachment.get("filename") or attachment.get("title")
        if not isinstance(name, str) or not name.strip():
            name = "Attachment"
        name = " ".join(name.split())
        if name in seen:
            continue
        seen.add(name)
        out.append(r"\ChatAttachment{" + tex_escape_metadata(name) + "}")
    return "\n".join(out)


def _render_reader_content(message: dict[str, Any], scratch: Path, prefix: str) -> str:
    """Render only user-facing content; all raw structures remain in source.json."""
    content = message.get("content")
    if not isinstance(content, dict):
        return ""
    chunks: list[str] = []
    clean_ui_markup = _message_role(message) == "assistant"
    parts = content.get("parts")
    if isinstance(parts, list):
        for i, part in enumerate(parts):
            rendered = _reader_part(part, scratch, f"{prefix}-part-{i:03d}", clean_ui_markup=clean_ui_markup)
            if rendered.strip():
                chunks.append(rendered)
    else:
        for key in ("text", "result"):
            value = content.get(key)
            if isinstance(value, str) and value.strip():
                if clean_ui_markup:
                    value = _clean_chatgpt_display_markup(value)
                chunks.append(render_markdown(value, scratch, f"{prefix}-{key}"))
                break
    attachment_text = _render_attachments(message)
    if attachment_text:
        chunks.append(attachment_text)
    return "\n\n".join(chunks)


def _render_content(message: dict[str, Any], scratch: Path, prefix: str) -> str:
    content = message.get("content")
    if not isinstance(content, dict):
        p = scratch / f"{prefix}-message.json"
        literal = _structured_literal(message)
        p.write_text(literal, encoding="utf-8")
        return "\\begin{ChatLiteralBlock}\n" + tex_literal(literal) + "\n\\end{ChatLiteralBlock}"
    parts = content.get("parts")
    ctype = content.get("content_type")
    if isinstance(parts, list):
        chunks = []
        for i, part in enumerate(parts):
            if isinstance(part, str):
                chunks.append(render_markdown(part, scratch, f"{prefix}-part-{i:03d}"))
            else:
                p = scratch / f"{prefix}-part-{i:03d}.json"
                literal = _structured_literal(part)
                p.write_text(literal, encoding="utf-8")
                chunks.append(
                    r"\ChatStructuredLabel{" + tex_escape_metadata(str(ctype or "structured")) + "}\n"
                    + "\\begin{ChatLiteralBlock}\n" + tex_literal(literal) + "\n\\end{ChatLiteralBlock}"
                )
        return "\n\n".join(chunks)
    p = scratch / f"{prefix}-content.json"
    literal = _structured_literal(content)
    p.write_text(literal, encoding="utf-8")
    return (
        r"\ChatStructuredLabel{" + tex_escape_metadata(str(ctype or "unknown")) + "}\n"
        + "\\begin{ChatLiteralBlock}\n" + tex_literal(literal) + "\n\\end{ChatLiteralBlock}"
    )



def render_conversation_tex(conversation: dict[str, Any], out_dir: Path, archive_rel_source: str, source_sha256: str) -> Path:
    title = str(conversation.get("title") or "Untitled conversation")
    mapping = conversation.get("mapping") if isinstance(conversation.get("mapping"), dict) else {}
    active = active_path_ids(conversation)
    if not active:
        active = [str(k) for k in mapping.keys()]
    visible = reader_path_ids(conversation)

    scratch = out_dir / "render-assets"
    scratch.mkdir(parents=True, exist_ok=True)
    body: list[str] = []
    for idx, node_id in enumerate(visible):
        node = mapping.get(node_id)
        if not isinstance(node, dict):
            continue
        message = node.get("message")
        if not isinstance(message, dict):
            continue
        role = _message_role(message)
        label = "You" if role == "user" else "ChatGPT"
        content = _render_reader_content(
            message,
            scratch,
            f"msg-{idx:04d}-{re.sub(r'[^A-Za-z0-9_-]', '_', str(node_id))[:32]}",
        )
        if not content.strip():
            continue
        body.append(r"\begin{ChatMessage}{" + tex_escape_metadata(label) + "}\n")
        body.append(content)
        body.append("\n\\end{ChatMessage}\n\n")

    if not body:
        body.append(r"\ChatEmptyConversation{No reader-visible user/assistant messages were found in this shared snapshot.}" + "\n")

    omitted_active = max(0, len(active) - len(visible))
    all_nodes = len(mapping)
    provenance_comments = (
        "% CG2L-RENDER-MODE: reader-view\n"
        + f"% CG2L-ACTIVE-PATH-NODES: {len(active)}\n"
        + f"% CG2L-READER-VISIBLE-NODES: {len(visible)}\n"
        + f"% CG2L-OMITTED-ACTIVE-NODES: {omitted_active}\n"
        + f"% CG2L-TOTAL-ARCHIVED-NODES: {all_nodes}\n"
        + "% CG2L-LOSSLESS-SOURCE: " + tex_escape_metadata(archive_rel_source).replace("%", "") + "\n"
    )
    # Keep only lightweight provenance comments in TeX. The complete lossless
    # conversation lives beside it in source.json and in the archive, never inside TeX.
    provenance_comments += "% CG2L-SOURCE-SHA256: " + source_sha256 + "\n"
    tex = (
        provenance_comments
        + "\\documentclass[11pt]{article}\n"
        + STYLE_PREAMBLE
        + "\n\\begin{document}\n"
        + "\\ChatTitle{" + tex_escape_metadata(title) + "}\n"
        + "".join(body)
        + "\\end{document}\n"
    )
    path = out_dir / "conversation.tex"
    path.write_text(tex, encoding="ascii")
    return path
