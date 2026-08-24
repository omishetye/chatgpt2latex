from __future__ import annotations

import hashlib
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .util import atomic_write_bytes, sha256_bytes, sha256_file


@dataclass(frozen=True)
class SourceJson:
    logical_name: str
    archive_relpath: str
    data: bytes
    sha256: str


@dataclass(frozen=True)
class CapturedSource:
    input_kind: str
    original_relpath: str
    original_sha256: str | None
    json_files: list[SourceJson]
    copied_files: list[dict]


def _looks_like_conversation_json(name: str) -> bool:
    n = Path(name).name.lower()
    return n.endswith(".json") and (n.startswith("conversations") or n.startswith("conversation"))


def _safe_zip_member(name: str) -> Path:
    # ZIP paths are POSIX-style regardless of host OS.
    pp = PurePosixPath(name)
    if pp.is_absolute() or any(part in ("", ".", "..") for part in pp.parts):
        raise ValueError(f"Unsafe ZIP member path: {name!r}")
    # Reject Windows drive-like first components as well.
    if pp.parts and ":" in pp.parts[0]:
        raise ValueError(f"Unsafe ZIP member path: {name!r}")
    return Path(*pp.parts)


def _stream_zip_member(zf: zipfile.ZipFile, info: zipfile.ZipInfo, dest: Path) -> tuple[str, int]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    total = 0
    # Reading ZipExtFile to EOF validates the member CRC.
    with zf.open(info, "r") as src, dest.open("wb") as out:
        while True:
            chunk = src.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def capture_source(input_path: Path, archive_root: Path) -> CapturedSource:
    input_path = input_path.resolve()
    source_root = archive_root / "source"
    source_root.mkdir(parents=True, exist_ok=True)

    if input_path.is_file() and zipfile.is_zipfile(input_path):
        original = source_root / input_path.name
        shutil.copyfile(input_path, original)
        original_hash = sha256_file(original)
        if original_hash != sha256_file(input_path):
            raise RuntimeError("Byte-for-byte source copy verification failed")

        json_files: list[SourceJson] = []
        copied_files: list[dict] = []
        with zipfile.ZipFile(input_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                safe_member = _safe_zip_member(info.filename)
                rel = Path("extracted") / safe_member
                dest = source_root / rel
                digest, size = _stream_zip_member(zf, info, dest)
                copied_files.append({
                    "zip_member": info.filename,
                    "archive_relpath": str(Path("source") / rel),
                    "size": size,
                    "sha256": digest,
                    "crc32": f"{info.CRC:08x}",
                })
                if _looks_like_conversation_json(info.filename):
                    data = dest.read_bytes()
                    json_files.append(SourceJson(info.filename, str(Path("source") / rel), data, digest))
        if not json_files:
            raise ValueError("No conversations*.json file found in ZIP")
        return CapturedSource("zip", str(Path("source") / input_path.name), original_hash, json_files, copied_files)

    if input_path.is_file():
        data = input_path.read_bytes()
        original = source_root / input_path.name
        atomic_write_bytes(original, data)
        digest = sha256_bytes(data)
        if sha256_file(original) != digest:
            raise RuntimeError("Byte-for-byte source copy verification failed")
        return CapturedSource(
            "json",
            str(Path("source") / input_path.name),
            digest,
            [SourceJson(input_path.name, str(Path("source") / input_path.name), data, digest)],
            [{"archive_relpath": str(Path("source") / input_path.name), "size": len(data), "sha256": digest}],
        )

    if input_path.is_dir():
        copied_files: list[dict] = []
        json_files: list[SourceJson] = []
        for src in sorted(p for p in input_path.rglob("*") if p.is_file()):
            if src.is_symlink():
                raise ValueError(f"Refusing symlink in input tree: {src}")
            rel0 = src.relative_to(input_path)
            rel = Path("tree") / rel0
            dest = source_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            digest = sha256_file(dest)
            if digest != sha256_file(src):
                raise RuntimeError(f"Byte-for-byte source copy verification failed: {src}")
            size = dest.stat().st_size
            copied_files.append({"input_relpath": str(rel0), "archive_relpath": str(Path("source") / rel), "size": size, "sha256": digest})
            if _looks_like_conversation_json(src.name):
                json_files.append(SourceJson(str(rel0), str(Path("source") / rel), dest.read_bytes(), digest))
        if not json_files:
            raise ValueError("No conversations*.json file found in directory")
        return CapturedSource("directory", "source/tree", None, json_files, copied_files)

    raise FileNotFoundError(input_path)
