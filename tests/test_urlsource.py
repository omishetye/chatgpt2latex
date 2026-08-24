from __future__ import annotations

import json
from pathlib import Path

import pytest

from chatgpt2latex.model import active_path_ids
from chatgpt2latex.urlsource import (
    AcquiredConversation,
    UrlSourceError,
    build_archive_from_url,
    parse_chat_url,
    parse_share_html,
)


def shared_conversation():
    return {
        "title": "Shared fidelity & TeX_#",
        "conversation_id": "conv-share-1",
        "linear_conversation": [{"id": "root"}, {"id": "u1"}, {"id": "a1"}],
        "mapping": {
            "root": {"id": "root", "parent": None, "children": ["u1"], "message": None},
            "u1": {
                "id": "u1", "parent": "root", "children": ["a1"],
                "message": {
                    "id": "mu1", "author": {"role": "user"},
                    "content": {"content_type": "text", "parts": ["Hello % $ & _ # { } \\"]},
                    "metadata": {"future": {"kept": "yes"}},
                },
            },
            "a1": {
                "id": "a1", "parent": "u1", "children": [],
                "message": {
                    "id": "ma1", "author": {"role": "assistant"},
                    "content": {"content_type": "text", "parts": ["**Markdown**\n\n```py\nprint('x')\n```\n\nΩ 😂"]},
                    "metadata": {},
                },
            },
        },
        "unknown_share_field": {"opaque": ["a", "b"]},
    }


def modern_share_html(conversation: dict) -> bytes:
    loader = [
        None,
        "loaderData",
        3,
        {"routes/share.$shareId.($action)": 4},
        {"serverResponse": 5, "sharedConversationId": "share-1"},
        {"data": 6},
        conversation,
    ]
    encoded_loader_string = json.dumps(json.dumps(loader, ensure_ascii=False), ensure_ascii=False)
    html = (
        "<!doctype html><html><head><title>x</title></head><body>"
        "<script>const streamController={enqueue(x){return x;}};"
        f"streamController.enqueue({encoded_loader_string});</script>"
        "</body></html>"
    )
    return html.encode("utf-8")


def test_parse_public_share_payload_losslessly():
    conv = shared_conversation()
    raw = modern_share_html(conv)
    parsed, meta = parse_share_html(raw)
    assert parsed == conv
    assert meta["parser"] == "modern-loader-route"


def test_shared_linear_conversation_selects_render_path_without_mutating_source():
    conv = shared_conversation()
    before = json.loads(json.dumps(conv))
    assert active_path_ids(conv) == ["root", "u1", "a1"]
    assert conv == before
    assert "current_node" not in conv


def test_url_validation():
    x = parse_chat_url("https://chatgpt.com/share/abc")
    assert x.conversation_id == "abc"
    with pytest.raises(UrlSourceError, match="Only public ChatGPT share links"):
        parse_chat_url("https://chatgpt.com/c/def")
    with pytest.raises(UrlSourceError):
        parse_chat_url("https://evil.example/share/abc")
    with pytest.raises(UrlSourceError):
        parse_chat_url("http://chatgpt.com/share/abc")


def test_url_build_reparses_archived_html(monkeypatch, tmp_path: Path):
    conv = shared_conversation()
    raw = modern_share_html(conv)

    def fake_acquire(url: str):
        return AcquiredConversation(
            source_url=url,
            method="chatgpt-public-share-html",
            conversation=conv,
            raw_name="shared-page.html",
            raw_bytes=raw,
            parser_meta={"parser": "modern-loader-route"},
        )

    monkeypatch.setattr("chatgpt2latex.urlsource.acquire_chat_url", fake_acquire)
    out = tmp_path / "archive"
    report = build_archive_from_url(
        "https://chatgpt.com/share/share-1",
        out,
    )
    assert report["ok"], report
    names = {c["name"] for c in report["checks"]}
    assert any("share HTML reparses to exact conversation" in n for n in names)
    assert (out / "source" / "tree" / "shared-page.html").read_bytes() == raw
    archived = json.loads((out / "source" / "tree" / "conversations.json").read_text(encoding="utf-8"))
    assert archived == conv
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_scope"] == "chatgpt-public-share"
    assert manifest["authentication_used"] is False
    assert manifest["acquisition_method"] == "chatgpt-public-share-html"


def test_private_url_rejected_before_network(monkeypatch):
    from chatgpt2latex.urlsource import acquire_chat_url

    def forbidden_network(*args, **kwargs):
        raise AssertionError("network must not be touched for an unsupported private URL")

    monkeypatch.setattr("chatgpt2latex.urlsource.requests.get", forbidden_network)
    with pytest.raises(UrlSourceError, match="Only public ChatGPT share links"):
        acquire_chat_url("https://chatgpt.com/c/private-conversation-id")


def test_public_url_security_validation():
    with pytest.raises(UrlSourceError, match="Credentials must not be embedded"):
        parse_chat_url("https://user:secret@chatgpt.com/share/abc")
    with pytest.raises(UrlSourceError, match="standard HTTPS port"):
        parse_chat_url("https://chatgpt.com:444/share/abc")


def test_private_convert_rejected_before_output_is_touched(tmp_path: Path):
    from chatgpt2latex.cli import _convert

    out = tmp_path / "existing"
    out.mkdir()
    sentinel = out / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")
    with pytest.raises(UrlSourceError, match="Only public ChatGPT share links"):
        _convert("https://chatgpt.com/c/private-id", out, force=True)
    assert sentinel.read_text(encoding="utf-8") == "keep"
