"""Regression tests for v0.50.254 Opus pre-release follow-ups.

Apr 2026 v0.50.254 batch added per-tab session URL anchors (#1392). Opus advisor
flagged that the new popstate handler was missing the same `S.busy` guard the
storage-event handler had — a user mid-stream who hits browser Back would lose
their active turn the same way cross-tab churn used to do. Adds the guard.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_popstate_handler_guards_busy_state():
    """Browser back/forward must not switch sessions while a stream is live.

    The new `popstate` handler in `static/sessions.js` (added by #1392) has to
    mirror the `S.busy` guard that the cross-tab storage handler had. Otherwise
    a user mid-stream who absent-mindedly hits Back will get yanked out of their
    active turn — exactly the regression the storage-event guard was added to
    prevent.
    """
    src = (REPO / "static" / "sessions.js").read_text(encoding="utf-8")
    popstate_idx = src.find("addEventListener('popstate'")
    assert popstate_idx != -1, "popstate handler missing from sessions.js"
    end = src.index("\n  });", popstate_idx) + len("\n  });")
    handler = "window." + src[popstate_idx:end]

    def go_back(*, busy, target, panel="chat"):
        script = f"""
const calls=[];let handler;
const window={{addEventListener:(_,fn)=>{{handler=fn;}},location:{{search:''}}}};
const S={{busy:{json.dumps(busy)},session:{{session_id:'current'}}}};
let _currentPanel={json.dumps(panel)};
const _sessionIdFromLocation=()=>{json.dumps(target)};
const showToast=()=>calls.push('toast');
const switchPanel=async name=>{{calls.push('panel:'+name);return true;}};
const loadSession=async sid=>calls.push('load:'+sid);
{handler}
handler().then(()=>console.log(JSON.stringify(calls)));
"""
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    assert go_back(busy=True, target="other") == ["toast"], (
        "popstate handler must check S.busy before calling loadSession(), "
        "otherwise mid-stream users lose their turn when they hit browser Back."
    )
    # Leaving or returning to the running chat never reloads or replaces it.
    assert go_back(busy=True, target=None) == []
    assert go_back(busy=True, target="current", panel="tasks") == ["panel:chat"]
    assert go_back(busy=False, target="other") == ["load:other"]
