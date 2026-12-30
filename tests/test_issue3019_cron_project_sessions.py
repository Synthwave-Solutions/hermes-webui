"""Regression tests for #3019 cron sessions under the Cron Jobs project."""

import json
import subprocess
from pathlib import Path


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


def test_project_assigned_cron_rows_are_returned_but_default_hidden():
    from api.models import _include_project_hidden_background_sidebar_sessions

    visible = [
        {"session_id": "webui-1", "title": "Normal", "message_count": 1, "project_id": None},
    ]
    candidates = visible + [
        {
            "session_id": "cron_visible",
            "source_tag": "cron",
            "title": "Cron output",
            "message_count": 2,
            "project_id": "cron-project",
        },
        {
            "session_id": "cron_unassigned",
            "source_tag": "cron",
            "title": "Cron output",
            "message_count": 2,
            "project_id": None,
        },
        {
            "session_id": "cron_empty",
            "source_tag": "cron",
            "title": "Cron output",
            "message_count": 0,
            "project_id": "cron-project",
        },
    ]

    rows = _include_project_hidden_background_sidebar_sessions(candidates, visible)

    by_id = {row["session_id"]: row for row in rows}
    assert set(by_id) == {"webui-1", "cron_visible"}
    assert by_id["cron_visible"]["default_hidden"] is True


def test_agent_side_cron_rows_keep_project_chip_visibility():
    from api.routes import _dedupe_cli_sidebar_sessions_for_api

    represented_webui_ids = {"webui-1"}
    cli_rows = [
        {
            "session_id": "cli-normal",
            "source_tag": "cli",
            "title": "Manual deployment notes",
            "message_count": 1,
            "updated_at": 5,
        },
        {
            "session_id": "cron-agent-project",
            "source_tag": "cron",
            "title": "Cron agent run",
            "message_count": 3,
            "project_id": "cron-project",
            "updated_at": 4,
        },
        {
            "session_id": "cron-agent-unassigned",
            "source_tag": "cron",
            "title": "Cron hidden",
            "message_count": 3,
            "updated_at": 3,
        },
        {
            "session_id": "cron-agent-empty",
            "source_tag": "cron",
            "title": "Cron empty",
            "message_count": 0,
            "project_id": "cron-project",
            "updated_at": 2,
        },
        {
            "session_id": "webui-1",
            "source_tag": "cli",
            "title": "Duplicate imported copy",
            "message_count": 1,
        },
    ]

    rows = _dedupe_cli_sidebar_sessions_for_api(cli_rows, represented_webui_ids)

    by_id = {row["session_id"]: row for row in rows}
    assert set(by_id) == {"cli-normal", "cron-agent-project"}
    assert by_id["cron-agent-project"]["default_hidden"] is True


def test_session_list_project_filter_can_reveal_default_hidden_cron_rows():
    rows = [
        {"session_id": "chat", "project_id": None},
        {"session_id": "cron", "project_id": "cron-project", "default_hidden": True},
        {"session_id": "loose-cron", "project_id": None, "default_hidden": True},
        {"session_id": "private-cron", "private_project_id": "mine", "project_id": "cron-project", "default_hidden": True},
    ]
    assert _partition(rows, None) == ["chat"]
    assert _partition(rows, "__none__") == ["chat"]
    assert _partition(rows, "cron-project") == ["cron"]
    # A chat linked to a private project is listed there, not under the shared one.
    assert _partition(rows, "mine") == ["private-cron"]
