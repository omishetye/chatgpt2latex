from __future__ import annotations

import json
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Iterable
from urllib.parse import urlparse

import requests

from .archive import build_archive
from .util import sha256_bytes


MAX_PAGE_BYTES = 64 * 1024 * 1024
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}


class UrlSourceError(RuntimeError):
    pass



@dataclass(frozen=True)
class ChatUrl:
    url: str
    conversation_id: str


@dataclass(frozen=True)
class AcquiredConversation:
    source_url: str
    method: str
    conversation: dict[str, Any]
    raw_name: str
    raw_bytes: bytes
    parser_meta: dict[str, Any]


class _ScriptCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._in_script = False
        self._attrs: dict[str, str] = {}
        self._chunks: list[str] = []
        self.scripts: list[tuple[dict[str, str], str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "script":
            self._in_script = True
            self._attrs = {k: (v or "") for k, v in attrs}
            self._chunks = []

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_script:
            self.scripts.append((self._attrs, "".join(self._chunks)))
            self._in_script = False
            self._attrs = {}
            self._chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_script:
            self._chunks.append(data)


def parse_chat_url(value: str) -> ChatUrl:
    parsed = urlparse(value)
    if parsed.scheme != "https":
        raise UrlSourceError("ChatGPT URL must use https://")
    host = (parsed.hostname or "").lower().rstrip(".")
    if host != "chatgpt.com":
        raise UrlSourceError(f"Unsupported host {host!r}; expected chatgpt.com")
    if parsed.username is not None or parsed.password is not None:
        raise UrlSourceError("Credentials must not be embedded in a ChatGPT share URL")
    try:
        port = parsed.port
    except ValueError as exc:
        raise UrlSourceError("Invalid port in ChatGPT share URL") from exc
    if port not in {None, 443}:
        raise UrlSourceError("ChatGPT share URL must use the standard HTTPS port")
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) != 2 or parts[0] != "share" or not parts[1]:
        raise UrlSourceError(
            "Only public ChatGPT share links are supported; expected "
            "https://chatgpt.com/share/<id>"
        )
    return ChatUrl(value, parts[1])


def _scripts(html: str) -> list[tuple[dict[str, str], str]]:
    parser = _ScriptCollector()
    parser.feed(html)
    parser.close()
    return parser.scripts


def _extract_loader(html: str) -> list[Any] | None:
    """Extract ChatGPT's flattened React/Remix loader from a modern share page."""
    decoder = json.JSONDecoder()
    needle = "streamController.enqueue("
    for _attrs, text in _scripts(html):
        if needle not in text:
            continue
        pos = 0
        while True:
            anchor = text.find(needle, pos)
            if anchor < 0:
                break
            anchor += len(needle)
            close = text.find(");", anchor)
            quote = text.find('"', anchor)
            if quote >= 0 and (close < 0 or quote < close):
                try:
                    chunk, end = decoder.raw_decode(text, quote)
                except json.JSONDecodeError:
                    pos = anchor + 1
                    continue
                pos = end
            else:
                if close < 0:
                    break
                chunk = text[anchor:close].strip()
                if chunk.startswith("(") and chunk.endswith(")"):
                    chunk = chunk[1:-1].strip()
                pos = close + 2
            if isinstance(chunk, str):
                candidate = chunk.strip()
                if candidate.startswith("["):
                    try:
                        parsed = json.loads(candidate)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(parsed, list):
                        return parsed
    return None


def _decode_loader(loader: list[Any]) -> dict[str, Any]:
    """Resolve integer references in the flattened loader without discarding unknown fields."""
    cache: dict[int, Any] = {}

    def decode_key(key: Any) -> str:
        if isinstance(key, str) and key.startswith("_") and key[1:].isdigit():
            idx = int(key[1:])
            if 0 <= idx < len(loader) and isinstance(loader[idx], str):
                return loader[idx]
        return str(key)

    def resolve(value: Any) -> Any:
        # bool is an int subclass; do not treat True/False as references.
        if type(value) is int:
            if value in cache:
                return cache[value]
            if 0 <= value < len(loader):
                cache[value] = None  # cycle guard
                resolved = resolve(loader[value])
                cache[value] = resolved
                return resolved
            return value
        if isinstance(value, list):
            return [resolve(v) for v in value]
        if isinstance(value, dict):
            return {decode_key(k): resolve(v) for k, v in value.items()}
        return value

    out: dict[str, Any] = {}
    it = iter(loader[1:])
    for key in it:
        try:
            value = next(it)
        except StopIteration:
            break
        if isinstance(key, str) and key not in out:
            out[key] = resolve(value)
    return out


def _conversation_score(obj: Any) -> int:
    if not isinstance(obj, dict):
        return -1
    score = 0
    if isinstance(obj.get("mapping"), dict):
        score += 10
    if isinstance(obj.get("linear_conversation"), list):
        score += 5
    if isinstance(obj.get("current_node"), str):
        score += 4
    if isinstance(obj.get("title"), str):
        score += 2
    if "update_time" in obj:
        score += 1
    return score


def _walk_dicts(root: Any) -> Iterable[dict[str, Any]]:
    stack = [root]
    seen: set[int] = set()
    while stack:
        value = stack.pop()
        if isinstance(value, (dict, list)):
            ident = id(value)
            if ident in seen:
                continue
            seen.add(ident)
        if isinstance(value, dict):
            yield value
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)


def _best_conversation(root: Any) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    best_score = -1
    for obj in _walk_dicts(root):
        score = _conversation_score(obj)
        if score > best_score:
            best, best_score = obj, score
    return best if best_score >= 10 else None


def parse_share_html(html_bytes: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        html = html_bytes.decode("utf-8")
    except UnicodeDecodeError:
        html = html_bytes.decode("utf-8", errors="surrogateescape")

    loader = _extract_loader(html)
    if loader is not None:
        decoded = _decode_loader(loader)
        # Prefer the documented-by-observation route shape, then use a structural fallback.
        loader_data = decoded.get("loaderData")
        if isinstance(loader_data, dict):
            route = loader_data.get("routes/share.$shareId.($action)")
            if isinstance(route, dict):
                sr = route.get("serverResponse")
                if isinstance(sr, dict) and isinstance(sr.get("data"), dict):
                    data = sr["data"]
                    if _conversation_score(data) >= 10:
                        return data, {
                            "parser": "modern-loader-route",
                            "shared_conversation_id": route.get("sharedConversationId"),
                        }
        candidate = _best_conversation(decoded)
        if candidate is not None:
            return candidate, {"parser": "modern-loader-structural-fallback"}

    # Older share pages used __NEXT_DATA__ JSON.
    for attrs, text in _scripts(html):
        if attrs.get("id") != "__NEXT_DATA__" or not text.strip():
            continue
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            continue
        candidate = _best_conversation(payload)
        if candidate is not None:
            return candidate, {"parser": "legacy-next-data"}

    raise UrlSourceError("Could not locate a structured ChatGPT conversation payload in the shared page")


def _get_limited(url: str, *, headers: dict[str, str], timeout: float = 30.0, attempts: int = 3) -> tuple[bytes, str]:
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            with requests.get(url, headers=headers, timeout=timeout, stream=True, allow_redirects=True) as response:
                response.raise_for_status()
                final = urlparse(response.url)
                if (final.hostname or "").lower().rstrip(".") != "chatgpt.com":
                    raise UrlSourceError(f"Unexpected redirect away from chatgpt.com: {response.url}")
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > MAX_PAGE_BYTES:
                        raise UrlSourceError(f"Share page exceeds {MAX_PAGE_BYTES} bytes")
                    chunks.append(chunk)
                return b"".join(chunks), response.url
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
            last = exc
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status is not None and status < 500 and status != 429:
                break
            if attempt + 1 < attempts:
                time.sleep(1.5 * (attempt + 1))
    raise UrlSourceError(f"Failed to fetch ChatGPT URL: {last}") from last


def acquire_public_share(chat_url: ChatUrl) -> AcquiredConversation:
    raw, final_url = _get_limited(chat_url.url, headers={**DEFAULT_HEADERS, "Referer": "https://chatgpt.com/"})
    conversation, meta = parse_share_html(raw)
    return AcquiredConversation(
        source_url=final_url,
        method="chatgpt-public-share-html",
        conversation=conversation,
        raw_name="shared-page.html",
        raw_bytes=raw,
        parser_meta=meta,
    )


def acquire_chat_url(url: str) -> AcquiredConversation:
    """Acquire one public ChatGPT shared-conversation snapshot.

    Authentication, private /c/ conversations, browser automation, cookies, and
    bearer tokens are intentionally outside the scope of this build.
    """
    return acquire_public_share(parse_chat_url(url))


def _canonical_json_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False) + "\n").encode("utf-8")


def build_archive_from_acquired(
    acquired: AcquiredConversation,
    output_dir: Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Build and validate an archive from an already-acquired public share.

    Keeping this separate from :func:`build_archive_from_url` lets the CLI fetch
    the conversation exactly once, derive a default output directory from the
    conversation title, and then archive those same acquired bytes.
    """
    with TemporaryDirectory(prefix="chatgpt2latex-url-") as tmp:
        root = Path(tmp)
        # Preserve the exact acquisition response/page first.
        (root / acquired.raw_name).write_bytes(acquired.raw_bytes)
        canonical = _canonical_json_bytes(acquired.conversation)
        # Public share pages need a derived structured JSON file beside the exact HTML bytes.
        conv_path = root / "conversations.json"
        conv_path.write_bytes(canonical)
        acquisition = {
            "schema": "chatgpt2latex.acquisition.v1",
            "source_url": acquired.source_url,
            "method": acquired.method,
            "raw_relpath": acquired.raw_name,
            "raw_sha256": sha256_bytes(acquired.raw_bytes),
            "conversation_relpath": "conversations.json",
            "conversation_semantic_sha256": sha256_bytes(canonical),
            "parser_meta": acquired.parser_meta,
        }
        (root / "acquisition.json").write_bytes(_canonical_json_bytes(acquisition))
        report = build_archive(root, output_dir, force=force)

    # Attach provenance to the root manifest after the ordinary archive has been validated,
    # then revalidate with URL-specific checks.
    manifest_path = output_dir.resolve() / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["source_url"] = acquired.source_url
    manifest["source_scope"] = "chatgpt-public-share"
    manifest["authentication_used"] = False
    manifest["acquisition_method"] = acquired.method
    manifest_path.write_bytes(_canonical_json_bytes(manifest))

    from .archive import validate_archive
    report = validate_archive(output_dir)
    (output_dir.resolve() / "validation.json").write_bytes(_canonical_json_bytes(report))
    return report

def build_archive_from_url(
    url: str,
    output_dir: Path,
    *,
    force: bool = False,
) -> dict[str, Any]:
    return build_archive_from_acquired(acquire_chat_url(url), output_dir, force=force)

