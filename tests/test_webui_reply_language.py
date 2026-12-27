"""Language guidance for mixed-language requests in the shared chat prompt."""

from api.streaming import _webui_ephemeral_system_prompt


def test_reply_language_is_consistent_across_visible_updates_and_answers():
    prompt = _webui_ephemeral_system_prompt("Be concise.")
    assert "one language throughout progress updates and the final reply" in prompt
    assert "language of the request itself" in prompt
    assert "quoted text" in prompt
    assert "explicit language requests" in prompt
