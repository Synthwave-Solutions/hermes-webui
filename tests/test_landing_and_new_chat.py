"""Business partners land in their conversations; a big New chat button; 'Gesprekken' in Dutch."""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


def _read(name):
    return (STATIC / name).read_text(encoding="utf-8")


def _node(script, *args):
    run = subprocess.run(["node", "-e", script, *map(str, args)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return run.stdout


def test_new_chat_labels():
    assert "new_chat_button: 'Nieuw gesprek'" in _read("i18n/nl.js")
    assert "new_chat_button: 'New chat'" in _read("i18n/en.js")
    assert 'de chats en subsecties' not in _read("i18n/nl.js")


def test_big_new_chat_button_reuses_the_new_chat_handler():
    html = _read("index.html")
    m = re.search(r'<button[^>]*id="btnNewChatLarge"[^>]*>', html)
    assert m and "$('btnNewChat').click()" in m.group(0)
    assert html.index('id="btnNewChatLarge"') < html.index('id="sessionSearch"')
    assert ".new-chat-large{" in _read("workspace-clarity.css")


def test_dutch_help_says_gesprekken():
    src = _read("help-content.js")
    data = json.loads(src[src.index("{"):src.rindex("}") + 1])
    chat = data["nl"]["pages"]["chat"] if "nl" in data else None
    if chat is None:
        chat = next(v for k, v in data.items() if isinstance(v, dict) and "nl" in v)["nl"]["pages"]["chat"]
    assert chat["title"] == "Gesprekken"
    assert "chats" not in json.dumps(chat).lower().replace("gesprekken", "")


def test_landing_partners_start_in_conversations_admins_keep_studio():
    src = _read("workspace-shell.js")
    start = src.index("  function isAdmin(me)")
    end = src.index("  function applyStart()")
    script = src[start:end] + r'''
const assert=require('assert');
assert.strictEqual(startTarget('overview',{is_admin:false,roles:['member']}),'conversations');
assert.strictEqual(startTarget('overview',{roles:['member'],permissions:[]}),'conversations');
assert.strictEqual(startTarget('overview',{is_admin:true}),'overview');
assert.strictEqual(startTarget('overview',{roles:['admin']}),'overview');
assert.strictEqual(startTarget('conversations',{is_admin:true}),'conversations');
'''
    _node(script)
    assert "const target = startTarget(entry, window.__GOV_ME__);" in src
