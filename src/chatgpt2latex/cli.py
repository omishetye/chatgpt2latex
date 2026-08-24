from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .archive import validate_archive
from .urlsource import UrlSourceError, build_archive_from_url, parse_chat_url


def _looks_like_url(value: str) -> bool:
    return value.startswith("https://") or value.startswith("http://")


def _default_convert_dir(source_url: str) -> Path:
    chat = parse_chat_url(source_url)
    return Path(f"chatgpt-{chat.conversation_id[:12]}")


def _convert(source_url: str, output: Path, *, force: bool) -> dict:
    # Parse first so unsupported/private URLs fail before we create/delete output.
    parse_chat_url(source_url)

    output = output.resolve()
    nonempty = output.exists() and (not output.is_dir() or any(output.iterdir()))
    if nonempty:
        if not force:
            raise FileExistsError(f"Output exists and is non-empty: {output}. Use --force to replace it.")
        if output.is_dir():
            shutil.rmtree(output)
        else:
            output.unlink()
    output.mkdir(parents=True, exist_ok=True)

    archive_dir = output / "archive"
    report = build_archive_from_url(source_url, archive_dir, force=False)
    manifest = json.loads((archive_dir / "manifest.json").read_text(encoding="utf-8"))
    conversations = manifest.get("conversations", [])
    if len(conversations) != 1:
        raise RuntimeError(f"convert expects exactly one conversation, found {len(conversations)}")

    latex_dir = archive_dir / conversations[0]["folder"] / "latex"
    for item in latex_dir.iterdir():
        dest = output / item.name
        if item.is_dir():
            shutil.copytree(item, dest)
        else:
            shutil.copy2(item, dest)

    return {
        **report,
        "output_dir": str(output),
        "tex": str(output / "conversation.tex"),
        "archive": str(archive_dir),
    }


def _make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chatgpt2latex",
        description="Convert a public ChatGPT share link to a validated, clean reader-view LaTeX transcript.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="Archive a public ChatGPT share URL and generate LaTeX source")
    p_build.add_argument("url", help="https://chatgpt.com/share/<id>")
    p_build.add_argument("output", type=Path, help="Output archive directory")
    p_build.add_argument("--force", action="store_true", help="Replace an existing non-empty output directory")

    p_conv = sub.add_parser("convert", help="Create a clean reader-view TeX bundle from one public share URL")
    p_conv.add_argument("url", help="https://chatgpt.com/share/<id>")
    p_conv.add_argument("-o", "--output", type=Path, help="Output folder; defaults from the share id")
    p_conv.add_argument("--force", action="store_true", help="Replace an existing non-empty output directory")

    p_val = sub.add_parser("validate", help="Re-run archive integrity checks")
    p_val.add_argument("archive", type=Path)

    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Shortest workflow:
    #   chatgpt2latex https://chatgpt.com/share/<id>
    if argv and _looks_like_url(argv[0]):
        argv.insert(0, "convert")

    parser = _make_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "build":
            # Validate before any network/output operation.
            parse_chat_url(args.url)
            report = build_archive_from_url(args.url, args.output, force=args.force)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            raise SystemExit(0 if report["ok"] else 2)

        if args.command == "convert":
            output = args.output or _default_convert_dir(args.url)
            report = _convert(args.url, output, force=args.force)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            raise SystemExit(0 if report["ok"] else 2)

        if args.command == "validate":
            report = validate_archive(args.archive)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            raise SystemExit(0 if report["ok"] else 2)

    except (UrlSourceError, FileExistsError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
