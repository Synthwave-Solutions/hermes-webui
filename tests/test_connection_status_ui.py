"""My connections page: settings wiring, i18n keys and rendering."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INDEX = (ROOT / "static" / "index.html").read_text()
PANELS = (ROOT / "static" / "panels.js").read_text()
SOURCE = (ROOT / "static" / "connection-status.js").read_text()
KEYS = [
    "settings_tab_connections", "connections_meta", "connections_recheck", "connections_checking",
    "connections_checked_at", "connections_refresh_limited", "connections_empty", "connections_load_failed",
    "connections_status_ok", "connections_status_fail", "connections_status_not_configured",
    "connections_status_timeout",
]


def test_settings_menu_pane_and_script_are_wired():
    assert 'data-settings-section="connections"' in INDEX
    assert 'data-i18n="settings_tab_connections"' in INDEX
    assert 'id="settingsPaneConnections"' in INDEX
    assert 'onclick="loadConnectionStatus(true)"' in INDEX
    assert 'data-i18n="connections_recheck"' in INDEX
    assert 'id="connectionStatusSummary" class="conn-status-summary" role="status" aria-live="polite"' in INDEX
    assert INDEX.index("static/panels.js") < INDEX.index("static/connection-status.js")
    assert "name==='connections'" in PANELS and "connections:'Connections'" in PANELS
    assert "if(section==='connections'&&typeof loadConnectionStatus==='function') loadConnectionStatus(false);" in PANELS


def test_page_calls_only_the_own_status_route():
    assert "/api/connections/status?" in SOURCE
    assert "refresh=1" in SOURCE and "lang=" in SOURCE
    assert set(re.findall(r"/api/[a-z/]+", SOURCE)) == {"/api/connections/status"}


def _keys(path, indent):
    text = path.read_text()
    return {k: re.search(rf"^{indent}{k}: '([^']*)',$", text, re.M) for k in KEYS}


def test_i18n_keys_in_english_and_dutch_without_dashes():
    en = _keys(ROOT / "static" / "i18n" / "en.js", "    ")
    nl = _keys(ROOT / "static" / "i18n" / "nl.js", "  ")
    assert all(en.values()) and all(nl.values())
    assert nl["settings_tab_connections"].group(1) == "Mijn koppelingen"
    assert en["settings_tab_connections"].group(1) == "My connections"
    assert [nl[f"connections_status_{s}"].group(1) for s in ("ok", "fail", "not_configured", "timeout")] == [
        "Werkt", "Werkt niet", "Niet ingericht", "Geen antwoord"]
    assert nl["connections_recheck"].group(1) == "Opnieuw controleren"
    for match in list(en.values()) + list(nl.values()):
        assert "\u2013" not in match.group(1) and "\u2014" not in match.group(1)


def test_css_uses_theme_tokens():
    css = (ROOT / "static" / "style.css").read_text()
    block = css[css.index("/* My connections (Settings)"):]
    assert "var(--success)" in block and "var(--error)" in block and "var(--muted)" in block
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", block)


_DRIVER = r"""
const fs=require('fs');
const els={};
function el(id){return els[id]||(els[id]={id,innerHTML:'',textContent:'',disabled:false,attrs:{},
  setAttribute(k,v){this.attrs[k]=v;},removeAttribute(k){delete this.attrs[k];}});}
['connectionStatusList','connectionStatusSummary','btnConnectionStatusRefresh'].forEach(el);
global.document={getElementById:id=>els[id]||null,documentElement:{lang:'nl'}};
global.window=global;
global._localeCode='nl';
const nl={connections_status_ok:'Werkt',connections_status_fail:'Werkt niet',connections_status_not_configured:'Niet ingericht',
  connections_status_timeout:'Geen antwoord',connections_checked_at:'Gecontroleerd om {0}.',connections_checking:'...'};
global.t=(k,...a)=>(nl[k]||k).replace('{0}',a[0]);
const calls=[];
global.api=async(path)=>{calls.push(path);return {checked_at:1700000000,items:[
  {id:'mail',label:'Mail',status:'ok'},
  {id:'agenda',label:'Agenda <b>',status:'fail',reason:'<img src=x>',fix_hint:'Meld je opnieuw aan.'},
  {id:'files',label:'Bestanden',status:'timeout'},
  {id:'whatsapp',label:'WhatsApp',status:'not_configured'}]};};
eval(fs.readFileSync(process.argv[1],'utf8'));
window.loadConnectionStatus(true).then(()=>{
  process.stdout.write(JSON.stringify({calls,html:els.connectionStatusList.innerHTML,
    summary:els.connectionStatusSummary.textContent,busy:els.connectionStatusList.attrs['aria-busy']||null,
    disabled:els.btnConnectionStatusRefresh.disabled}));
});
"""


def test_render_shows_dots_status_text_and_escapes():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required")
    out = subprocess.run([node, "-e", _DRIVER, str(ROOT / "static" / "connection-status.js")],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    data = json.loads(out.stdout)
    assert data["calls"] == ["/api/connections/status?lang=nl&refresh=1"]
    html = data["html"]
    for status, text in (("ok", "Werkt"), ("fail", "Werkt niet"), ("timeout", "Geen antwoord"),
                         ("not_configured", "Niet ingericht")):
        assert f'data-status="{status}"' in html and f">{text}<" in html
    assert html.count('class="conn-status-dot" aria-hidden="true"') == 4
    assert "<img" not in html and "&lt;img src=x&gt;" in html and "Agenda &lt;b&gt;" in html
    assert "Meld je opnieuw aan." in html
    assert data["summary"].startswith("Gecontroleerd om")
    assert data["busy"] is None and data["disabled"] is False
