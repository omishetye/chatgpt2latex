from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from . import __version__
from .latex import render_conversation_tex
from .model import active_path_ids, conversations_from_document, iter_message_strings, normalize_conversation, reader_path_ids
from .source import capture_source
from .style import STYLE
from .util import encode_text_lossless, read_json_bytes, safe_slug, sha256_bytes, sha256_file, write_json_semantic


def build_archive(input_path: Path, output_dir: Path, force: bool = False) -> dict[str, Any]:
    input_resolved = input_path.resolve()
    output_dir = output_dir.resolve()

    # Never permit an output path that is the input, contains the input, or
    # (for directory inputs) sits inside the input tree.
    if output_dir == input_resolved or output_dir in input_resolved.parents:
        raise ValueError(f"Unsafe output path overlaps/contains input: {output_dir}")
    if input_resolved.is_dir() and input_resolved in output_dir.parents:
        raise ValueError(f"Unsafe output path is inside input directory: {output_dir}")

    if output_dir.exists():
        nonempty = any(output_dir.iterdir()) if output_dir.is_dir() else True
        if nonempty and not force:
            raise FileExistsError(f"Output exists and is non-empty: {output_dir}. Use --force to replace it.")
        if force:
            if output_dir.is_dir():
                shutil.rmtree(output_dir)
            else:
                output_dir.unlink()
    output_dir.mkdir(parents=True, exist_ok=True)

    captured = capture_source(input_path, output_dir)
    manifest: dict[str, Any] = {
        "schema": "chatgpt2latex.archive.v1",
        "tool_version": __version__,
        "input_kind": captured.input_kind,
        "original_relpath": captured.original_relpath,
        "original_sha256": captured.original_sha256,
        "source_files": captured.copied_files,
        "conversation_sources": [],
        "conversations": [],
        "output_mode": "tex-source-only",
        "tex_runtime_required": False,
        "tex_renderer_profile": "reader-view-safe-v4-no-embedded-json",
        "reader_view": True,
        "tex_self_contained": True,
        "tex_external_render_assets_required": False,
        "tex_embeds_lossless_source": False,
    }

    refs = []
    for sj in captured.json_files:
        doc = read_json_bytes(sj.data)
        found = conversations_from_document(doc, sj.archive_relpath)
        manifest["conversation_sources"].append({
            "logical_name": sj.logical_name,
            "archive_relpath": sj.archive_relpath,
            "sha256": sj.sha256,
            "count": len(found),
        })
        refs.extend(found)

    for ordinal, ref in enumerate(refs):
        conv = ref.conversation
        conv_id = str(conv.get("id") or conv.get("conversation_id") or f"index-{ordinal}")
        title = str(conv.get("title") or "untitled")
        folder = f"{ordinal:05d}-{safe_slug(title)}-{safe_slug(conv_id, 'id', 24)}"
        conv_dir = output_dir / "conversations" / folder
        conv_dir.mkdir(parents=True)

        source_obj_path = conv_dir / "source.json"
        normalized_path = conv_dir / "normalized.json"
        write_json_semantic(source_obj_path, conv)
        normalized = normalize_conversation(conv)
        write_json_semantic(normalized_path, normalized)

        string_records = []
        raw_dir = conv_dir / "raw-message-strings"
        for node_id, part_idx, text in iter_message_strings(conv):
            node_tag = sha256_bytes(encode_text_lossless(node_id))[:12]
            rel = Path("raw-message-strings") / f"{safe_slug(node_id, 'node', 48)}-{node_tag}-part-{part_idx:03d}.txt"
            data = encode_text_lossless(text)
            path = conv_dir / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            string_records.append({
                "node_id": node_id,
                "part_index": part_idx,
                "relpath": str(rel),
                "sha256": sha256_bytes(data),
                "byte_length": len(data),
                "codepoint_length": len(text),
            })

        render_dir = conv_dir / "latex"
        render_dir.mkdir(parents=True)
        (render_dir / "chatgpt-chat.sty").write_text(STYLE, encoding="utf-8")
        # Keep the LaTeX folder self-contained so it can be copied out of the
        # archive without invalidating source references. The authoritative copy
        # remains conv_dir/source.json and equality is validated below.
        (render_dir / "source.json").write_bytes(source_obj_path.read_bytes())
        render_conversation_tex(conv, render_dir, "source.json", sha256_file(source_obj_path))

        conv_manifest = {
            "ordinal": ordinal,
            "folder": str(Path("conversations") / folder),
            "conversation_id": conv_id,
            "title": title,
            "source_file": ref.source_file,
            "source_index": ref.source_index,
            "source_json_sha256": sha256_file(source_obj_path),
            "normalized_json_sha256": sha256_file(normalized_path),
            "raw_message_strings": string_records,
            "tex_generated": True,
            "tex_self_contained": True,
            "tex_renderer_profile": "reader-view-safe-v4-no-embedded-json",
            "reader_view": True,
            "tex_embeds_lossless_source": False,
            "active_path_node_count": len(active_path_ids(conv)),
            "reader_visible_node_count": len(reader_path_ids(conv)),
            "reader_omitted_active_node_count": max(0, len(active_path_ids(conv)) - len(reader_path_ids(conv))),
        }
        manifest["conversations"].append(conv_manifest)

    write_json_semantic(output_dir / "manifest.json", manifest)
    report = validate_archive(output_dir)
    write_json_semantic(output_dir / "validation.json", report)
    return report


def _load_source_doc(archive_root: Path, archive_relpath: str):
    return read_json_bytes((archive_root / archive_relpath).read_bytes())


def _select_conversation(doc: Any, idx: int):
    if isinstance(doc, list):
        return doc[idx]
    if isinstance(doc, dict) and isinstance(doc.get("conversations"), list):
        return doc["conversations"][idx]
    if idx == 0 and isinstance(doc, dict):
        return doc
    raise IndexError(idx)


def validate_archive(archive_root: Path) -> dict[str, Any]:
    archive_root = archive_root.resolve()
    manifest = json.loads((archive_root / "manifest.json").read_text(encoding="utf-8")) if (archive_root / "manifest.json").exists() else None
    # During first build, manifest may not yet be on disk; caller writes then validates. Support both via explicit error.
    if manifest is None:
        raise RuntimeError("manifest.json missing")

    checks: list[dict[str, Any]] = []
    def check(name: str, ok: bool, detail: str = ""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            return False
        return True

    if manifest.get("original_sha256") and manifest.get("original_relpath"):
        p0 = archive_root / manifest["original_relpath"]
        actual0 = sha256_file(p0)
        check("original input byte hash", actual0 == manifest["original_sha256"], f"expected={manifest['original_sha256']} actual={actual0}")

    for sf in manifest.get("source_files", []):
        p = archive_root / sf["archive_relpath"]
        actual = sha256_file(p)
        check(f"source hash: {sf['archive_relpath']}", actual == sf["sha256"], f"expected={sf['sha256']} actual={actual}")

    # URL acquisitions carry an acquisition.json beside the preserved response/page.
    # Re-run the extraction from the archived raw bytes so URL -> JSON is itself
    # part of the integrity proof, rather than trusting a one-time parser result.
    acquisition_files = list((archive_root / "source").rglob("acquisition.json")) if (archive_root / "source").exists() else []
    for acq_path in acquisition_files:
        try:
            acquisition = json.loads(acq_path.read_text(encoding="utf-8"))
            base = acq_path.parent
            raw_path = base / acquisition["raw_relpath"]
            conv_path = base / acquisition["conversation_relpath"]
            raw = raw_path.read_bytes()
            check(
                f"acquisition raw hash: {acq_path.relative_to(archive_root)}",
                sha256_bytes(raw) == acquisition.get("raw_sha256"),
            )
            conv_obj = read_json_bytes(conv_path.read_bytes())
            canonical = (json.dumps(conv_obj, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode("utf-8")
            check(
                f"acquisition conversation semantic hash: {acq_path.relative_to(archive_root)}",
                sha256_bytes(canonical) == acquisition.get("conversation_semantic_sha256"),
            )
            method = acquisition.get("method")
            check(
                f"public-share acquisition method: {acq_path.relative_to(archive_root)}",
                method == "chatgpt-public-share-html",
                f"method={method!r}",
            )
            if method == "chatgpt-public-share-html":
                from .urlsource import parse_share_html
                reparsed, _meta = parse_share_html(raw)
                check(
                    f"share HTML reparses to exact conversation: {acq_path.relative_to(archive_root)}",
                    reparsed == conv_obj,
                )
        except Exception as exc:
            check(f"acquisition validation: {acq_path.relative_to(archive_root)}", False, str(exc))

    for c in manifest.get("conversations", []):
        conv_dir = archive_root / c["folder"]
        source_hash_now = sha256_file(conv_dir / "source.json")
        normalized_hash_now = sha256_file(conv_dir / "normalized.json")
        check(f"conversation source.json hash: {c['ordinal']}", source_hash_now == c["source_json_sha256"], f"expected={c['source_json_sha256']} actual={source_hash_now}")
        check(f"conversation normalized.json hash: {c['ordinal']}", normalized_hash_now == c["normalized_json_sha256"], f"expected={c['normalized_json_sha256']} actual={normalized_hash_now}")
        source_doc = _load_source_doc(archive_root, c["source_file"])
        original_obj = _select_conversation(source_doc, c["source_index"])
        archived_obj = json.loads((conv_dir / "source.json").read_text(encoding="utf-8"))
        check(f"semantic conversation equality: {c['ordinal']}", original_obj == archived_obj)

        normalized = json.loads((conv_dir / "normalized.json").read_text(encoding="utf-8"))
        check(f"normalized embeds full source: {c['ordinal']}", normalized.get("source_conversation") == original_obj)

        tex_path = conv_dir / "latex" / "conversation.tex"
        try:
            tex_bytes = tex_path.read_bytes()
            try:
                tex_text = tex_bytes.decode("ascii")
                check(f"LaTeX source is ASCII-only: {c['ordinal']}", True)
            except UnicodeDecodeError as exc:
                tex_text = tex_bytes.decode("ascii", errors="replace")
                check(f"LaTeX source is ASCII-only: {c['ordinal']}", False, str(exc))
            forbidden_tex = [
                r"\usepackage{chatgpt-chat}", r"\VerbatimInput", r"\Verb",
                r"\href", r"\input{", r"\include{", r"\includegraphics",
                r"\begin{itemize}", r"\begin{enumerate}", r"\section*",
            ]
            found_forbidden = [x for x in forbidden_tex if x in tex_text]
            check(
                f"LaTeX source has no fragile/external renderer constructs: {c['ordinal']}",
                not found_forbidden,
                ", ".join(found_forbidden),
            )
            max_line = max((len(line) for line in tex_text.splitlines()), default=0)
            check(
                f"LaTeX generated line length bounded: {c['ordinal']}",
                max_line <= 2000,
                f"max_line={max_line}",
            )
            source_bytes = (conv_dir / "source.json").read_bytes()
            latex_sidecar = (conv_dir / "latex" / "source.json").read_bytes()
            check(f"LaTeX source sidecar byte equality: {c['ordinal']}", latex_sidecar == source_bytes)
            embedded_markers = [
                "CG2L-EMBEDDED-SOURCE-SHA256",
                "CG2L-EMBEDDED-SOURCE-BASE64-BEGIN",
                "CG2L-EMBEDDED-SOURCE-BASE64-END",
                "% CG2L:",
            ]
            found_embedded = [m for m in embedded_markers if m in tex_text]
            check(
                f"LaTeX contains no embedded conversation payload: {c['ordinal']}",
                not found_embedded,
                ", ".join(found_embedded),
            )
            expected_source_sha = sha256_bytes(source_bytes)
            check(
                f"LaTeX source checksum pointer: {c['ordinal']}",
                f"% CG2L-SOURCE-SHA256: {expected_source_sha}" in tex_text,
            )
        except Exception as exc:
            check(f"LaTeX/source sidecar validation: {c['ordinal']}", False, str(exc))

        mapping = original_obj.get("mapping") if isinstance(original_obj, dict) and isinstance(original_obj.get("mapping"), dict) else {}
        norm_nodes = {n.get("node_id"): n for n in normalized.get("nodes", []) if isinstance(n, dict)}
        check(f"all mapping nodes covered: {c['ordinal']}", set(map(str, mapping.keys())) == set(norm_nodes.keys()))
        nodes_equal = all(norm_nodes.get(str(k), {}).get("source_node") == v for k, v in mapping.items())
        check(f"all nodes exact semantically: {c['ordinal']}", nodes_equal)

        expected_strings = {(node_id, idx): text for node_id, idx, text in iter_message_strings(original_obj)}
        seen = set()
        for r in c.get("raw_message_strings", []):
            key = (str(r["node_id"]), int(r["part_index"]))
            p = conv_dir / r["relpath"]
            data = p.read_bytes()
            digest_ok = sha256_bytes(data) == r["sha256"]
            check(f"raw string hash: {c['ordinal']}:{key[0]}:{key[1]}", digest_ok)
            expected = encode_text_lossless(expected_strings[key])
            check(f"raw string byte equality: {c['ordinal']}:{key[0]}:{key[1]}", data == expected)
            seen.add(key)
        check(f"all message strings covered: {c['ordinal']}", seen == set(expected_strings.keys()), f"expected={len(expected_strings)} seen={len(seen)}")

    failed = [x for x in checks if not x["ok"]]
    return {
        "schema": "chatgpt2latex.validation.v1",
        "ok": not failed,
        "checks_total": len(checks),
        "checks_failed": len(failed),
        "checks": checks,
    }
