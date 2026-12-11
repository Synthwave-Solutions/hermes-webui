from types import SimpleNamespace
import pytest
from api import run_journal, session_ops


@pytest.mark.parametrize('event,payload,status', [
    ('done', {}, 'completed'), ('apperror', {}, 'failed'),
    ('cancel', {}, 'canceled'), ('done', {'terminal_state':'tool_limit_reached'}, 'waiting'),
    ('stream_end', {}, 'failed'),
])
def test_durable_outcome_survives_transport_close(tmp_path, monkeypatch, event, payload, status):
    monkeypatch.setattr(run_journal, '_default_session_dir', lambda: tmp_path)
    run_journal.append_run_event('s', 'r', event, payload)
    run_journal.append_run_event('s', 'r', 'stream_end', {})
    s=SimpleNamespace(session_id='s', active_stream_id=None, pending_started_at=None)
    assert session_ops.session_progress(s)['status'] == status


def test_newest_started_run_wins_not_late_old_update(tmp_path, monkeypatch):
    monkeypatch.setattr(run_journal, '_default_session_dir', lambda: tmp_path)
    run_journal.append_run_event('s','old','done',{},created_at=1)
    run_journal.append_run_event('s','new','cancel',{},created_at=2)
    run_journal.append_run_event('s','old','stream_end',{},created_at=3)
    s=SimpleNamespace(session_id='s', active_stream_id=None, pending_started_at=None)
    assert session_ops.session_progress(s)['run_id'] == 'new'


def test_live_waiting_queued_and_lost_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(run_journal, '_default_session_dir', lambda: tmp_path)
    s=SimpleNamespace(session_id='s', active_stream_id='r', pending_started_at=1)
    monkeypatch.setattr(session_ops, '_live_active_stream_id', lambda s: 'r')
    assert session_ops.session_progress(s)['status'] == 'running'
    assert session_ops.session_progress(s, attention={'kind':'approval'})['status'] == 'waiting'
    monkeypatch.setattr(session_ops, '_live_active_stream_id', lambda s: None)
    run_journal.append_run_event('s','r','token',{'text':'unfinished'})
    assert session_ops.session_progress(s)['status'] == 'failed'
    s.session_id='new'; s.active_stream_id=None
    assert session_ops.session_progress(s)['status'] == 'queued'


def test_frontend_projects_status_and_ignores_old_session_response():
    import pathlib, subprocess
    root=pathlib.Path(__file__).resolve().parents[1]
    source=(root/'static/ui.js').read_text()
    helper=source[source.index('let _progressPollTimer ='):source.index('function renderMessages(options)')]
    script=r'''
const assert=require('assert');
let row=null, response={progress:{status:'completed'}}, resolve;
const inner={parentNode:{insertBefore(e){row=e}}};
const $=id=>id==='msgInner'?inner:row;
const document={createElement(){return {style:{},dataset:{},setAttribute(){},removeAttribute(){}}}};
const S={session:{session_id:'first'}};
const t=x=>x;
let calls=0;
let api=url=>{assert.ok(url.includes('include=progress')); calls++; return Promise.resolve(response);};
''' + helper + r'''
(async()=>{
 document.hidden=true; _refreshSessionProgress(); assert.equal(calls,0); document.hidden=false;
 for(const status of ['queued','running','waiting','completed','failed','canceled']){
  response={progress:{status}}; _refreshSessionProgress();
  await new Promise(r=>setImmediate(r));
  assert.equal(row.dataset.progressState,status);
 }
 api=()=>new Promise(r=>resolve=r);
 _refreshSessionProgress(); S.session={session_id:'second'}; _refreshSessionProgress();
 resolve({progress:{status:'failed'}});
 await new Promise(r=>setImmediate(r));
 assert.equal(row.textContent,'');
})().catch(e=>{console.error(e);process.exit(1)});
'''
    result=subprocess.run(['node','-e',script],capture_output=True,text=True)
    assert result.returncode==0,result.stderr


def test_live_governance_wait_is_owner_scoped(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(run_journal, '_default_session_dir', lambda: tmp_path)
    monkeypatch.setattr(session_ops, '_live_active_stream_id', lambda s: 'r')
    calls=[]
    def waiting(owner,sid):
        calls.append((owner,sid)); return owner=='owner@example.test'
    monkeypatch.setitem(sys.modules,'api.approval_resume',SimpleNamespace(waiting_for_session=waiting))
    s=SimpleNamespace(session_id='s',owner_email='owner@example.test',pending_started_at=None)
    assert session_ops.session_progress(s)['status']=='waiting'
    s.owner_email='other@example.test'
    assert session_ops.session_progress(s)['status']=='running'
    assert calls==[('owner@example.test','s'),('other@example.test','s')]


def test_progress_only_route_uses_authorized_metadata(monkeypatch):
    import io
    import json
    from urllib.parse import urlparse
    from api import routes

    session = SimpleNamespace(session_id='s', active_stream_id=None, pending_started_at=1)
    def metadata(sid, *, metadata_only):
        assert sid == 's' and metadata_only
        return session
    monkeypatch.setattr(routes, 'get_session', metadata)
    monkeypatch.setattr(routes, '_session_attention_summary', lambda sid: None)
    monkeypatch.setattr(run_journal, 'latest_session_run_summary', lambda sid: None)
    for allowed in (False, True):
        status = []
        h = SimpleNamespace(wfile=io.BytesIO(), send_response=status.append,
                            send_header=lambda *args: None, end_headers=lambda: None)
        monkeypatch.setattr(routes, '_session_visible_to_request', lambda *_: allowed)
        routes.handle_get(h, urlparse('/api/session/status?session_id=s&include=progress'))
        assert status == [200 if allowed else 404]
        if allowed:
            data = json.loads(h.wfile.getvalue())
            assert set(data) == {'session_id', 'progress'}
            assert data['progress']['status'] == 'queued'
