"""A pinned chat stays at the top: new messages and sidebar sections never move it.

Regressions covered:
- sidebar sections pulled a pinned chat that had a section out of Pinned;
- local-turn and stream-done merges spread a session object that predates the
  last pin toggle over the sidebar row, dropping ``pinned``;
- the server done payload and save/load must keep ``pinned``.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _node(script, *args):
    run = subprocess.run(["node", "-e", script, *map(str, args)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr


def test_pinned_group_first_even_when_the_pinned_chat_has_a_section():
    script = r'''
const assert=require('assert');global.window={};global.t=k=>k;
require(process.argv[1]);const org=window.SynthPulseSidebarOrg;
const state={sections:[{id:'a',name:'Clients',parent:null}],assignments:{pin:'a',other:'a'},task_categories:{},task_grouping:'category_bot'};
const pin={session_id:'pin',title:'Pinned',pinned:true},other={session_id:'other',title:'Other'},free={session_id:'free',title:'Free'};
const rows=[pin,other,free];
const original=[{label:'Pinned',items:[pin],isPinned:true},{label:'Today',items:[other,free]}];
const groups=org.groups(original,rows,'all','',{},state);
assert.strictEqual(groups[0].isPinned,true,'Pinned is the first group');
assert.deepStrictEqual(groups[0].items.map(s=>s.session_id),['pin']);
const section=groups.find(g=>g.key==='section:a');
assert.deepStrictEqual(section.items.map(s=>s.session_id),['other'],'pinned chat not duplicated in its section');
'''
    _node(script, ROOT / "static" / "sidebar-organization.js")


def _function_source(src, name):
    start = src.index("function " + name + "(")
    depth = 0
    body = src.index("{\n", start)  # skip destructured parameter defaults
    for i in range(body, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[start:i + 1]
    raise AssertionError(name)


def test_turn_merges_keep_the_sidebar_pin_state():
    src = (ROOT / "static" / "sessions.js").read_text(encoding="utf-8")
    done = _function_source(src, "_markSessionCompletedInList")
    local = _function_source(src, "upsertActiveSessionForLocalTurn")
    script = done + "\n" + local + r'''
const assert=require('assert');
var _allSessions=[{session_id:'s',pinned:true,title:'Old',message_count:2},{session_id:'u',pinned:false,title:'U'}];
var _sessionStreamingById=new Map(), _sessionListSnapshotById=new Map();
function renderSessionListFromCache(){}
function _forgetObservedStreamingSession(){}
var S={session:{session_id:'s',pinned:false,title:'Old',message_count:2},messages:[]};
upsertActiveSessionForLocalTurn({title:'Old',messageCount:3});
assert.strictEqual(_allSessions[0].pinned,true,'local send keeps the pin');
_markSessionCompletedInList({session_id:'s',pinned:false,title:'Done',message_count:4});
assert.strictEqual(_allSessions[0].pinned,true,'stream done keeps the pin');
assert.strictEqual(_allSessions[0].title,'Done');
_markSessionCompletedInList({session_id:'u',pinned:true,title:'U2'});
assert.strictEqual(_allSessions[1].pinned,false,'a stale payload does not pin either');
'''
    _node(script)


def test_server_session_payload_and_save_keep_pinned(tmp_path, monkeypatch):
    from api import models
    from api.streaming import _session_payload_with_full_messages

    monkeypatch.setattr(models, "SESSION_DIR", tmp_path)
    monkeypatch.setattr(models, "SESSION_INDEX_FILE", tmp_path / "_index.json")
    s = models.Session(session_id="pinnedchat01", title="Pinned", pinned=True,
                       messages=[{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}])
    assert s.compact()["pinned"] is True
    assert _session_payload_with_full_messages(s)["pinned"] is True
    s.save()
    loaded = models.Session.load("pinnedchat01")
    assert loaded is not None and loaded.pinned is True
