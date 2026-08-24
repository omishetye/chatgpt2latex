from __future__ import annotations

import json
from pathlib import Path

from chatgpt2latex.archive import build_archive, validate_archive


def synthetic_conversation():
    return {
        "id": "conv-edge-1",
        "title": "Fidelity: 100% & TeX_#{}\\",
        "create_time": 123.5,
        "current_node": "a3",
        "future_unknown_top_field": {"nested": [1, True, None, "Ω 😂 \ud83d\ude80"]},
        "mapping": {
            "root": {"id": "root", "message": None, "parent": None, "children": ["a1"]},
            "a1": {
                "id": "a1", "parent": "root", "children": ["a2", "branch"],
                "message": {
                    "id": "m1", "author": {"role": "user", "name": None},
                    "content": {"content_type": "text", "parts": ["100% $x$ & # _ { } \\ ~ ^\n\n**bold** and `a|b!c`.\n\n```python\nprint('\\\\end{Verbatim}')\n```"]},
                    "metadata": {"unknown": "kept"},
                },
            },
            "a2": {
                "id": "a2", "parent": "a1", "children": ["a3"],
                "message": {
                    "id": "m2", "author": {"role": "assistant"},
                    "content": {"content_type": "text", "parts": ["Unicode: 你好 مرحبا Ω → 😂 é\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\nMath source: \\(x^2 + y^2\\)"]},
                    "metadata": {},
                },
            },
            "a3": {
                "id": "a3", "parent": "a2", "children": [],
                "message": {
                    "id": "m3", "author": {"role": "tool"},
                    "content": {"content_type": "future_type", "parts": [{"opaque": [1,2,3], "text": "not flattened"}]},
                    "metadata": {"tool": "x"},
                },
            },
            "branch": {
                "id": "branch", "parent": "a1", "children": [],
                "message": {
                    "id": "mb", "author": {"role": "assistant"},
                    "content": {"content_type": "text", "parts": ["alternate branch preserved"]},
                    "metadata": {},
                },
            },
        },
    }


def test_lossless_json_roundtrip(tmp_path: Path):
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([synthetic_conversation()], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    report = build_archive(src, out)
    assert report["ok"], report
    report2 = validate_archive(out)
    assert report2["ok"], report2


def test_source_bytes_are_identical(tmp_path: Path):
    src = tmp_path / "conversations.json"
    payload = b'  [ { "title" : "spacing retained in original source" , "mapping": {} } ]\n'
    src.write_bytes(payload)
    out = tmp_path / "archive"
    report = build_archive(src, out)
    assert report["ok"]
    assert (out / "source" / "conversations.json").read_bytes() == payload


def test_tex_does_not_embed_full_conversation_and_keeps_sidecar(tmp_path: Path):
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([synthetic_conversation()], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    report = build_archive(src, out)
    assert report["ok"], report
    conv_dir = next((out / "conversations").iterdir())
    tex_path = conv_dir / "latex" / "conversation.tex"
    tex = tex_path.read_text(encoding="ascii")
    source_bytes = (conv_dir / "source.json").read_bytes()
    sidecar_bytes = (conv_dir / "latex" / "source.json").read_bytes()
    assert sidecar_bytes == source_bytes
    assert "CG2L-EMBEDDED-SOURCE" not in tex
    assert "% CG2L:" not in tex
    assert f"% CG2L-SOURCE-SHA256: {__import__('hashlib').sha256(source_bytes).hexdigest()}" in tex
    parsed_source = json.loads(src.read_text(encoding="utf-8"))[0]
    assert json.loads(source_bytes) == parsed_source


def test_zip_capture_preserves_all_members(tmp_path: Path):
    import zipfile
    conv_bytes = json.dumps([synthetic_conversation()], ensure_ascii=True).encode("utf-8")
    asset_bytes = b"\x00\x01binary asset\xff\x10"
    src = tmp_path / "export.zip"
    with zipfile.ZipFile(src, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("conversations.json", conv_bytes)
        z.writestr("assets/opaque.bin", asset_bytes)
    out = tmp_path / "archive"
    report = build_archive(src, out)
    assert report["ok"], report
    assert (out / "source" / "export.zip").read_bytes() == src.read_bytes()
    assert (out / "source" / "extracted" / "assets" / "opaque.bin").read_bytes() == asset_bytes


def test_zip_path_traversal_rejected(tmp_path: Path):
    import zipfile
    src = tmp_path / "evil.zip"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("conversations.json", "[]")
        z.writestr("../escape.bin", b"nope")
    out = tmp_path / "archive"
    import pytest
    with pytest.raises(ValueError, match="Unsafe ZIP member path"):
        build_archive(src, out)
    assert not (tmp_path / "escape.bin").exists()


def test_nonempty_output_requires_force(tmp_path: Path):
    src = tmp_path / "conversations.json"
    src.write_text("[]", encoding="utf-8")
    out = tmp_path / "archive"
    out.mkdir()
    (out / "keep.txt").write_text("do not delete", encoding="utf-8")
    import pytest
    with pytest.raises(FileExistsError):
        build_archive(src, out)
    assert (out / "keep.txt").read_text(encoding="utf-8") == "do not delete"


def test_output_ancestor_of_input_rejected(tmp_path: Path):
    nested = tmp_path / "inputdir"
    nested.mkdir()
    src = nested / "conversations.json"
    src.write_text("[]", encoding="utf-8")
    import pytest
    with pytest.raises(ValueError, match="overlaps/contains input"):
        build_archive(src, tmp_path, force=True)
    assert src.exists()


def test_generation_has_no_tex_runtime_dependency(tmp_path: Path, monkeypatch):
    """TeX source generation must succeed even when no external executables are discoverable."""
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([synthetic_conversation()], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    monkeypatch.setenv("PATH", "")
    report = build_archive(src, out)
    assert report["ok"], report
    conv_dir = next((out / "conversations").iterdir())
    assert (conv_dir / "latex" / "conversation.tex").is_file()
    assert (conv_dir / "latex" / "chatgpt-chat.sty").is_file()
    assert not (conv_dir / "latex" / "conversation.pdf").exists()


def test_generated_style_is_minimal_and_pdftex_safe():
    """The renderer must not require the packages that caused prior cascades."""
    from chatgpt2latex.style import STYLE, STYLE_PREAMBLE
    assert r"\RequirePackage[T1]{fontenc}" in STYLE
    for forbidden in ("fontspec", "tcolorbox", "fvextra", "hyperref", "ulem", "geometry"):
        assert ("\\RequirePackage{" + forbidden + "}") not in STYLE
        assert ("\\usepackage{" + forbidden + "}") not in STYLE_PREAMBLE


def test_generated_tex_is_ascii_self_contained_and_nonexecuting(tmp_path: Path):
    c = synthetic_conversation()
    # Add Unicode to verbatim-like and normal contexts, deep lists, hostile links,
    # control characters, and a lone surrogate.
    c["mapping"]["a2"]["message"]["content"]["parts"][0] += (
        "\n\ncitex 😂 你好 مرحبا ∑ ℓ ħ ² ₁\n\n"
        "```txt\nΩ 你好 😂 % # _ { } \\end{Verbatim}\n```\n\n"
        + "\n".join("  " * i + "- deep " + str(i) for i in range(12))
    )
    c["mapping"]["a2"]["message"]["content"]["parts"].append("control:\x00\x01\t end " + "\ud800")
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    report = build_archive(src, out)
    assert report["ok"], report
    tex = next((out / "conversations").iterdir()) / "latex" / "conversation.tex"
    data = tex.read_bytes()
    text = data.decode("ascii")
    assert max(data, default=0) < 128
    assert r"\usepackage{chatgpt-chat}" not in text
    for forbidden in (r"\VerbatimInput", r"\Verb", r"\href", r"\section*", r"\begin{itemize}", r"\begin{enumerate}"):
        assert forbidden not in text
    assert max(map(len, text.splitlines())) < 2000


def test_adversarial_tex_compiles_with_pdflatex_when_available(tmp_path: Path):
    import shutil
    import subprocess
    import pytest
    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable in test environment")
    c = synthetic_conversation()
    payload = (
        "# Heading with `a_#{}\\` and **bold**\n\n"
        "**bold `inline_%#{}\\`** and ~~strike `x_y`~~.  \nnext\n\n"
        "[label](https://example.com/a_b?q=100%25&x={y}#frag)\n\n"
        "Unicode citex 😂 🚀 你好 مرحبا Ω ∑ ∏ ℓ ħ ² ₁ ⋆ ⊗ ⟨x|y⟩\n\n"
        "```python\nprint('Ω 你好 😂 \\end{Verbatim} % # _ { }')\n```\n\n"
        "<div>Ω 你好 😂 % # _ \\ {}</div>\n\n"
        + "\n".join("  " * i + "- level " + str(i) for i in range(20))
    )
    c["mapping"]["a2"]["message"]["content"]["parts"] = [payload]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "! LaTeX Error" not in proc.stdout


def reader_view_conversation():
    """A tool-heavy active branch resembling a modern ChatGPT transcript."""
    def node(node_id, parent, role, text, **message_fields):
        msg = {
            "id": "m-" + node_id,
            "author": {"role": role},
            "content": {"content_type": "text", "parts": [text]},
            "metadata": {},
            "recipient": "all",
        }
        msg.update(message_fields)
        return {"id": node_id, "parent": parent, "children": [], "message": msg}

    mapping = {}
    mapping["root"] = {"id": "root", "parent": None, "children": ["sys"], "message": None}
    mapping["sys"] = node("sys", "root", "system", "SECRET SYSTEM INSTRUCTIONS")
    mapping["hidden-user"] = node(
        "hidden-user", "sys", "user", "HIDDEN USER CONTEXT",
        content={"content_type": "user_editable_context", "parts": ["HIDDEN USER CONTEXT"]},
        metadata={"is_visually_hidden_from_conversation": True, "is_user_system_message": True},
    )
    mapping["u1"] = node("u1", "hidden-user", "user", "What is the answer?")
    mapping["analysis"] = node("analysis", "u1", "assistant", "INTERNAL ANALYSIS", channel="analysis")
    mapping["call"] = node(
        "call", "analysis", "assistant", "SEARCH TOOL REQUEST",
        recipient="web.run", channel="commentary",
    )
    mapping["tool"] = node("tool", "call", "tool", "The output of this plugin was redacted.")
    mapping["commentary"] = node(
        "commentary", "tool", "assistant", "INTERMEDIATE STATUS UPDATE", channel="commentary"
    )
    mapping["a1"] = node(
        "a1", "commentary", "assistant", "The reader-facing answer.", channel="final"
    )
    mapping["u2"] = node("u2", "a1", "user", "Thanks")
    mapping["hidden"] = node(
        "hidden", "u2", "assistant", "HIDDEN ASSISTANT MESSAGE", channel="final",
        metadata={"is_visually_hidden_from_conversation": True},
    )
    mapping["a2"] = node("a2", "hidden", "assistant", "You are welcome.", channel="final")
    order = list(mapping)
    for left, right in zip(order, order[1:]):
        mapping[left]["children"] = [right]
    return {"id": "reader-view", "title": "Clean reader view", "current_node": "a2", "mapping": mapping}


def test_reader_view_filters_internal_and_tool_messages_but_archive_remains_lossless(tmp_path: Path):
    c = reader_view_conversation()
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    report = build_archive(src, out)
    assert report["ok"], report
    conv_dir = next((out / "conversations").iterdir())
    tex_path = conv_dir / "latex" / "conversation.tex"
    tex = tex_path.read_text(encoding="ascii")

    # What a reader should see.
    for visible in ("What is the answer?", "The reader-facing answer.", "Thanks", "You are welcome."):
        assert visible in tex
    assert r"\begin{ChatMessage}{You}" in tex
    assert r"\begin{ChatMessage}{ChatGPT}" in tex

    # Internal plumbing must not leak into the rendered transcript.
    for hidden in (
        "SECRET SYSTEM INSTRUCTIONS", "HIDDEN USER CONTEXT", "INTERNAL ANALYSIS",
        "SEARCH TOOL REQUEST", "The output of this plugin was redacted.",
        "INTERMEDIATE STATUS UPDATE", "HIDDEN ASSISTANT MESSAGE",
        "Conversation ID:", "Node:", "Lossless source object:", "additional non-active branch",
    ):
        assert hidden not in tex

    # But nothing was deleted from the archival representation.
    source_text = (conv_dir / "source.json").read_text(encoding="utf-8")
    assert json.loads(source_text) == c
    assert "The output of this plugin was redacted." in source_text
    assert "INTERNAL ANALYSIS" in source_text


def test_reader_view_multimodal_is_human_readable_not_json_dump(tmp_path: Path):
    c = reader_view_conversation()
    c["mapping"]["u2"]["message"]["content"] = {
        "content_type": "multimodal_text",
        "parts": [
            {"content_type": "image_asset_pointer", "asset_pointer": "file-service://secret-id", "width": 1234},
            "Please inspect this image.",
        ],
    }
    c["mapping"]["u2"]["message"]["metadata"] = {
        "attachments": [{"id": "file-secret", "name": "notes_100%.pdf"}]
    }
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    tex = (next((out / "conversations").iterdir()) / "latex" / "conversation.tex").read_text("ascii")
    assert r"\ChatMediaPlaceholder{Image}" in tex
    assert "Please inspect this image." in tex
    assert "notes" in tex and ".pdf" in tex
    assert "file-service://secret-id" not in tex
    assert '"width": 1234' not in tex


def test_reader_view_cleans_chatgpt_ui_markers_without_altering_source_sidecar(tmp_path: Path):
    c = reader_view_conversation()
    marker_text = "Answer with citation. \ue200cite\ue202turn1search0\ue201 More. \ue200memcite\ue201"
    c["mapping"]["a2"]["message"]["content"]["parts"] = [marker_text]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    conv_dir = next((out / "conversations").iterdir())
    tex_path = conv_dir / "latex" / "conversation.tex"
    tex = tex_path.read_text("ascii")
    assert "Answer with citation." in tex
    assert "[source]" in tex
    assert "turn1search0" not in tex
    assert "memcite" not in tex
    recovered = json.loads((conv_dir / "source.json").read_text(encoding="utf-8"))
    assert recovered["mapping"]["a2"]["message"]["content"]["parts"][0] == marker_text
    assert "CG2L-EMBEDDED-SOURCE" not in tex


def test_chat_math_is_rendered_as_real_tex_math(tmp_path: Path):
    c = synthetic_conversation()
    math_text = (
        r"Inline \(E=mc^2\), dollar $x_i^2+y^2$, and currency $5 and $10." "\n\n"
        r"\[\boxed{T_{ij}=\sum_{m=-2}^{2} a_m\,Y_{ij}^{(2m)}}\]" "\n\n"
        r"$$\begin{aligned}A_{ij}&=B_{ij}+C_{ij}\\[3pt]"
        r"\nabla^i A_{ij}&=0\end{aligned}$$"
    )
    c["mapping"]["a2"]["message"]["content"]["parts"] = [math_text]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    tex = (next((out / "conversations").iterdir()) / "latex" / "conversation.tex").read_text(encoding="ascii")
    assert r"\ChatInlineMath{E=mc^2}" in tex
    assert r"\ChatInlineMath{x_i^2+y^2}" in tex
    assert r"\begin{ChatDisplayMath}" in tex
    assert r"\boxed{T_{ij}=\sum_{m=-2}^{2} a_m\,Y_{ij}^{(2m)}}" in tex
    assert r"\begin{aligned}A_{ij}&=B_{ij}+C_{ij}\\[3pt]" in tex
    # Currency is deliberately not mistaken for inline math.
    assert r"\$5 and \$10" in tex
    # The old source-only math rendering must be gone.
    assert r"\ChatMathSource" not in tex


def test_unsafe_or_malformed_math_falls_back_to_literal_source(tmp_path: Path):
    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"Safe \(x^2\). Unsafe \(\input{secret}\). Malformed \(x_\)."
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    tex = (next((out / "conversations").iterdir()) / "latex" / "conversation.tex").read_text(encoding="ascii")
    assert r"\ChatInlineMath{x^2}" in tex
    # Dangerous/malformed math must never become executable TeX.
    assert r"\input{secret}" not in tex
    assert r"\begin{ChatMathFallback}" in tex
    assert r"ChatMathFallbackReason{blocked command" in tex
    assert r"\ChatBackslash{}" in tex
    assert r"ChatMathFallbackReason{dangling subscript/superscript}" in tex


def test_real_math_compiles_with_pdflatex_when_available(tmp_path: Path):
    import shutil
    import subprocess
    import pytest
    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable in test environment")
    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"The tensor is \(T_{ij}=\sum_m a_m Y_{ij}^{(2m)}\)." "\n\n"
        r"\[\begin{aligned}"
        r"\nabla^i T_{ij} &= 0,\\"
        r"T^i{}_i &= 0,\\"
        r"\ket{\psi} &= \sum_n c_n\ket{n}."
        r"\end{aligned}\]" "\n\n"
        r"And \(\mathbb{R}^3\), \(\frac{\partial f}{\partial x}\), "
        r"\(\left\lVert x\right\rVert^2\), and \(\operatorname{Tr}(A)\)."
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "! LaTeX Error" not in proc.stdout


def test_legacy_rm_math_from_real_chat_renders_and_compiles(tmp_path: Path):
    """Regression for N^{(2)}_{\\rm HH} formulas that 0.4.4 rendered literally."""
    import shutil
    import subprocess
    import pytest
    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"Equation (A.101) gives the dimension of the \((\ell,s)\) representation. Setting \(s=2\)," "\n\n"
        r"\[N^{(2)}_{\rm HH}(d,\ell)"
        r"=\frac{(2\ell+d-2)d(\ell-1)(\ell+d-1)}{(d-2)(d-4)(\ell+1)(\ell+d-3)}"
        r"\binom{\ell+d-3}{\ell}\binom{d-3}{2}.\]" "\n\n"
        r"\[\boxed{N^{(2)}_{\rm HH}(4,\ell)=2(\ell-1)(\ell+3).}\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")
    assert r"N^{(2)}_{\rm HH}(d,\ell)" in tex
    assert r"\frac{(2\ell+d-2)d" in tex
    assert r"\boxed{N^{(2)}_{\rm HH}(4,\ell)" in tex
    assert r"ChatMathFallbackReason{unsupported command" not in tex
    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]


def test_display_math_survives_blank_lines_between_delimiters(tmp_path: Path):
    """Regression for ChatGPT display math split into CommonMark paragraphs."""
    import shutil
    import subprocess
    import pytest
    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        "together with\n"
        r"\[" "\n"
        r"\Pi^T_{ij,kl}" "\n\n"
        r"\Pi^T_{ji,kl}" "\n\n"
        r"\Pi^T_{ij,lk}," "\n"
        r"\]" "\n"
        "and exchange symmetry\n"
        r"\[" "\n"
        r"\boxed{\Pi^T_{ij,kl}(\mathbf r_0|\mathbf r)" "\n\n"
        r"\Pi^T_{kl,ij}(\mathbf r|\mathbf r_0).}" "\n"
        r"\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")
    assert tex.count(r"\begin{ChatDisplayMath}") >= 2
    assert r"\Pi^T_{ij,kl}" in tex
    assert r"\boxed{\Pi^T_{ij,kl}(\mathbf r_0|\mathbf r)" in tex
    # Delimiters/commands must not have fallen back to literal rendering.
    assert r"\ChatBackslash{}Pi" not in tex
    assert r"\ChatBackslash{}boxed" not in tex
    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]


def test_blank_line_display_math_with_fraction_and_legacy_rm(tmp_path: Path):
    """Regression for the tensor-normalization formula shown in the reader PDF."""
    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        "The natural analogue is\n"
        r"\[" "\n"
        r"\boxed{\frac{\delta^{ik}\delta^{jl}}{N^{(2)}_{\rm HH}(d,\ell)}" "\n\n"
        r"\Pi^{T}_{ij,kl}(\mathbf r_0|\mathbf r).}" "\n"
        r"\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    tex = (next((out / "conversations").iterdir()) / "latex" / "conversation.tex").read_text("ascii")
    assert r"\begin{ChatDisplayMath}" in tex
    assert r"\boxed{\frac{\delta^{ik}\delta^{jl}}{N^{(2)}_{\rm HH}(d,\ell)}" in tex
    assert r"\ChatBackslash{}frac" not in tex


def test_display_math_with_content_on_delimiter_lines(tmp_path: Path):
    """Regression for reader PDF where display delimiters share formula lines.

    ChatGPT can emit ``\\[ formula`` and ``formula \\]`` with blank lines in
    between.  CommonMark splits the blank lines unless the block math rule
    claims the span before paragraph parsing.
    """
    import shutil
    import subprocess
    import pytest
    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        "This is where the rank-2 analogue becomes very clean.\n\n"
        "together with\n\n"
        r"\[ \Pi^T_{ij,kl}" "\n\n"
        r"\Pi^T_{ji,kl}" "\n\n"
        r"\Pi^T_{ij,lk}, \]" "\n\n"
        "and exchange symmetry\n\n"
        r"\[ \boxed{ \Pi^T_{ij,kl}(\mathbf r_0|\mathbf r)" "\n\n"
        r"\Pi^T_{kl,ij}(\mathbf r|\mathbf r_0). } \]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")
    assert tex.count(r"\begin{ChatDisplayMath}") >= 2
    assert r"\Pi^T_{ij,kl}" in tex
    assert r"\boxed{ \Pi^T_{ij,kl}(\mathbf r_0|\mathbf r)" in tex
    assert r"\ChatBackslash{}Pi" not in tex
    assert r"\ChatBackslash{}boxed" not in tex
    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]


def test_large_hidden_json_does_not_bloat_tex(tmp_path: Path):
    """Lossless metadata belongs in source.json, never in the compiler input."""
    c = reader_view_conversation()
    c["huge_hidden_metadata"] = {
        "blob": "Z" * (2 * 1024 * 1024),
        "nested": [{"opaque": "Y" * 2048} for _ in range(64)],
    }
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    report = build_archive(src, out)
    assert report["ok"], report
    conv_dir = next((out / "conversations").iterdir())
    tex_path = conv_dir / "latex" / "conversation.tex"
    source_path = conv_dir / "source.json"
    tex = tex_path.read_text("ascii")
    assert source_path.stat().st_size > 2_000_000
    assert tex_path.stat().st_size < 100_000
    assert "ZZZZZZZZZZZZZZZZ" not in tex
    assert "CG2L-EMBEDDED-SOURCE" not in tex


def test_display_math_after_atx_heading_prefix_is_not_rendered_as_heading(tmp_path: Path):
    """Regression for formulas emitted as ``# \\[ ...`` by ChatGPT.

    CommonMark normally consumes the leading ``#`` as an ATX h1 before inline
    math can see the opening display delimiter.  The reader renderer must give
    a multiline display span precedence so the equation is not split into a
    large/bold first line plus literal TeX paragraphs.
    """
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        "## 2. Degeneracy\n\n"
        r"Equation (A.101) gives the dimension of the \((\ell,s)\) representation. Setting \(s=2\)," "\n\n"
        r"# \[ N^{(2)}_{\rm HH}(d,\ell)" "\n"
        r"\frac{ (2\ell+d-2)d(\ell-1)(\ell+d-1) }{ (d-2)(d-4)(\ell+1)(\ell+d-3) }" "\n"
        r"\binom{\ell+d-3}{\ell} \binom{d-3}{2}. \]" "\n\n"
        r"Canceling the removable \(d-4\) factor gives the much nicer formula" "\n\n"
        r"# \[ \boxed{ N^{(2)}_{\rm HH}(d,\ell)" "\n"
        r"\frac{ d(d-3)(2\ell+d-2)(\ell-1)(\ell+d-1) }{ 2(d-2)(\ell+1)(\ell+d-3) }" "\n"
        r"\binom{\ell+d-3}{\ell}. } \]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")

    # The real section heading remains a heading, but formula-prefixed ATX
    # markers are consumed by the display-math rule rather than CommonMark.
    assert r"\begin{ChatHeadingTwo}" in tex
    assert tex.count(r"\begin{ChatDisplayMath}") >= 2
    assert r"\begin{ChatHeadingOne}" not in tex
    assert r"N^{(2)}_{\rm HH}(d,\ell)" in tex
    assert r"\frac{ (2\ell+d-2)d" in tex
    assert r"\boxed{ N^{(2)}_{\rm HH}(d,\ell)" in tex
    assert r"\ChatBackslash{}frac" not in tex
    assert r"\ChatBackslash{}binom" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]


def test_mathscr_generating_function_math_renders_and_fits_page(tmp_path: Path):
    """Regression for long generating-function equations using ``\\mathscr``.

    The formula must remain executable math, and the display wrapper must keep
    an intrinsically over-wide boxed equation inside the reader message width.
    """
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        "## 4. Idempotence and dimension\n\n"
        "In generating-function notation, idempotence is\n\n"
        r"\[\boxed{ \frac1{\ell!\,2!} \mathscr P_{\ell,2} (x,u;\partial_z,\partial_w) "
        r"\mathscr P_{\ell,2}(z,w;y,v) = \mathscr P_{\ell,2}(x,u;y,v). }\]"
        "\n\nIts total trace is\n\n"
        r"\[\frac{ (\partial_x\cdot\partial_y)^\ell (\partial_u\cdot\partial_v)^2 "
        r"\mathscr P_{\ell,2} }{ (\ell!)^2(2!)^2 } = N_{\mathrm{TT}}(d,\ell),\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")

    assert tex.count(r"\begin{ChatDisplayMath}") >= 2
    assert r"\mathscr P_{\ell,2}" in tex
    assert r"\boxed{ \frac1{\ell!\,2!}" in tex
    assert r"ChatMathFallbackReason{unsupported command \ChatBackslash{}mathscr}" not in tex
    assert r"\begin{ChatMathFallback}" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Overfull \\hbox" not in proc.stdout


def test_long_math_fallback_wraps_inside_margin(tmp_path: Path):
    """A rejected equation must not turn into one unbreakable tt line."""
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    hostile = r"\[\unknownmacro{" + ("abcdefghij" * 120) + r"}\]"
    c["mapping"]["a2"]["message"]["content"]["parts"] = [hostile]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")
    assert r"\begin{ChatMathFallback}" in tex
    assert r"\ChatFallbackBreak{}" in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Overfull \\hbox" not in proc.stdout


def test_legacy_choose_is_normalized_to_binom(tmp_path: Path):
    """Plain-TeX infix ``\\choose`` should render as AMS ``\\binom``."""
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"\[N^{(2)}_{\rm HH}(d,\ell)=\frac{d(d-3)}{2(d-2)}"
        r"\{\ell+d-3\choose\ell\}.\]"
    ]
    # Use the canonical grouped form rather than the escaped literal braces above.
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"\[N^{(2)}_{\rm HH}(d,\ell)=\frac{d(d-3)}{2(d-2)}"
        r"{\ell+d-3\choose\ell}.\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")
    assert r"\binom{\ell+d-3}{\ell}" in tex
    assert r"\choose" not in tex
    assert r"\ChatMathFallbackReason{unsupported" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]


def test_compact_reader_margins_are_kernel_only_and_compile(tmp_path: Path):
    """Reader TeX should use tight symmetric margins without geometry.sty."""
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")
    assert r"\ChatPageMargin=12mm" in tex
    assert r"\textwidth}{\dimexpr\paperwidth-2\ChatPageMargin\relax}" in tex
    assert r"\RequirePackage{geometry}" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]


def test_array_math_with_rows_rules_and_multicolumn_renders(tmp_path: Path):
    """Common ``array`` constructs must survive sanitizer and compile as math."""
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        "Array form:\n\n"
        r"\[\left(\begin{array}{c@{\quad}c}"
        r"\multicolumn{2}{c}{\mathbf A}\\[2pt]"
        r"a_{11}&a_{12}\\\cline{1-2} "
        r"a_{21}&\frac{1}{2}a_{22}"
        r"\end{array}\right)\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")
    assert r"\begin{array}{c@{\quad{}}c}" in tex
    assert r"\multicolumn{2}{c}{\mathbf A}" in tex
    assert r"a_{11}&a_{12}\\\cline{1-2}" in tex
    assert r"\ChatMathFallbackReason{unsupported" not in tex
    assert r"\ChatBackslash{}begin" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Overfull \\hbox" not in proc.stdout


def test_array_with_checkmark_operatorname_and_rules_renders(tmp_path: Path):
    """Regression for reader arrays using amssymb ``\\checkmark``.

    The array itself was already structurally safe in 0.4.11; the previous
    fallback was triggered only because ``\\checkmark`` was absent from the
    math command allow-list.  This exact shape mirrors a public-chat table.
    """
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        "I independently re-evaluated our invariant expression for the five cases in your table. "
        "Using exact algebra, I get\n\n"
        r"\[\begin{array}{c|c|c|c}" "\n"
        r"d&\ell&\text{all differential constraints}&\operatorname{Tr}\Pi_{(\ell,2)}" "\n"
        r"\\ \hline" "\n"
        r"4&2&\checkmark&10\\" "\n"
        r"4&3&\checkmark&24\\" "\n"
        r"5&2&\checkmark&35\\" "\n"
        r"5&3&\checkmark&105\\" "\n"
        r"6&4&\checkmark&729" "\n"
        r"\end{array}\]" "\n\n"
        "with no floating-point evaluation."
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")

    assert r"\begin{array}{c|c|c|c}" in tex
    assert r"\operatorname{Tr}\Pi_{(\ell,2)}" in tex
    assert tex.count(r"\checkmark") == 5
    assert r"\\ \hline" in tex
    assert r"ChatMathFallbackReason{unsupported command \ChatBackslash{}checkmark}" not in tex
    assert r"\begin{ChatMathFallback}" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Overfull \\hbox" not in proc.stdout


def test_boxed_array_with_xrightarrow_tag_and_row_spacing_renders(tmp_path: Path):
    """Regression for AMS extensible arrows inside boxed array displays.

    Mirrors a public-chat expression using ``\\xrightarrow{...}``, ``\\mathscr``,
    ``array``, optional row spacing, and a manual equation tag.
    """
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        "Then the three possibilities are\n\n"
        r"\[\boxed{" "\n"
        r"\begin{array}{rcl}" "\n"
        r"\text{lower TSH}" "\n"
        r"&\xrightarrow{\,\mathscr R^{(2)}\,}&" "\n"
        r"\text{higher TSH}," "\n"
        r"\\[1mm]" "\n"
        r"V^\alpha,\quad \alpha<\beta" "\n"
        r"&\xrightarrow{\,\mathscr R^{(1)}\,}&" "\n"
        r"T^{\alpha\beta}," "\n"
        r"\\[1mm]" "\n"
        r"Y" "\n"
        r"&\xrightarrow{\,\mathscr R^{(0)}\,}&" "\n"
        r"T^{\beta\beta}." "\n"
        r"\end{array}" "\n"
        r"}" "\n"
        r"\tag{22}\]" "\n\n"
        "Thus"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")

    assert r"\xrightarrow{\,\mathscr R^{(2)}\,}" in tex
    assert r"\xrightarrow{\,\mathscr R^{(1)}\,}" in tex
    assert r"\xrightarrow{\,\mathscr R^{(0)}\,}" in tex
    assert r"\begin{array}{rcl}" in tex
    assert r"\\[1mm]" in tex
    assert r"\tag{22}" in tex
    assert r"ChatMathFallbackReason{unsupported command \ChatBackslash{}xrightarrow}" not in tex
    assert r"\begin{ChatMathFallback}" not in tex
    # A tagged display must use the true AMS display wrapper, not an lrbox.
    assert r"\begin{ChatDisplayMathRaw}" in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Overfull \\hbox" not in proc.stdout



def test_hspace_fixed_dimensions_render_and_unsafe_arguments_fallback(tmp_path: Path):
    """Regression for safe LaTeX ``\\hspace`` inside math.

    Fixed dimensions are useful in generated equations and arrays.  They should
    remain executable TeX, including the starred form and signed decimal values,
    while macro-valued lengths must never cross the sanitizer boundary.
    """
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"\[A\hspace{1em}B\hspace*{-0.5em}C\hspace{6pt}D\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")

    assert r"\hspace{1em}" in tex
    assert r"\hspace*{-0.5em}" in tex
    assert r"\hspace{6pt}" in tex
    assert r"ChatMathFallbackReason{unsupported command \ChatBackslash{}hspace}" not in tex
    assert r"\begin{ChatMathFallback}" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Overfull \\hbox" not in proc.stdout

    # A macro-valued dimension must not be executable merely because the command
    # name itself is recognized.
    c2 = synthetic_conversation()
    c2["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"\[A\hspace{\input{evil.tex}}B\]"
    ]
    src2 = tmp_path / "unsafe.json"
    src2.write_text(json.dumps([c2], ensure_ascii=True), encoding="utf-8")
    out2 = tmp_path / "archive-unsafe"
    assert build_archive(src2, out2)["ok"]
    tex2 = (next((out2 / "conversations").iterdir()) / "latex" / "conversation.tex").read_text("ascii")
    assert r"ChatMathFallbackReason{unsafe or malformed \ChatBackslash{}hspace length}" in tex2
    assert r"\input{evil.tex}" not in tex2



def test_sqcup_and_sqcap_render_as_real_math(tmp_path: Path):
    """Regression for square union/intersection symbols in reader math.

    ``\\sqcup`` is a standard mathematical symbol and must not trigger the
    sanitizer fallback.  Keep the paired ``\\sqcap`` covered at the same
    boundary because it belongs to the same symbol family.
    """
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"Inline: \(A\sqcup B\). Display: \[\mathcal A = X\sqcup Y,\qquad C\sqcap D.\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")

    assert r"\sqcup" in tex
    assert r"\sqcap" in tex
    assert r"ChatMathFallbackReason{unsupported command \ChatBackslash{}sqcup}" not in tex
    assert r"ChatMathFallbackReason{unsupported command \ChatBackslash{}sqcap}" not in tex
    assert r"\begin{ChatMathFallback}" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Overfull \\hbox" not in proc.stdout


def test_complete_ams_zero_argument_symbols_are_accepted():
    """Ordinary amssymb glyph macros must not require one-off patches."""
    from chatgpt2latex.latex import _AMS_ZERO_ARG_SYMBOLS, _SAFE_MATH_COMMANDS, _sanitize_math_source

    # Representative symbols across relations, arrows, shapes, logic, and sets,
    # including the specific user-reported square/box cases.
    representative = {
        "sqcup", "sqcap", "Box", "Diamond", "lesssim", "gtrsim",
        "rightsquigarrow", "blacktriangleleft", "nsubseteq", "therefore",
        "checkmark", "varnothing", "leadsto", "Bumpeq",
    }
    assert (representative - {"sqcup", "sqcap"}) <= _AMS_ZERO_ARG_SYMBOLS
    assert representative <= _SAFE_MATH_COMMANDS
    # The static list mirrors all 210 DeclareMathSymbol/Delimiter entries in the
    # standard amssymb package plus a small set of harmless amsfonts aliases.
    assert len(_AMS_ZERO_ARG_SYMBOLS) >= 218
    for name in sorted(_AMS_ZERO_ARG_SYMBOLS):
        sanitized, reason = _sanitize_math_source("\\" + name)
        assert reason is None, (name, reason)
        assert sanitized == "\\" + name


def test_ams_symbol_representatives_compile(tmp_path: Path):
    """Representative AMS symbols render as real math under pdfLaTeX."""
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"\[A\sqcup B,\ C\sqcap D,\ \Box\,\Diamond,\ x\lesssim y,\ "
        r"u\gtrsim v,\ p\rightsquigarrow q,\ X\nsubseteq Y.\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")
    assert r"\Box" in tex
    assert r"\sqcup" in tex
    assert r"\rightsquigarrow" in tex
    assert r"\begin{ChatMathFallback}" not in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]


def test_markdown_table_renders_as_real_latex_table(tmp_path: Path):
    """Reader-view Markdown tables must become tabular rows, not literal pipes."""
    import shutil
    import subprocess
    import pytest

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [r"""
| Sphere | TSH family | Explicit differential construction |
|---|---|---|
| \(S^3\) | \(T^{12}_{IJ}\) | \(\mathcal B^{12}_{IJ}[Y_{\ell\vec m}]\) |
|  | \(T^{22}_{IJ}\) | \(\mathcal S^{2}_{IJ}[Y_{\ell\vec m}]\) |
| \(S^4\) | \(T^{12}_{IJ}\) | \(\sin^2\vartheta_3\,\mathcal B^{12}_{IJ}[Y_{\ell\vec m}]\) |
|  | \(T^{22}_{IJ}\) | \(\sin^2\vartheta_3\,\mathcal S^{2}_{IJ}[Y_{\ell\vec m}]\) |
|  | \(T^{13}_{IJ}\) | \(\mathcal B^{13}_{IJ}[Y_{\ell\vec m}]\) |
| \(S^5\) | \(T^{12}_{IJ}\) | \(\sin^2\vartheta_4\sin^2\vartheta_3\,\mathcal B^{12}_{IJ}[Y_{\ell\vec m}]\) |
|  | \(T^{44}_{IJ}\) | \(\mathcal S^{4}_{IJ}[Y_{\ell\vec m}]\) |
"""]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    tex = (latex_dir / "conversation.tex").read_text("ascii")

    assert r"\begin{ChatMarkdownTable}{" in tex
    assert r"\textbf{Sphere} & \textbf{TSH family} & \textbf{Explicit differential construction}\\" in tex
    assert r"\ChatTableHeaderRule{}" in tex
    assert r"\ChatInlineMath{S^3} & \ChatInlineMath{T^{12}_{IJ}}" in tex
    assert r" \textbar{} " not in tex
    assert r"\begin{ChatMarkdownTable}" in tex

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable")
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Overfull \\hbox" not in proc.stdout


def test_quad_control_word_boundary_is_never_fused(tmp_path: Path):
    r"""Regression for ``\quad s_a`` becoming the nonexistent ``\quads``.

    The renderer must protect correctly separated source and also recover the
    common already-fused transcript form ``\quads_a``.  The lexical guard is
    intentionally narrow: unrelated longer names such as ``\quadratic`` must
    not be silently rewritten.
    """
    c = synthetic_conversation()
    payload = (
        r"Correct: \[\mathbf c_n = \sum_{\substack{s_1+\cdots+s_m=n\quad s_a\in\{1,2\}}} \mathbf c_0.\]"
        "\n\n"
        r"Recovered: \[\mathbf c_n = \sum_{\substack{s_1+\cdots+s_m=n\quads_a\in\{1,2\}}} \mathbf c_0.\]"
    )
    c["mapping"]["a2"]["message"]["content"]["parts"] = [payload]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    tex_path = next((out / "conversations").iterdir()) / "latex" / "conversation.tex"
    tex = tex_path.read_text(encoding="ascii")

    assert r"\quads" not in tex
    assert tex.count(r"\quad{} s_a") >= 2
    assert r"\ChatMathFallbackReason{unsupported" not in tex

    # The recovery rule must not reinterpret unrelated longer control words.
    from chatgpt2latex.latex import _sanitize_math_source
    bad, reason = _sanitize_math_source(r"\quadratic")
    assert bad is None
    assert reason == r"unsupported command \quadratic"


def test_quad_boundary_regression_compiles_with_pdflatex_when_available(tmp_path: Path):
    import shutil
    import subprocess
    import pytest

    engine = shutil.which("pdflatex")
    if not engine:
        pytest.skip("pdflatex unavailable in test environment")

    c = synthetic_conversation()
    c["mapping"]["a2"]["message"]["content"]["parts"] = [
        r"\[\mathbf c_n = \sum_{\substack{s_1+\cdots+s_m=n\quads_a\in\{1,2\}}} "
        r"T_{s_1}(n)\,T_{s_2}(n-s_1)\cdots T_{s_m}(s_m)\,\mathbf c_0.\]"
    ]
    src = tmp_path / "conversations.json"
    src.write_text(json.dumps([c], ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "archive"
    assert build_archive(src, out)["ok"]
    latex_dir = next((out / "conversations").iterdir()) / "latex"
    proc = subprocess.run(
        [engine, "-interaction=nonstopmode", "-halt-on-error", "conversation.tex"],
        cwd=latex_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout[-12000:]
    assert "Undefined control sequence" not in proc.stdout
    assert r"\quads" not in (latex_dir / "conversation.tex").read_text(encoding="ascii")
