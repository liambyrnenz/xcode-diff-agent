from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

CASES_DIR = Path(__file__).parent / "cases"
_REQUIRED_KEYS = ("id", "type", "context", "question", "documents", "required",
                  "unsupported", "code_checks")


def load_case(path: Path) -> dict[str, Any]:
    case = yaml.safe_load(path.read_text())
    missing = [k for k in _REQUIRED_KEYS if k not in case]
    if missing:
        raise ValueError(f"{path.name}: missing {missing}")
    if case["id"] != path.stem:
        raise ValueError(f"{path.name}: id {case['id']!r} should match the file name")
    return case


def load_cases(directory: Path = CASES_DIR) -> list[dict[str, Any]]:
    return [load_case(p) for p in sorted(directory.glob("*.yaml"))]


def agent_input(case: dict[str, Any]) -> str:
    """What the agent is asked. Until the tool has a context field, the two are joined."""
    return f"Context: {case['context']}\n\nQuestion: {case['question']}"
