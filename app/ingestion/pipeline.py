from __future__ import annotations

import contextlib
import hashlib
import re

import httpx

from app.retrieval.store import Chunk, DocStore

from .manifest import SourceManifest
from .sources import Source

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE = re.compile(r"^\s*(```|~~~)")
_LEADING_COMMENT = re.compile(r"\A\s*<!--.*?-->", re.DOTALL)  # Apple's page metadata
_LIST_ITEM = re.compile(r"^([-*+]|\d+\.)\s")  # top level only: nested items stay with theirs


def _sections(md: str) -> list[tuple[str, str]]:
    """(heading path, body) pairs. Lines inside code fences are never headings."""
    sections: list[tuple[str, str]] = []
    path: list[tuple[int, str]] = []
    body: list[str] = []
    fenced = False

    def flush() -> None:
        heading = " > ".join(title for _, title in path) or "Introduction"
        sections.append((heading, "\n".join(body).strip("\n")))
        body.clear()

    for line in md.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
        m = None if fenced else _HEADING.match(line)
        if m:
            flush()
            level = len(m.group(1))
            path[:] = [h for h in path if h[0] < level] + [(level, m.group(2).strip())]
        else:
            body.append(line)
    flush()
    return sections


def _blocks(body: str) -> list[str]:
    """Split on blank lines, except inside code fences or before indented text,
    which continues the list item above it."""
    blocks: list[str] = []
    lines: list[str] = []
    fenced = False
    for line in [*body.split("\n"), ""]:
        if _FENCE.match(line):
            fenced = not fenced
        if line.strip() or fenced:
            lines.append(line)
        elif lines:
            block = "\n".join(lines)
            if blocks and block[0].isspace():
                blocks[-1] += "\n\n" + block
            else:
                blocks.append(block)
            lines = []
    if lines:  # unclosed fence
        blocks.append("\n".join(lines))
    return blocks


def _list_items(block: str) -> list[str]:
    items: list[list[str]] = []
    fenced = False
    for line in block.split("\n"):
        if not items or (not fenced and _LIST_ITEM.match(line)):
            items.append([line])
        else:
            items[-1].append(line)
        if _FENCE.match(line):
            fenced = not fenced
    return ["\n".join(i) for i in items]


def _pack(parts: list[tuple[str, str]], max_chars: int) -> list[str]:
    """Greedily join (separator, text) parts into strings of at most max_chars."""
    out: list[str] = []
    buf = ""
    for sep, text in parts:
        if buf and len(buf) + len(sep) + len(text) > max_chars:
            out.append(buf)
            buf = ""
        buf = buf + sep + text if buf else text
    if buf:
        out.append(buf)
    return out


# Ways to break up oversized text, gentlest first: (splitter, separator to rejoin with).
_SPLITTERS = [
    (_blocks, "\n\n"),
    (_list_items, "\n"),
    (lambda t: t.split("\n"), "\n"),
    (lambda t: re.split(r"(?<=[.!?])\s+", t), " "),
    (lambda t: t.split(" "), " "),
]


def _split(text: str, max_chars: int, level: int = 0) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    if level == len(_SPLITTERS):  # a single enormous word
        return [text[i:i + max_chars] for i in range(0, len(text), max_chars)]
    splitter, sep = _SPLITTERS[level]
    parts: list[tuple[str, str]] = []
    for piece in splitter(text):
        for i, sub in enumerate(_split(piece, max_chars, level + 1)):
            parts.append((sep if i == 0 else "\n", sub))
    return _pack(parts, max_chars)


def chunk_markdown(md: str, src: Source, max_chars: int = 2000) -> list[Chunk]:
    """One or more chunks per section, labelled with the full heading path. Long sections
    split between paragraphs, then list items, then (only if needed) within them."""
    chunks: list[Chunk] = []
    for heading, body in _sections(_LEADING_COMMENT.sub("", md)):
        if body.strip():
            chunks += [_mk(text, heading, src)
                       for text in _split(body, max_chars) if text.strip()]
    return chunks


def _mk(text: str, heading: str, src: Source) -> Chunk:
    text = text.strip("\n").rstrip()
    cid = hashlib.sha1(f"{src.url}|{heading}|{text}".encode()).hexdigest()[:16]
    return Chunk(cid, text, heading, src.version, src.source_type, src.url)


async def ingest(sources: list[Source], store: DocStore, manifest: SourceManifest | None = None,
                 client: httpx.AsyncClient | None = None) -> int:
    total = 0
    async with contextlib.AsyncExitStack() as stack:
        http = client or await stack.enter_async_context(
            httpx.AsyncClient(timeout=30, follow_redirects=True))
        for src in sources:
            r = await http.get(src.url)
            r.raise_for_status()
            # TODO: HTML sources need parsing (selectolax/bs4); md sources go straight through.
            chunks = chunk_markdown(r.text, src)
            store.add(chunks)
            if manifest:
                manifest.record(src, r.content, len(chunks))
            total += len(chunks)
    return total