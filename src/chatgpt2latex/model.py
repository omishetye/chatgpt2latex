from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable


@dataclass(frozen=True)
class ConversationRef:
    source_file: str
    source_index: int
    conversation: dict[str, Any]


def conversations_from_document(doc: Any, source_file: str) -> list[ConversationRef]:
    if isinstance(doc, list):
        items = doc
    elif isinstance(doc, dict) and isinstance(doc.get("conversations"), list):
        items = doc["conversations"]
    elif isinstance(doc, dict) and ("mapping" in doc or "current_node" in doc or "title" in doc):
        items = [doc]
    else:
        raise ValueError(f"Unsupported conversation JSON shape in {source_file}")
    out = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"Conversation index {i} in {source_file} is not an object")
        out.append(ConversationRef(source_file, i, item))
    return out


def active_path_ids(conversation: dict[str, Any]) -> list[str]:
    mapping = conversation.get("mapping")
    current = conversation.get("current_node")
    # Public shared snapshots commonly carry a linear_conversation sequence rather
    # than current_node. Use its final node only for choosing the rendered branch;
    # the source object itself remains untouched and losslessly archived.
    if (not isinstance(current, str) or not isinstance(mapping, dict) or current not in mapping) and isinstance(conversation.get("linear_conversation"), list):
        for entry in reversed(conversation["linear_conversation"]):
            if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                candidate = entry["id"]
                if isinstance(mapping, dict) and candidate in mapping:
                    current = candidate
                    break
    if not isinstance(mapping, dict) or not isinstance(current, str) or current not in mapping:
        return []
    path: list[str] = []
    seen: set[str] = set()
    node_id: str | None = current
    while isinstance(node_id, str) and node_id in mapping and node_id not in seen:
        seen.add(node_id)
        path.append(node_id)
        node = mapping.get(node_id)
        if not isinstance(node, dict):
            break
        parent = node.get("parent")
        node_id = parent if isinstance(parent, str) else None
    path.reverse()
    return path


def ordered_node_ids(conversation: dict[str, Any]) -> list[str]:
    mapping = conversation.get("mapping")
    if not isinstance(mapping, dict):
        return []
    # JSON object order is preserved by Python; retain export order.
    return [str(k) for k in mapping.keys()]


def normalize_conversation(conversation: dict[str, Any]) -> dict[str, Any]:
    mapping = conversation.get("mapping") if isinstance(conversation.get("mapping"), dict) else {}
    active = active_path_ids(conversation)
    active_set = set(active)
    nodes = []
    for node_id in ordered_node_ids(conversation):
        node = mapping[node_id]
        node_obj = node if isinstance(node, dict) else {"_raw_non_object_node": node}
        message = node_obj.get("message") if isinstance(node_obj.get("message"), dict) else None
        role = None
        content_type = None
        if message:
            author = message.get("author")
            if isinstance(author, dict):
                role = author.get("role")
            content = message.get("content")
            if isinstance(content, dict):
                content_type = content.get("content_type")
        nodes.append({
            "node_id": node_id,
            "parent": node_obj.get("parent"),
            "children": node_obj.get("children"),
            "active_path": node_id in active_set,
            "role": role,
            "content_type": content_type,
            # Critical: retain the complete node, not a lossy projection.
            "source_node": node,
        })
    return {
        "schema": "chatgpt2latex.normalized.v1",
        "conversation_id": conversation.get("id") or conversation.get("conversation_id"),
        "title": conversation.get("title"),
        "current_node": conversation.get("current_node"),
        "active_path": active,
        "nodes": nodes,
        # All top-level fields, including unknown/future fields, are retained.
        "source_conversation": conversation,
    }



_READER_HIDDEN_CONTENT_TYPES = {
    "user_editable_context",
    "model_editable_context",
    "thoughts",
    "reasoning_recap",
    "execution_output",
    "tool_response",
    "computer_initialize_state",
    "computer_output",
    "tether_browsing_display",
}

_REDACTED_TOOL_PLACEHOLDER_RE = re.compile(
    r"^the output of this (?:plugin|tool) was redacted\.?$", re.IGNORECASE
)


def _message_role_value(message: dict[str, Any]) -> str:
    author = message.get("author")
    if isinstance(author, dict) and isinstance(author.get("role"), str):
        return author["role"].lower()
    return ""


def _message_content_type(message: dict[str, Any]) -> str:
    content = message.get("content")
    if isinstance(content, dict) and isinstance(content.get("content_type"), str):
        return content["content_type"].lower()
    return ""


def _message_plain_strings(message: dict[str, Any]) -> list[str]:
    content = message.get("content")
    if not isinstance(content, dict):
        return []
    out: list[str] = []
    parts = content.get("parts")
    if isinstance(parts, list):
        for part in parts:
            if isinstance(part, str):
                out.append(part)
            elif isinstance(part, dict):
                for key in ("text", "caption", "title"):
                    value = part.get(key)
                    if isinstance(value, str):
                        out.append(value)
                        break
    for key in ("text", "result"):
        value = content.get(key)
        if isinstance(value, str):
            out.append(value)
    return out


def is_reader_visible_message(message: dict[str, Any]) -> bool:
    """Return whether a message belongs in the clean reader-facing transcript.

    This is intentionally stricter than archival preservation. The archive keeps
    every node. Reader view mirrors the public transcript: user turns and final
    assistant answers only, excluding hidden context, reasoning, tool calls, tool
    results, plugin plumbing, and redaction placeholders.
    """
    metadata = message.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    if metadata.get("is_visually_hidden_from_conversation") is True:
        return False

    role = _message_role_value(message)
    if role not in {"user", "assistant"}:
        return False

    ctype = _message_content_type(message)
    if ctype in _READER_HIDDEN_CONTENT_TYPES:
        return False

    if role == "user":
        if metadata.get("is_user_system_message") is True:
            return False
    else:
        recipient = message.get("recipient")
        if isinstance(recipient, str) and recipient and recipient != "all":
            return False
        channel = message.get("channel")
        if not isinstance(channel, str):
            channel = metadata.get("channel") if isinstance(metadata.get("channel"), str) else None
        if isinstance(channel, str) and channel.lower() not in {"final"}:
            # In particular, analysis and commentary are intermediate/internal.
            return False

    strings = [s for s in _message_plain_strings(message) if s.strip()]
    if strings and all(_REDACTED_TOOL_PLACEHOLDER_RE.fullmatch(s.strip()) for s in strings):
        return False

    # Multimodal user messages may consist only of an image/file part, so do not
    # require a non-empty text string if structured parts are present.
    content = message.get("content")
    if isinstance(content, dict):
        parts = content.get("parts")
        if isinstance(parts, list) and any(
            (isinstance(p, str) and p.strip()) or isinstance(p, dict) for p in parts
        ):
            return True
        if any(isinstance(content.get(k), str) and content.get(k).strip() for k in ("text", "result")):
            return True
    return False


def reader_path_ids(conversation: dict[str, Any]) -> list[str]:
    """Active-branch node ids that the reader-facing TeX should display."""
    mapping = conversation.get("mapping")
    if not isinstance(mapping, dict):
        return []
    path = active_path_ids(conversation)
    if not path:
        path = ordered_node_ids(conversation)
    out: list[str] = []
    for node_id in path:
        node = mapping.get(node_id)
        if not isinstance(node, dict):
            continue
        message = node.get("message")
        if isinstance(message, dict) and is_reader_visible_message(message):
            out.append(node_id)
    return out

def iter_message_strings(conversation: dict[str, Any]):
    mapping = conversation.get("mapping")
    if not isinstance(mapping, dict):
        return
    for node_id, node in mapping.items():
        if not isinstance(node, dict):
            continue
        message = node.get("message")
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if not isinstance(content, dict):
            continue
        parts = content.get("parts")
        if isinstance(parts, list):
            for idx, part in enumerate(parts):
                if isinstance(part, str):
                    yield str(node_id), idx, part
