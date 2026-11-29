from pathlib import Path

import pytest

from app.agent.tools import ToolRegistry
from app.facts.repo import FactsRepo
from app.retrieval.store import InMemoryKeywordStore


@pytest.fixture
def tools():
    return ToolRegistry(InMemoryKeywordStore(), FactsRepo(Path("data/xcode_versions.json")))


def test_offers_expected_tools(tools):
    assert [s.name for s in tools.specs] == [
        "search_docs", "diff_availability", "get_toolchain_requirements"]


async def test_facts_accept_a_bare_major_version(tools):
    out = await tools.call("get_toolchain_requirements", {"version": "26"})
    assert out.data["min_macos"] == "15.6"
    diff = await tools.call("diff_availability", {"from_version": "16.4", "to_version": "26"})
    assert diff.data["structured_diff"]["min_macos"] == {"from": "15.3", "to": "15.6"}
