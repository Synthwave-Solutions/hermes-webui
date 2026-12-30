"""Skills language regression (ticket skills-language, reported 2026-08-26).

Many bundled skills are Dutch-authored, and governed users (like Stephen)
can be English-speaking. The governed system prompt must therefore carry a
language rule: respond in the user's language. The October 2026 rewrite of the
governance text states that in one line instead of a separate numbered rule. The single authoritative source is render_governance_block in
~/.hermes/scripts/governance_profile_sync.py, which writes the governance
block into every governed profile's SOUL.md between markers. These tests
pin the rule at that source so a template refactor cannot silently drop it.
"""
import importlib.util
import pathlib
import re
import sys
from types import SimpleNamespace

import pytest

SYNC_SCRIPT = pathlib.Path.home() / ".hermes" / "scripts" / "governance_profile_sync.py"


def _load_sync_module():
    if not SYNC_SCRIPT.is_file():
        pytest.skip("governance_profile_sync.py not installed on this host")
    spec = importlib.util.spec_from_file_location("governance_profile_sync_under_test", SYNC_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except ImportError as exc:  # hermes_cli lives in ~/.hermes/hermes-agent
        pytest.skip(f"sync script dependencies unavailable: {exc}")
    return module


def _fake_access(skills=("client-facing-contact",)):
    grants = SimpleNamespace(
        skills_load=frozenset(skills),
        cli_commands=frozenset(),
        mcp_servers=frozenset(),
        permissions=frozenset(),
        file_write_roots=(),
        cli_workdir_roots=(),
        workdir_roots=(),
        toolsets=(),
    )
    return SimpleNamespace(grants=grants, roles=frozenset(), groups=frozenset())


@pytest.fixture(scope="module")
def rendered_block():
    module = _load_sync_module()
    return module.render_governance_block(
        "stephen@synthwave.solutions", "Steve", _fake_access()
    )


def _execution_rules(block):
    """The rules that always apply, before the list of what this user may use."""
    return " ".join(block.split("Granted to this user by the governance policy", 1)[0].split())


def test_block_answers_in_the_users_language(rendered_block):
    # The rule names the user's language and nothing else, so neither a skill's
    # own language nor the language of shared documents can take its place.
    assert "Use the user's language" in _execution_rules(rendered_block)


def test_no_rule_prescribes_a_fixed_output_language(rendered_block):
    rules = _execution_rules(rendered_block)
    assert not re.search(r"\b(?:always|only)\b[^.]*\b(?:Dutch|English)\b", rules, re.I)


def test_language_rule_is_inside_the_managed_markers(rendered_block):
    module = _load_sync_module()
    assert rendered_block.startswith(module.GOV_BEGIN)
    assert rendered_block.rstrip().endswith(module.GOV_END)
