import copy
import json
from pathlib import Path

import pytest

from evals.case import CASES_DIR, agent_input, load_case, load_cases
from evals.checks import (
    build_run_metadata,
    check_pins,
    load_chunks,
    run_code_checks,
    verify_evidence,
)

CASE = load_case(CASES_DIR / "coding-intelligence-focused.yaml")
URL = CASE["documents"][0]["url"]
GOOD_TRACE = [{"tool": "search_docs",
               "args": {"query": "coding intelligence", "version": "26.0",
                        "source_type": "xcode_release_notes"}}]
GOOD_ANSWER = f"Xcode 26 adds a coding assistant... Source: {URL}"


def run(trace=GOOD_TRACE, answer=GOOD_ANSWER, citations=(URL,)):
    results = run_code_checks(CASE, answer=answer, citations=list(citations), tool_trace=trace)
    return {r.name: r for r in results}


def search(**args):
    return [{"tool": "search_docs", "args": {"query": "q", **args}}]


# ---- cases ----

def test_cases_load_with_unique_ids():
    cases = load_cases()
    assert cases and len({c["id"] for c in cases}) == len(cases)


def test_agent_input_joins_context_and_question():
    text = agent_input(CASE)
    assert text.startswith("Context: I'm upgrading to Xcode 26") and "\n\nQuestion: " in text


def test_every_required_point_has_evidence():
    for case in load_cases():
        assert case["required"]
        assert all(p["evidence"] for p in case["required"] + case.get("allowed", []))


# ---- checks on a run ----

def test_a_good_run_passes_every_check():
    results = run()
    assert all(r.passed for r in results.values()), results


def test_missing_expected_tool_fails():
    result = run(trace=[{"tool": "get_toolchain_requirements", "args": {"version": "26.0"}}])
    assert not result["expected_tools"].passed and "search_docs" in result["expected_tools"].detail


@pytest.mark.parametrize("args", [
    {"version": "16.4", "source_type": "xcode_release_notes"},   # another version
    {"source_type": "xcode_release_notes"},                       # no version limit
    {"version": "26.0"},                                          # no source limit
    {"version": "26.0", "source_type": "news"},                   # another source type
])
def test_search_outside_the_allowed_documents_fails_scope(args):
    assert not run(trace=search(**args))["scope"].passed


def test_a_bare_major_version_is_in_scope():
    assert run(trace=search(version="26", source_type="xcode_release_notes"))["scope"].passed


def test_one_bad_search_fails_even_if_others_are_fine():
    assert not run(trace=GOOD_TRACE + search(version="16.4", source_type="xcode_release_notes"))[
        "scope"].passed


def test_citing_the_page_without_md_is_accepted():
    assert run(answer=f"See {URL.removesuffix('.md')}")["cites_url"].passed


def test_answer_without_the_url_fails_even_if_tools_returned_it():
    assert not run(answer="Xcode 26 adds a coding assistant.")["cites_url"].passed


def test_extra_tools_and_outside_sources_are_recorded_but_not_graded():
    trace = GOOD_TRACE + [{"tool": "diff_availability", "args": {}}]
    result = run(trace=trace, citations=[URL, "https://example.com/other"])
    for name in ("unexpected_tools", "outside_sources"):
        assert not result[name].passed and not result[name].graded
    assert all(r.graded for n, r in result.items() if n not in ("unexpected_tools", "outside_sources"))


# ---- checks on the documents ----

CHUNKS = [{"url": URL, "heading": "H", "text": "alpha  beta\ngamma delta"}]


def case_with_quote(quote, heading="H"):
    case = copy.deepcopy(CASE)
    case["required"] = [{"id": "p", "point": "p", "evidence": [{"heading": heading, "quote": quote}]}]
    case["allowed"] = []
    return case


def test_evidence_matches_ignoring_whitespace_differences():
    assert all(r.passed for r in verify_evidence(case_with_quote("alpha beta gamma"), CHUNKS))


@pytest.mark.parametrize("quote, heading", [("alpha delta", "H"), ("alpha beta", "Other heading")])
def test_missing_or_misplaced_evidence_fails(quote, heading):
    assert not any(r.passed for r in verify_evidence(case_with_quote(quote, heading), CHUNKS))


def test_pins():
    def pinned(sha):
        case = copy.deepcopy(CASE)
        case["documents"][0]["sha256"] = sha
        return check_pins(case, {URL: {"sha256": "abc"}})[0]
    assert pinned("abc").passed
    assert "changed" in pinned("def").detail and not pinned("def").passed
    assert "no sha256" in pinned(None).detail
    assert "not in the ingestion manifest" in check_pins(
        {**CASE, "documents": [{"url": URL, "sha256": "abc"}]}, {})[0].detail


def test_run_metadata_ties_a_result_to_its_inputs():
    meta = build_run_metadata(
        provider="anthropic", model="claude-sonnet-5-5", system_prompt="prompt",
        manifest={URL: {"sha256": "abc", "fetched_at": "t", "chunks": 9}},
        git_commit="deadbeef", created_at="2026-12-03T00:00:00+00:00")
    assert meta["documents"] == {URL: {"sha256": "abc", "fetched_at": "t"}}
    assert meta["model"] == "claude-sonnet-5-5" and meta["git_commit"] == "deadbeef"
    assert len(meta["system_prompt_sha256"]) == 64


# ---- against the local ingested data (skipped when it hasn't been ingested) ----

DATA = Path("data")


@pytest.mark.skipif(not (DATA / "chunks.json").exists(), reason="run ingestion first")
def test_case_evidence_is_in_the_ingested_documents():
    chunks = load_chunks(DATA / "chunks.json")
    for case in load_cases():
        failed = [r for r in verify_evidence(case, chunks) if not r.passed]
        assert not failed, failed


@pytest.mark.skipif(not (DATA / "sources.json").exists(), reason="run ingestion first")
def test_cases_match_the_ingested_document_versions():
    manifest = json.loads((DATA / "sources.json").read_text())
    for case in load_cases():
        failed = [r for r in check_pins(case, manifest) if not r.passed]
        assert not failed, failed
