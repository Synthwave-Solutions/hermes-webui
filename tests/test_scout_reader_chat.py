"""A Scout report can be answered in its reader while another bot is active."""
from types import SimpleNamespace

import pytest

from api import group_chat, ownership, project_collaboration, routes

ME = "owner@example.test"
HANDLER = object()


@pytest.fixture
def visible(monkeypatch):
    state = {"who": ME, "active": "default", "isolated": False, "granted": {"sales"}}
    monkeypatch.setattr(ownership, "request_owner_email", lambda _: state["who"])
    monkeypatch.setattr(routes, "_get_active_profile_name", lambda: state["active"])
    monkeypatch.setattr(routes, "_is_isolated_profile_mode", lambda: state["isolated"])
    monkeypatch.setattr(routes, "_chat_profile_target_allowed", lambda _, p: p in state["granted"])
    monkeypatch.setattr(project_collaboration, "session_access", lambda *_: None)
    monkeypatch.setattr(group_chat, "bot_allowed", lambda *_: True)

    def check(changes=None, **session):
        state.update(changes or {})
        row = {"owner_email": ME, "profile": "sales", "participants": [], "bot_participants": [],
               "cron_job": {"job_id": "daily", "profile": "sales", "kind": "scout"}, **session}
        return routes._session_visible_to_request(SimpleNamespace(**row), HANDLER)
    return check


def test_owner_reaches_own_scout_chat_from_another_bot(visible):
    assert visible()
    assert visible(owner_email="Owner@Example.test")


@pytest.mark.parametrize("session", [
    {"owner_email": "colleague@example.test"},
    {"owner_email": None},
    {"cron_job": None},
    {"cron_job": {"job_id": "daily", "profile": "sales"}},
    {"cron_job": {"job_id": "daily", "profile": "finance", "kind": "scout"}},
])
def test_other_chats_keep_the_bot_boundary(visible, session):
    assert not visible(**session)


@pytest.mark.parametrize("changes", [{"granted": set()}, {"isolated": True}, {"who": ""}, {"who": None}])
def test_revoked_isolated_and_anonymous_requests_stay_out(visible, changes):
    assert not visible(changes)
