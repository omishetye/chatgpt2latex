from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def encode_text_lossless(text: str) -> bytes:
    # surrogatepass preserves even unusual JSON escape sequences after parsing.
    return text.encode("utf-8", errors="surrogatepass")


def decode_text_lossless(data: bytes) -> str:
    return data.decode("utf-8", errors="surrogatepass")


def write_json_semantic(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # ensure_ascii=True makes lone surrogate code points serializable while
    # preserving exact Python string semantics on reload.
    payload = json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    path.write_text(payload + "\n", encoding="utf-8")


def read_json_bytes(data: bytes) -> Any:
    # Standard ChatGPT exports are UTF-8 JSON. utf-8-sig tolerates an optional BOM.
    return json.loads(data.decode("utf-8-sig"))


def safe_slug(value: str, fallback: str = "conversation", max_len: int = 80) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9._-]+", "-", value)
    value = value.strip("-._") or fallback
    return value[:max_len]


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
