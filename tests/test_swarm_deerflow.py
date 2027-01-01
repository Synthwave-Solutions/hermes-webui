"""Contract checks against a private local gateway fixture."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from api import swarm_deerflow as df


OWNER = 'pilot@example.test'


@pytest.fixture
def gateway(tmp_path, monkeypatch):
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            path = urlsplit(self.path).path
            content = self.rfile.read(int(self.headers.get('Content-Length', 0)))
            body = json.loads(content) if content else {}
            calls.append((self.path, self.headers, body))
            if self.headers.get('Authorization') != 'Bearer local-test':
                self.send_error(403)
                return
            if path == '/api/threads':
                response = body
            else:
                thread = path.split('/')[3]
                ids = {'thread_id': thread, 'run_id': 'run-1'}
                if path.endswith('/cancel'):
                    self.send_response(202)
                    self.end_headers()
                    return
                if path.endswith('/redirect'):
                    self.send_response(302)
                    self.send_header('Location', '/secret')
                    self.end_headers()
                    return
                if path.endswith('/denied'):
                    self.send_error(403, 'oops unsafe upstream detail')
                    return
                if path.endswith('/events'):
                    response = [dict(ids, seq=i, event_type='subagent.' + part,
                                     created_at='2027-01-01T10:00:00+00:00',
                                     content={'task_id': 'child', 'status': 'completed', 'text': 'private',
                                              'tool_name': 'search', 'result': 'private'})
                                for i, part in zip((6, 9, 23), ('start', 'step', 'end'), strict=True)]
                elif path.endswith('/messages'):
                    response = {'data': [dict(ids, event_type='llm.ai.response', metadata={'caller': caller},
                                              content={'content': text, 'additional_kwargs': {'hide_from_ui': hidden}})
                                         for caller, text, hidden in [('lead_agent', 'Report', False),
                                                                      ('lead_agent', 'hidden', True),
                                                                      ('subagent:one', 'private', False)]]}
                else:
                    response = dict(ids, status='pending' if path.endswith('/runs') else 'success')
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())

        do_POST = do_GET

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        config = tmp_path / 'deerflow.json'
        config.write_text(json.dumps({OWNER: {'url': f'http://127.0.0.1:{server.server_port}',
                                               'token': 'local-test'}}))
        config.chmod(0o600)
        monkeypatch.setenv('SYNTHPULSE_DEERFLOW_CONFIG', str(config))
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            yield calls
        finally:
            server.shutdown()
            worker.join()


def test_deerflow_gateway(gateway):
    assert df.available(OWNER)
    first = df.start(OWNER, 'Compare sources', 'request-1')
    retry = df.start(OWNER, 'Compare sources', 'request-1')
    assert first == retry
    assert first['state'] == 'queued'
    assert gateway[1][1]['Idempotency-Key'] == gateway[3][1]['Idempotency-Key']
    assert gateway[1][1]['Idempotency-Key']
    assert gateway[1][2]['context']['subagent_enabled'] is True
    args = OWNER, first['thread_id'], first['run_id']
    assert df.status(*args)['state'] == 'completed'
    first_page = df.events(*args)
    assert 'after_seq' not in gateway[-1][0]
    assert first_page['after_seq'] == 23
    assert 'private' not in str(first_page)
    assert first_page['events'][1]['tool'] == 'search'
    assert first_page['events'][-1]['state'] == 'completed'
    df.events(*args, after_seq=4)
    assert parse_qs(urlsplit(gateway[-1][0]).query)['after_seq'] == ['4']
    assert df.result(*args) == 'Report'
    assert df.cancel(*args)['state'] == 'stopping'


def test_deerflow_scoping(gateway):
    assert not df.available('other@example.test')
    with pytest.raises(df.DeerFlowError):
        df.start('other@example.test', 'goal', 'key')
    with pytest.raises(df.DeerFlowError):
        df.status(OWNER, 'thread', '../other')
    assert not gateway
    for target in ('redirect', 'denied', 'mismatch'):
        with pytest.raises(df.DeerFlowError) as err:
            df.status(OWNER, 'thread', target)
        assert 'unsafe' not in str(err.value)
    assert len(gateway) == 3


def test_deerflow_disabled(monkeypatch, tmp_path):
    monkeypatch.delenv('SYNTHPULSE_DEERFLOW_CONFIG', raising=False)
    assert not df.available(OWNER)
    path = tmp_path / 'config'
    monkeypatch.setenv('SYNTHPULSE_DEERFLOW_CONFIG', str(path))
    path.write_text(json.dumps({OWNER: {'url': 'https://example.test', 'token': 'private'}}))
    path.chmod(0o644)
    assert not df.available(OWNER)
    path.chmod(0o600)
    path.write_text(json.dumps({OWNER: {'url': 'http://example.test', 'token': 'private'}}))
    assert not df.available(OWNER)


def test_governed_delegation_can_disable_private_native_fanout(gateway):
    df.start(OWNER, "Task", "limited", lambda thread_id: True, native=False)
    assert gateway[1][2]["context"]["subagent_enabled"] is False
