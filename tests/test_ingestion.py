from app.ingestion.pipeline import chunk_markdown
from app.ingestion.sources import Source

SRC = Source("https://example.com/notes.md", "xcode_release_notes", "26.0")


def chunk(md, **kw):
    return chunk_markdown(md, SRC, **kw)


def test_drops_leading_metadata_comment():
    chunks = chunk('<!--\n{"title": "hidden"}\n-->\n\n# Notes\n\nBody.')
    assert [(c.heading, c.text) for c in chunks] == [("Notes", "Body.")]


def test_keeps_full_heading_path():
    md = "# Notes\n\n## Swift\n\n#### Resolved Issues\n\na\n\n### Linker\n\nb\n\n## Device\n\nc"
    assert [c.heading for c in chunk(md)] == [
        "Notes > Swift > Resolved Issues", "Notes > Swift > Linker", "Notes > Device"]


def test_hash_lines_in_code_fences_are_not_headings():
    md = "# Notes\n\nRun:\n\n  ```\n# a shell comment\n\nmake\n  ```"
    chunks = chunk(md)
    assert len(chunks) == 1 and "# a shell comment\n\nmake" in chunks[0].text


def test_long_list_splits_between_items_keeping_nested_content():
    items = [f"- item {i} " + "x" * 40 + f"\n  - nested {i}\n\n  continuation {i}" for i in range(6)]
    chunks = chunk("# N\n\n" + "\n".join(items), max_chars=200)
    assert len(chunks) > 1
    assert all(len(c.text) <= 200 and c.text.startswith("- item") for c in chunks)
    for i, item in enumerate(items):
        assert sum(item in c.text for c in chunks) == 1, i


def test_oversized_text_is_split_without_losing_words():
    words = [f"word{i}" for i in range(300)]
    chunks = chunk("# N\n\n" + " ".join(words), max_chars=100)
    assert all(len(c.text) <= 100 for c in chunks)
    assert " ".join(c.text for c in chunks).split() == words


def test_ids_differ_when_only_later_text_differs():
    prefix = "same opening " * 10
    a, b = chunk(f"# N\n\n{prefix}one"), chunk(f"# N\n\n{prefix}two")
    assert a[0].id != b[0].id
