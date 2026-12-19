"""No credentials, microphone or user data needed."""
import json
from types import SimpleNamespace
import pytest
from api import live_modules as modes, realtime_voice as voice, realtime_voice_runtime as runtime


@pytest.mark.parametrize('mode', sorted(modes.GUIDES))
def test_isolated_mode(mode):
    session = modes.configure(mode, 'only this selected record', 'nl', voice.STUDIO_BACKEND)
    assert 'only this selected record' in session['instructions']
    if mode in modes.DRAFTS:
        model = session['delegation']['responses']
        assert 'only this selected record' in model['instructions']
        assert [t['name'] for t in model['tools']] == ['propose_draft']
    elif mode == 'scout':
        model = session['delegation']['responses']
        assert [t['name'] for t in model['tools']] == ['dispatch_work', 'get_work_status']
        for prompt in [model['instructions'], session['instructions']]:
            assert 'Gmail' in prompt and 'Super Agent' in prompt and 'only this selected record' in prompt
            assert 'cannot take actions' not in prompt
        assert 'delegation' not in modes.configure(mode, '', 'en', None)
    else:
        assert 'delegation' not in session
    if mode in ('today', 'scout'):
        assert session['input'][0]['role'] == 'developer'
        assert 'only this selected record' not in str(session['input'])


@pytest.mark.parametrize('mode,context', [('studio', ''), ('scout', []), ('coach', 't'*40001), ([], '')])
def test_bad_module_input(mode, context):
    with pytest.raises(ValueError):
        modes.configure(mode, context, 'en', voice.STUDIO_BACKEND)


def test_draft_is_scoped_ephemeral_and_never_dispatches(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, 'hangup_call', lambda *args: None)
    monkeypatch.setattr(voice, 'realtime_route', lambda *_: voice.RealtimeRoute('direct',voice.DIRECT_BASE_URL))
    bridge = SimpleNamespace(actor='synthetic', session_id='demo', draft_mode='bot', check=lambda: True)
    controller = runtime.VoiceController(bridge, 'test', journal_dir=tmp_path)
    sent = []
    controller.socket = SimpleNamespace(send=lambda v:sent.append(json.loads(v)),close=lambda:None)
    controller.pool.shutdown()
    controller.pool = SimpleNamespace(submit=lambda f,v:f(v),shutdown=lambda **_:None)
    args = {'title':'Assistant','description':'Draft only','system_prompt':'Ask first'}
    def send(call_id, name, data):
        controller._live_event({'type':'response.event','event':{'type':'response.output_item.done',
            'item':{'type':'function_call','call_id':call_id,'name':name,'arguments':json.dumps(data)}}})
    try:
        send('one', 'studio_capture', args)
        send('two', 'propose_draft', dict(args, allowed_users=['anyone']))
        assert 'proposal' not in controller.snapshot()
        send('three','propose_draft',args)
        send('three','propose_draft',args)
        assert len(sent)==6
        assert sent[-1]['type']=='response.create'
        assert controller.snapshot()['proposal']['draft']==args
        assert 'proposal' not in controller._snapshot()
        assert not controller.tasks
    finally:
        controller.close()
