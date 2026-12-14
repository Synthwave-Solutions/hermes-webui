"""Frontend wiring: the admin colleague view and presentation mode."""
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


def test_admin_view_is_loaded_with_its_styles():
    html = _read("index.html")
    assert 'src="static/admin-view.js?v=__WEBUI_VERSION__" defer' in html
    assert 'href="static/admin-view.css?v=__WEBUI_VERSION__"' in html
    assert html.index("static/sessions.js") < html.index("static/admin-view.js")


def test_presentation_mode_wiring():
    js = _read("admin-view.js")
    css = _read("admin-view.css")
    assert "window" in js and "root.SynthPulsePresentation = {" in js
    assert "document.body.classList.toggle('presentation-mode', active)" in js
    assert "'synthpulse-presentation-mode'" in js
    assert "media.getDisplayMedia = capture" in js
    assert "searchParams.delete('colleague')" in js and "searchParams.delete('all_people')" in js
    assert "presentationModeChip" in js
    for selector in ("[data-admin-only]", "#colleagueChats", "#workspaceRoleBadge", '[data-panel="governance"]'):
        assert "body.presentation-mode " + selector in css.replace(".nav-tab" + selector, selector), selector
    # Theme-aware colours for the colleague rows.
    assert ":root{" in css and ":root.dark{" in css and "--colleague-row-bg" in css


def test_presentation_mode_strips_colleague_params_and_follows_screen_capture():
    script = r'''
const assert=require('assert');
const calls=[];let ended=null;
const store={};
global.localStorage={getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=String(v);},removeItem:k=>{delete store[k];}};
const body={classList:{set:new Set(),toggle(c,on){on?this.set.add(c):this.set.delete(c);}},appendChild(){}};
global.document={readyState:'complete',body,baseURI:'https://app.example.com/',getElementById:()=>null,createElement:()=>({setAttribute(){}}),addEventListener(){}};
global.location={href:'https://app.example.com/'};
global.CustomEvent=function(n,d){this.type=n;this.detail=d&&d.detail;};
const track={readyState:'live',addEventListener:(n,f)=>{ended=f;}};
const stream={getTracks:()=>[track],addEventListener(){}};
global.window=global;
window.dispatchEvent=()=>{};
window.fetch=(input)=>{calls.push(String(input));return Promise.resolve({});};
Object.defineProperty(global,'navigator',{value:{mediaDevices:{getDisplayMedia:async()=>stream}},configurable:true,writable:true});
window.__GOV_ME__={email:'admin@example.com',is_admin:true,hidden_nav:[]};
window.api=async()=>({people:[]});
global.setInterval=()=>0;
require(process.argv[1]);
(async()=>{
  assert.strictEqual(window.SynthPulsePresentation.active,false);
  await window.fetch('api/sessions?colleague=alice%40example.com&exclude_hidden=1');
  assert.ok(calls[0].includes('colleague='),'not presenting: params kept');
  window.SynthPulsePresentation.set(true);
  assert.strictEqual(window.SynthPulsePresentation.active,true);
  assert.ok(body.classList.set.has('presentation-mode'));
  await window.fetch('api/prompts?colleague=alice%40example.com');
  assert.ok(!calls[1].includes('colleague'),'presenting: colleague stripped');
  window.SynthPulsePresentation.set(false);
  assert.strictEqual(store['synthpulse-presentation-mode'],undefined);
  await window.navigator.mediaDevices.getDisplayMedia({video:true});
  assert.strictEqual(window.SynthPulsePresentation.active,true,'screen capture switches it on');
  track.readyState='ended';ended();
  assert.strictEqual(window.SynthPulsePresentation.active,false,'capture end switches it off');
})().catch(e=>{console.error(e);process.exit(1);});
'''
    _node(script, STATIC / "admin-view.js")


def test_colleague_view_is_separate_remembered_and_read_only():
    js = _read("admin-view.js")
    assert "'synthpulse-colleague-view:'" in js  # per admin
    assert "colleague: selected.join(',')" in js
    assert "r.colleague_view" in js
    assert "list.parentNode.insertBefore(el, list.nextSibling)" in js  # below the main list, never inside it
    assert "colleague_chat_read_only_banner" in js
    assert "msg.disabled = true" in js
    sessions = _read("sessions.js")
    assert "filter(s=>!(s&&s.colleague_view))" in sessions  # main list drops colleague rows
    assert "session.colleague_owner_email" in sessions  # read-only for message actions
    assert "if(S.session.colleague_owner_email) return rows;" in sessions


def test_dutch_labels():
    nl = _read("i18n/nl.js")
    assert "colleague_view_title: \"Collega's\"" in nl
    assert "`Je bekijkt het gesprek van ${name}. Alleen lezen.`" in nl
    assert "presentation_mode: 'Presentatiemodus'" in nl
    for text in (nl, _read("admin-view.js"), _read("admin-view.css")):
        assert "\u2013" not in text and "\u2014" not in text


def test_presentation_mode_refreshes_open_lists_and_leaves_a_colleague_chat():
    """Browser test finding (Dec 2026): switching presentation mode on kept a
    loaded skill list (with admin-only skills) and an open colleague chat on
    screen, the latter without its read-only banner."""
    script = r'''
const assert=require('assert');
const store={};
global.localStorage={getItem:k=>store[k]??null,setItem:(k,v)=>{store[k]=String(v);},removeItem:k=>{delete store[k];}};
const body={classList:{set:new Set(),toggle(c,on){on?this.set.add(c):this.set.delete(c);}},appendChild(){}};
let newChats=0;
const els={btnNewChat:{onclick:async()=>{newChats++;S.session={session_id:'fresh'};}}};
global.document={readyState:'complete',body,baseURI:'https://app.example.com/',getElementById:id=>els[id]||null,
  querySelector:()=>null,createElement:()=>({setAttribute(){}}),addEventListener(){}};
global.location={href:'https://app.example.com/'};
global.CustomEvent=function(n,d){this.type=n;this.detail=d&&d.detail;};
global.window=global;
window.dispatchEvent=()=>{};
window.fetch=()=>Promise.resolve({});
window.__GOV_ME__={email:'admin@example.com',is_admin:true,hidden_nav:[]};
window.api=async()=>({people:[]});
global.setInterval=()=>0;
globalThis._skillsData=[{name:'stray'}];
globalThis._currentPanel='skills';
globalThis.S={session:{session_id:'alice-chat',colleague_owner_email:'alice@example.com'}};
let loads=0;
window.loadSkills=async()=>{loads++;};
require(process.argv[1]);
(async()=>{
  window.SynthPulsePresentation.set(true);
  assert.strictEqual(globalThis._skillsData,null,'cached skill list dropped');
  assert.strictEqual(loads,1,'open skill list fetched again');
  await new Promise(r=>setTimeout(r,0));
  assert.strictEqual(newChats,1,'colleague chat left for a new chat');
  assert.strictEqual(S.session.session_id,'fresh');
})().catch(e=>{console.error(e);process.exit(1);});
'''
    _node(script, STATIC / "admin-view.js")
