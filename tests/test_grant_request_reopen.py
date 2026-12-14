"""A decided grant row goes back to the queue only when the decision no longer holds."""
import time
from types import SimpleNamespace

import pytest

from api import approvals, grant_requests
from api.governance import loader
from tests.test_governance_approvals_kinds import isolated_home as isolated_home  # noqa: F401

EMAIL = 'viewer@example.test'
KEY = EMAIL + '|route|/api/skills'


@pytest.fixture(autouse=True)
def notifications(isolated_home, monkeypatch):
    events = []
    monkeypatch.setattr(grant_requests, '_notify_admins_of_request', lambda entry: events.append(entry['key']))
    return events


def _decided(decision, *, ago=0.0):
    assert grant_requests.record_route_denial(EMAIL, '/api/skills')
    grant_requests.ingest_spool()
    approvals.decide('grant', KEY, decision, 'admin@example.test', reason='because')
    if ago:
        registry = approvals.load()
        rk = next(k for k, v in registry.items() if v.get('key') == KEY)
        registry[rk]['decided_at'] = time.time() - ago
        approvals.save(registry)
    return approvals.get('grant', KEY)


def _deny_again():
    time.sleep(0.01)
    assert grant_requests.record_route_denial(EMAIL, '/api/skills')
    grant_requests.ingest_spool()
    return approvals.get('grant', KEY)


def test_approved_and_still_granted_stays_approved(notifications):
    entry = _decided('approve')
    raw = dict(loader.get_policy().raw)
    assert grant_requests.apply_grant_to_policy(raw, entry['payload'])
    loader.save_governance_policy(raw)
    notifications.clear()
    assert _deny_again()['status'] == 'approved'
    assert notifications == []


def test_approved_but_revoked_grant_reopens_with_the_previous_decision(notifications):
    _decided('approve')  # never (or no longer) in the policy: the grant was revoked
    notifications.clear()
    entry = _deny_again()
    assert entry['status'] == 'pending'
    assert entry['previous_decision']['status'] == 'approved'
    assert entry['previous_decision']['decided_by'] == 'admin@example.test'
    assert 'decided_at' not in entry and 'reason' not in entry
    assert notifications == [KEY]


def test_rejected_without_automatic_review_stays_rejected(notifications):
    _decided('reject', ago=7 * 3600)
    assert _deny_again()['status'] == 'rejected'


@pytest.mark.parametrize('ago,expected', [(3600, 'rejected'), (7 * 3600, 'pending')])
def test_rejected_with_automatic_review_reopens_after_the_cooldown(monkeypatch, ago, expected):
    from api import grant_auto_review
    auto = SimpleNamespace(approval_mode='automatic', approval_prompt='Approve read-only routes.')
    monkeypatch.setattr(grant_auto_review, '_access_for', lambda email: (auto, 'etag', None))
    monkeypatch.setattr(grant_auto_review, 'schedule', lambda entry, on_manual=None: None, raising=False)
    _decided('reject', ago=ago)
    assert _deny_again()['status'] == expected
