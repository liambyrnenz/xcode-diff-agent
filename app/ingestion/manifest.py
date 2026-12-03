from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .sources import Source


class SourceManifest:
    """Records what each source looked like when it was last ingested: a hash of the fetched
    bytes and the fetch time. Evals pin their documents with these hashes, so a change in
    Apple's pages shows up as drift instead of silently moving the results."""

    def __init__(self, path: Path):
        self._path = path
        self.entries: dict[str, dict[str, Any]] = (
            json.loads(path.read_text()) if path.exists() else {})

    def record(self, src: Source, content: bytes, chunks: int) -> None:
        self.entries[src.url] = {
            "sha256": hashlib.sha256(content).hexdigest(),
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "version": src.version,
            "source_type": src.source_type,
            "chunks": chunks,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self.entries, indent=2, sort_keys=True) + "\n")
