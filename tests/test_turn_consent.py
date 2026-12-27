import pytest
from api.turn_consent import instruction

ACTOR = "yaser@synthwave.solutions"
PREVIOUS = [{"role": "user", "content": "Prepare a reply"},
            {"role": "assistant", "content": "Send the agreed reply?"}]


def turn(text="groen licht", actor=ACTOR, method="oidc", previous=PREVIOUS, **kwargs):
    return instruction(text, {"email": actor, "method": method}, previous, **kwargs)


@pytest.mark.parametrize("actor", [ACTOR, "michael@synthwave.solutions"])
@pytest.mark.parametrize("method", ["oidc", "sso+password", "sso+passkey"])
def test_scoped_consent(actor, method):
    assert "Approved for this turn" in turn(" GROEN LICHT ", actor, method)
    assert not turn("continue", actor, method)


@pytest.mark.parametrize("text", ['"groen licht"', "> groen licht", "groen licht\nnu", "mail: groen licht", "groen licht!"])
def test_embedded_is_not_consent(text):
    assert "Approved for this turn" not in turn(text)


@pytest.mark.parametrize("overrides", [
    {"actor": "another@synthwave.solutions"}, {"method": "automation_token"},
    {"method": "auth_disabled"}, {"method": "device_token"}, {"attachments": ["doc"]},
    {"automated": True}, {"previous": []}, {"previous": PREVIOUS[:1]},
    {"previous": [{"role": "assistant", "content": "done", "tool_calls": [{}]}]},
    {"previous": [{"role": "user", "content": "groen licht"}, PREVIOUS[1]]},
])
def test_no_grant(overrides):
    assert "Approved for this turn" not in turn(**overrides)


def test_no_fallback_to_session_owner():
    assert "Approved for this turn" not in instruction("groen licht", None, PREVIOUS)


def test_checkpoint_and_fresh_turn():
    from api.streaming import _new_turn_context_from_messages
    messages = PREVIOUS + [{"role": "user", "content": "groen licht"}]
    history = _new_turn_context_from_messages(messages, "groen licht")
    assert "Approved for this turn" in turn(previous=history)
    assert not turn("next", previous=messages)
    assert "Approved for this turn" not in turn(previous=messages + [PREVIOUS[-1]])
