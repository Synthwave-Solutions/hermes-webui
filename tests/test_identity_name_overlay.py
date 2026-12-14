"""The agent addresses the signed-in person by their own display name."""
from api import personal_context as pc


def test_overlay_uses_display_name_and_first_name():
    ident = {"email": "alice@example.com", "claims_subset": {"name": "Alice  van Dijk"}, "method": "oidc"}
    text = pc.identity_overlay(ident)
    assert "Alice van Dijk (alice@example.com)" in text and "as Alice." in text
    assert "Never use another person's name" in text


def test_no_overlay_without_a_real_name():
    assert pc.identity_overlay({"email": "a@example.com", "claims_subset": {}}) == ""
    assert pc.identity_overlay({"email": "a@example.com", "claims_subset": {"name": "a@example.com"}}) == ""
