"""Regression tests for the sidebar "Unassigned" project-filter chip.

Spliced from contributor PRs #1497 (Thanatos-Z) and #1513 (AlexeyDsov), which
both added the ability to filter the sidebar to sessions with no project_id
assigned. Lands here as a focused PR with the best of both:

- #1497's `NO_PROJECT_FILTER` sentinel (single state variable, no parallel
  boolean to keep in sync) and conditional rendering (only show the chip
  when there ARE unassigned sessions).
- #1497's dashed-border visual treatment to distinguish from real project
  chips.
- AlexeyDsov #1513's user need framing — "easy way to view sessions
  not yet organized into projects."

UI choice: label is "Unassigned" rather than #1497's "No project" or
#1513's "None" — clearer than both ("None" is ambiguous, "No project"
sounds like a status). Matches the conventional file-manager / task-tracker
mental model: "things not yet assigned to a category."

These tests pin the feature contract so a future refactor can't silently
break the chip.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
from pathlib import Path

JS = pathlib.Path(__file__).parent.parent / "static" / "sessions.js"
CSS = pathlib.Path(__file__).parent.parent / "static" / "style.css"


def _partition(rows, active_project):
    """Run the real sidebar partitioning and return the visible session ids."""
    src = (Path(__file__).parent.parent / "static" / "sessions.js").read_text(encoding="utf-8")
    start = src.index("function _partitionSidebarSessionRows(allMatched, activeSidForSidebar){")
    fn = src[start:src.index("\n}\n", start) + 2]
    script = (
        "const NO_PROJECT_FILTER='__none__',window={_showCliSessions:true};"
        "let _sessionSourceFilter='webui';const _showArchived=false,_archivedCliCount=0,_archivedWebuiCount=0;"
        "const _sidebarRowHasVisibleMessages=()=>true,_isCliSession=()=>false;"
        f"const _activeProject={json.dumps(active_project)};{fn}"
        f"console.log(JSON.stringify(_partitionSidebarSessionRows({json.dumps(rows)},null).sessionsRaw.map(s=>s.session_id)));"
    )
    result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _js() -> str:
    return JS.read_text(encoding="utf-8")


def _css() -> str:
    return CSS.read_text(encoding="utf-8")


def test_no_project_filter_sentinel_declared():
    """A stable sentinel constant identifies the "no project" filter state.

    Using a sentinel on the existing `_activeProject` variable (rather than
    a parallel `_showNoneProject` boolean) keeps the filter state to one
    place — no two-state-machine ambiguity, no risk of "All" + "Unassigned"
    both appearing active.
    """
    js = _js()
    assert "const NO_PROJECT_FILTER = '__none__';" in js, (
        "static/sessions.js must declare a NO_PROJECT_FILTER sentinel for "
        "the unassigned-sessions filter state"
    )


def test_unassigned_chip_filter_logic():
    """The render function must keep only rows without any project when the sentinel is active."""
    js = _js()
    assert "_activeProject===NO_PROJECT_FILTER" in js, (
        "renderSessionListFromCache must branch on the NO_PROJECT_FILTER sentinel"
    )
    assert "if(_activeProject===NO_PROJECT_FILTER){" in js, (
        "The Unassigned filter must select sessions without a project_id"
    )
    rows = [
        {"session_id": "loose"},
        {"session_id": "shared", "project_id": "p1"},
        {"session_id": "private", "private_project_id": "p2"},
    ]
    assert _partition(rows, "__none__") == ["loose"], (
        "The Unassigned filter must skip sessions with a shared or private project"
    )
    assert _partition(rows, None) == ["loose", "shared", "private"]


def test_unassigned_chip_only_shown_when_relevant():
    """The Unassigned chip should only render when there are unassigned sessions.

    In the common case where every session is already organized, hiding the
    chip keeps the project-bar uncluttered. The conditional also keeps the
    project-bar from rendering at all when there are NO projects AND NO
    unassigned sessions (e.g. brand-new install with one organized session
    — though that's vanishingly rare).
    """
    js = _js()
    assert "const hasUnprojected=profileFiltered.some(s=>!s.private_project_id&&!s.project_id);" in js, (
        "The render function must compute whether unassigned sessions exist"
    )
    assert "if(_allProjects.length>0||hasUnprojected){" in js, (
        "The project-bar must render when EITHER there are real projects OR "
        "there are unassigned sessions to filter to"
    )
    assert "if(hasUnprojected){" in js, (
        "The Unassigned chip must be conditionally rendered on hasUnprojected"
    )


def test_unassigned_chip_label_and_handler():
    """The chip label should be 'Unassigned' and clicking it should set the sentinel."""
    js = _js()
    assert "noneChip.textContent='Unassigned';" in js, (
        "The Unassigned chip must display the label 'Unassigned'"
    )
    assert "_setActiveProjectFilter(NO_PROJECT_FILTER)" in js, (
        "Clicking the Unassigned chip must route through the helper that sets "
        "the sentinel and refreshes the payload"
    )
    # Active-state contract — the chip must reflect when it's the active filter.
    assert "_activeProject===NO_PROJECT_FILTER?' active':''" in js, (
        "The Unassigned chip must apply the .active class when the filter is the "
        "current state"
    )


def test_unassigned_chip_visual_treatment():
    """A dashed border distinguishes the Unassigned chip from real project chips."""
    css = _css()
    assert ".project-chip.no-project{border-style:dashed;}" in css, (
        "The Unassigned chip must have a dashed border to read as a meta-filter "
        "rather than a real project"
    )
    js = _js()
    assert "noneChip.className='project-chip no-project" in js, (
        "The Unassigned chip must have the .no-project class for the dashed-border styling"
    )


def test_empty_state_message_for_unassigned_filter():
    """When the Unassigned filter is active and no sessions match, the empty-state
    message should be specific to that filter rather than generic project text."""
    js = _js()
    assert "'No unassigned sessions.'" in js, (
        "Empty-state copy must be specific when the Unassigned filter is active"
    )
    assert "_activeProject===NO_PROJECT_FILTER?'No unassigned sessions.':'No sessions in this project yet.'" in js, (
        "Empty-state copy must branch on the active filter"
    )


def test_all_chip_clear_clears_unassigned_filter_too():
    """Clicking 'All' must reset the filter unconditionally — including when
    the Unassigned filter is currently active.

    Using a sentinel value on `_activeProject` (rather than a parallel
    `_showNoneProject` boolean) makes this automatic: there's only one
    variable to clear, and 'All' already sets `_activeProject = null`.
    A regression where 'All' didn't reset the unassigned state would
    only happen if someone migrated to a parallel boolean.
    """
    js = _js()
    # Find the "All" chip handler. It must clear _activeProject to null and
    # NOT preserve any unassigned-flag state.
    assert "allChip.onclick=()=>{_setActiveProjectFilter(null);};" in js, (
        "The All chip handler must route through the helper that clears "
        "_activeProject and refreshes the filtered payload."
    )
