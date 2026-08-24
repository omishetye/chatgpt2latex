STYLE_PREAMBLE = r'''
% chatgpt2latex 0.4.14 reader-view portable rendering preamble.
% Deliberately minimal: no tcolorbox, hyperref, fancyvrb, ulem, fontspec, or
% geometry. AMS math is required for equations; graphicx is used only for
% fit-to-width scaling of over-wide display math.
\RequirePackage{amsmath}
\RequirePackage{amssymb}
\RequirePackage{array}
% graphicx is part of the standard LaTeX graphics bundle and is used only to
% shrink genuinely over-wide display equations to the available line width.
\RequirePackage{graphicx}
% ChatGPT frequently emits \mathscr. Prefer the conventional RSFS alphabet
% when present; fall back to \mathcal rather than making compilation fail on a
% minimal TeX installation.
\IfFileExists{mathrsfs.sty}{%
  \RequirePackage{mathrsfs}%
}{%
  \providecommand{\mathscr}[1]{\mathcal{#1}}%
}
\ifdefined\pdftexversion
  \RequirePackage[T1]{fontenc}
  \newcommand{\ChatUnicode}[1]{{\ttfamily[U+#1]}}
\else
  % Unknown Unicode is a visible code-point marker by default on every engine.
  % This prevents missing-glyph warning floods. Users who deliberately choose
  % a Unicode font may redefine \ChatUnicode to \char"#1\relax manually.
  \newcommand{\ChatUnicode}[1]{{\ttfamily[U+#1]}}
\fi
\newcommand{\ChatInvalidUnicode}[1]{{\ttfamily[INVALID-U+#1]}}
\newcommand{\ChatControl}[1]{{\ttfamily[CTRL-#1]}}
\newcommand{\ChatBackslash}{{\ttfamily\char92}}
\newcommand{\ChatCaret}{{\ttfamily\char94}}
\newcommand{\ChatTilde}{{\ttfamily\char126}}

% Compact reader geometry. Keep the document class paper size, but use a
% deliberately tight, symmetric printable margin so long chats use fewer pages.
% This is implemented with kernel lengths (no geometry package dependency).
% Users can change this single dimension in the generated TeX if desired.
\newdimen\ChatPageMargin
\ChatPageMargin=12mm
\setlength{\hoffset}{0pt}
\setlength{\voffset}{0pt}
\setlength{\oddsidemargin}{\dimexpr\ChatPageMargin-1in\relax}
\setlength{\evensidemargin}{\dimexpr\ChatPageMargin-1in\relax}
\setlength{\topmargin}{\dimexpr\ChatPageMargin-1in\relax}
\setlength{\headheight}{0pt}
\setlength{\headsep}{0pt}
\setlength{\footskip}{0pt}
\setlength{\textwidth}{\dimexpr\paperwidth-2\ChatPageMargin\relax}
\setlength{\textheight}{\dimexpr\paperheight-2\ChatPageMargin\relax}
\pagestyle{empty}

\setlength{\parindent}{0pt}
\setlength{\parskip}{4pt}
\emergencystretch=2em
\sloppy

\newcommand{\ChatTitle}[1]{%
  \par{\LARGE\bfseries #1\par}\vspace{12pt}}

% Reader view: only the display name and message body are visible. Node IDs,
% archive paths, branch counts, tool plumbing, and validation metadata live in
% comments/source.json rather than in the PDF.
\newenvironment{ChatMessage}[1]{%
  \par\bigskip
  {\large\bfseries #1\par}%
  \smallskip
  \begingroup\leftskip=0.8em\rightskip=0.8em
}{%
  \par\endgroup\medskip
}
\newcommand{\ChatMediaPlaceholder}[1]{\par\smallskip{\itshape[#1]}\par\smallskip}
\newcommand{\ChatAttachment}[1]{\par\smallskip{\itshape[Attachment: #1]}\par\smallskip}
\newcommand{\ChatEmptyConversation}[1]{\par\itshape #1\par}

% Headings are deliberately not LaTeX sectioning commands. This prevents
% arbitrary chat content from becoming a moving argument / PDF bookmark.
\newenvironment{ChatHeadingOne}{\par\medskip\begingroup\Large\bfseries}{\par\endgroup\smallskip}
\newenvironment{ChatHeadingTwo}{\par\medskip\begingroup\large\bfseries}{\par\endgroup\smallskip}
\newenvironment{ChatHeadingThree}{\par\medskip\begingroup\normalsize\bfseries}{\par\endgroup\smallskip}
\newenvironment{ChatHeadingFour}{\par\smallskip\begingroup\normalsize\bfseries}{\par\endgroup\smallskip}

\newcommand{\ChatInlineCode}[1]{{\ttfamily #1}}
\newcommand{\ChatLink}[1]{#1}
\newcommand{\ChatStrike}[1]{\textit{[struck: #1]}}
\newcommand{\ChatImageRef}[1]{\textit{[image: #1]}}
\newcommand{\ChatInlineMath}[1]{\(#1\)}
\newcommand{\ChatMathFallbackReason}[1]{}

% Display math is first typeset at its natural size. If it would exceed the
% current text width, it is scaled down just enough to fit. Short equations are
% never enlarged. The lrbox keeps the decision local and avoids overfull hboxes
% from long tensor/generating-function formulas.
\newsavebox{\ChatDisplayBox}
\newdimen\ChatDisplayWidth
\newenvironment{ChatDisplayMath}{%
  \par\medskip
  \begin{lrbox}{\ChatDisplayBox}%
  \(\displaystyle
}{%
  \)\end{lrbox}%
  % ChatMessage uses left/right skips rather than changing \linewidth, so take
  % those skips out explicitly before fitting the display.
  \ChatDisplayWidth=\linewidth
  \advance\ChatDisplayWidth by -\leftskip
  \advance\ChatDisplayWidth by -\rightskip
  \noindent\makebox[\ChatDisplayWidth][c]{%
    \ifdim\wd\ChatDisplayBox>\ChatDisplayWidth
      \resizebox{\ChatDisplayWidth}{!}{\usebox{\ChatDisplayBox}}%
    \else
      \usebox{\ChatDisplayBox}%
    \fi
  }%
  \par\medskip
}
% Some AMS constructs (notably split/tag) require a true display environment
% and cannot be measured safely in an lrbox. The renderer routes only those
% exceptional spans here.
\newenvironment{ChatDisplayMathRaw}{\begin{equation*}\displaystyle}{\end{equation*}}

% Literal fallback is diagnostic, not the preferred rendering path. It must
% still remain inside the margins even for a long rejected equation.
\newcommand{\ChatFallbackSpace}{\hskip0.52em plus0.08em minus0.04em\penalty0\relax}
\newcommand{\ChatFallbackBreak}{\penalty0\hskip0pt\relax}
\newenvironment{ChatMathFallback}{%
  \par\smallskip\begingroup\small\ttfamily\raggedright\parindent=0pt\parskip=0pt\noindent
}{%
  \par\endgroup\smallskip
}
% Compile-safe fallbacks/convenience macros used by the generated math layer.
\providecommand{\ket}[1]{\left|#1\right\rangle}
\providecommand{\bra}[1]{\left\langle#1\right|}
\providecommand{\braket}[2]{\left\langle#1\middle|#2\right\rangle}
\providecommand{\abs}[1]{\left|#1\right|}
\providecommand{\norm}[1]{\left\lVert#1\right\rVert}
\providecommand{\diag}{\operatorname{diag}}
\providecommand{\Tr}{\operatorname{Tr}}
\newcommand{\ChatSoftBreak}{\space}
\newcommand{\ChatHardBreak}{\par\noindent}
\newcommand{\ChatRule}{\par\noindent\hrule\par}

% Literal/code rendering uses normal TeX tokens, never verbatim input. The
% generator escapes every character and emits explicit spaces/newlines. This
% avoids Unicode failures inside FancyVerb and makes the .tex self-contained.
\newcommand{\ChatCodeSpace}{\hspace*{0.525em}}
\newcommand{\ChatCodeTab}{\ChatCodeSpace\ChatCodeSpace\ChatCodeSpace\ChatCodeSpace}
\newcommand{\ChatCodeEOL}{\par\noindent}
\newenvironment{ChatCodeBlock}[1]{%
  \par\smallskip
  {\small\itshape Code (#1)\par}%
  \begingroup\small\ttfamily\parindent=0pt\parskip=0pt\raggedright\noindent
}{%
  \par\endgroup\smallskip
}
\newenvironment{ChatLiteralBlock}{%
  \par\smallskip\begingroup\small\ttfamily\parindent=0pt\parskip=0pt\raggedright\noindent
}{%
  \par\endgroup\smallskip
}
\newcommand{\ChatStructuredLabel}[1]{\par{\small\itshape Structured content (#1), preserved literally:\par}}

% These avoid LaTeX's four-level list nesting limit. Indentation is supplied
% as a small numeric em value generated by Python and capped there.
\newcommand{\ChatListItem}[2]{%
  \par\noindent\hspace*{#1em}\makebox[2.2em][l]{#2}\ignorespaces}
\newcommand{\ChatListItemEnd}{\par}
\newcommand{\ChatQuoteStart}[1]{\par\noindent\hspace*{#1em}\textit{>}\space\ignorespaces}
\newcommand{\ChatQuoteEnd}{\par}
% Markdown tables are rendered as genuine LaTeX tabular material. The Python
% generator supplies a trusted column specification based only on column count;
% chat text never controls the preamble. The table width explicitly follows the
% readable ChatMessage width (which uses left/right skips rather than changing
% \linewidth).
\newdimen\ChatTableWidth
\newenvironment{ChatMarkdownTable}[1]{%
  \par\medskip
  \begingroup\small
  \ChatTableWidth=\linewidth
  \advance\ChatTableWidth by -\leftskip
  \advance\ChatTableWidth by -\rightskip
  \renewcommand{\arraystretch}{1.16}%
  \setlength{\tabcolsep}{0pt}%
  \noindent\begin{tabular}{#1}%
  \hline
}{%
  \hline
  \end{tabular}%
  \par\endgroup\medskip
}
\newcommand{\ChatTableHeaderRule}{\hline}
'''

STYLE = r'''\NeedsTeXFormat{LaTeX2e}
\ProvidesPackage{chatgpt-chat}[2026/08/24 Reader-view ChatGPT archive renderer v0.4.14]
''' + STYLE_PREAMBLE
