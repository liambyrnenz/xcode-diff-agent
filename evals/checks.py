"""Checks that need no model: run on what the agent did, and on the pinned documents."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.versions import normalise_version


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""
    graded: bool = True  # False: recorded for information, never affects pass or fail


def _urls(case: dict[str, Any]) -> list[str]:
    return [d["url"] for d in case["documents"]]


def _words(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# ---- checks on a run ----

def run_code_checks(case: dict[str, Any], *, answer: str, citations: list[str],
                    tool_trace: list[dict]) -> list[CheckResult]:
    checks = case["code_checks"]
    results: list[CheckResult] = []
    tools = checks.get("tools", {})
    called = [t["tool"] for t in tool_trace]

    expected = tools.get("expected", [])
    absent = [t for t in expected if t not in called]
    results.append(CheckResult(
        "expected_tools", not absent,
        f"not called: {absent}" if absent else f"called: {sorted(set(expected))}"))

    results.append(_scope(tools, tool_trace))

    extra = sorted(set(called) - set(expected))
    results.append(CheckResult("unexpected_tools", not extra,
                               f"also called: {extra}" if extra else "", graded=False))
    outside = sorted(set(citations) - set(_urls(case)))
    results.append(CheckResult("outside_sources", not outside,
                               f"returned by tools: {outside}" if outside else "", graded=False))

    url = checks.get("answer", {}).get("cites_url")
    if url:
        stem = url.removesuffix(".md")  # the model may cite the page without ".md"
        results.append(CheckResult("cites_url", stem in answer,
                                   "" if stem in answer else f"answer doesn't mention {url}"))
    return results


def _scope(tools: dict[str, Any], tool_trace: list[dict]) -> CheckResult:
    """Every search_docs call must name an allowed version and source type. A call that leaves
    one out is not limited to the allowed documents, so it counts as outside."""
    versions = {normalise_version(v) for v in tools.get("allowed_versions", [])}
    types = set(tools.get("allowed_source_types", []))
    problems = []
    for call in (t for t in tool_trace if t["tool"] == "search_docs"):
        args = call.get("args", {})
        v, s = args.get("version"), args.get("source_type")
        if versions and (v is None or normalise_version(v) not in versions):
            problems.append(f"version={v!r}")
        if types and s not in types:
            problems.append(f"source_type={s!r}")
    return CheckResult("scope", not problems,
                       "search_docs called with " + ", ".join(problems) if problems else "")


# ---- checks on the documents ----

def load_chunks(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text())


def verify_evidence(case: dict[str, Any], chunks: list[dict[str, Any]]) -> list[CheckResult]:
    """Every quoted passage in the rubric must appear, word for word, in a stored chunk under
    the same heading, so the required and allowed points are grounded in the documents."""
    urls = set(_urls(case))
    results = []
    for group in ("required", "allowed"):
        for point in case.get(group, []):
            for ev in point["evidence"]:
                quote = _words(ev["quote"])
                found = any(c["url"] in urls and c["heading"] == ev["heading"]
                            and quote in _words(c["text"]) for c in chunks)
                results.append(CheckResult(
                    f"evidence:{group}:{point['id']}", found,
                    "" if found else f"not found under {ev['heading']!r}: {quote[:60]}..."))
    return results


def check_pins(case: dict[str, Any], manifest: dict[str, dict[str, Any]]) -> list[CheckResult]:
    """Compare the hashes pinned in the case with what was last ingested."""
    results = []
    for doc in case["documents"]:
        url, pinned = doc["url"], doc.get("sha256")
        current = manifest.get(url, {}).get("sha256")
        if not pinned:
            results.append(CheckResult(f"pin:{url}", False, "case has no sha256 pinned"))
        elif current is None:
            results.append(CheckResult(f"pin:{url}", False, "not in the ingestion manifest"))
        else:
            results.append(CheckResult(
                f"pin:{url}", pinned == current,
                "" if pinned == current else "document changed since the case was written"))
    return results


# ---- run metadata ----

def build_run_metadata(*, provider: str, model: str, system_prompt: str,
                       manifest: dict[str, dict[str, Any]], git_commit: str | None,
                       created_at: str) -> dict[str, Any]:
    """What to store with every eval result, so a score can be tied to what produced it."""
    import hashlib
    return {
        "created_at": created_at,
        "git_commit": git_commit,
        "provider": provider,
        "model": model,
        "system_prompt_sha256": hashlib.sha256(system_prompt.encode()).hexdigest(),
        "documents": {url: {"sha256": e.get("sha256"), "fetched_at": e.get("fetched_at")}
                      for url, e in sorted(manifest.items())},
    }
