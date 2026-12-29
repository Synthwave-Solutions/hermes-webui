"""An API outside the catalog: the admin describes it, each person connects their own key."""
import pytest

from api import app_connections, integrations


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(integrations, "_nango_request", lambda m, p, *, payload=None, query=None: calls.append((m, p, payload)) or {"data": {}})
    monkeypatch.setattr(integrations, "_list_integrations", lambda: [{"unique_key": "custom-taken", "provider": "private-api-generic"}])
    monkeypatch.setattr(integrations, "_approval_entries", lambda: {})
    monkeypatch.setattr(integrations, "_record_admin_approval", lambda *a, **k: None)
    return calls


def test_mollie_with_a_bearer_key(sent):
    result = integrations.create_custom_api("admin@example.test", "Mollie", "https://api.mollie.com/", "Authorization", "Bearer")
    assert result["provider_config_key"] == "custom-mollie"
    assert sent == [("POST", "/integrations", {
        "provider": "private-api-generic", "unique_key": "custom-mollie", "display_name": "Mollie",
        "integration_config": {"keyPlacement": "header", "keyName": "Authorization",
                               "baseUrl": "https://api.mollie.com", "valueTemplate": "Bearer ${apiKey}"}})]


def test_bare_key_header(sent):
    integrations.create_custom_api("admin@example.test", "Shop", "https://api.shop.test/v2", "X-Api-Key", "")
    assert sent[0][2]["integration_config"]["valueTemplate"] == "${apiKey}"


@pytest.mark.parametrize("url", ["http://api.test.com", "https://localhost", "https://127.0.0.1", "https://10.0.0.4", "https://[::1]",
                                 "https://169.254.169.254", "https://2130706433", "https://nango", "https://db.internal",
                                 "https://u:p@api.test.com", "https://api.test.com?key=x", "https://api.test.com/#x",
                                 "https://api.test.com/${apiKey}", "https://api.test.com\\@evil.test", "https://api.test.com:x", ""])
def test_unsafe_base_urls_are_refused(sent, url):
    with pytest.raises(ValueError):
        integrations.create_custom_api("a@example.test", "Bad", url)
    assert not sent


@pytest.mark.parametrize("name,header,prefix", [("", "X-Key", ""), ("Taken", "X-Key", ""), ("Ok", "Host", ""),
                                                 ("Ok", "X Key", ""), ("Ok", "X-Key", "two words"), ("Ok", "X-Key", "live_" + "a" * 30)])
def test_bad_fields_are_refused(sent, name, header, prefix):
    with pytest.raises(ValueError):
        integrations.create_custom_api("a@example.test", name, "https://api.test.com", header, prefix)
    assert not sent


def test_plain_enable_explains_the_form(sent, monkeypatch):
    monkeypatch.setattr(integrations, "load_provider_entries", lambda: {"private-api-generic": {"auth_mode": "API_KEY"}})
    with pytest.raises(ValueError, match="Add API key connection"):
        integrations.enable_integration("a@example.test", "private-api-generic")


def test_bot_sees_the_given_name_and_no_placeholder_url(monkeypatch):
    monkeypatch.setattr(integrations, "load_provider_entries", lambda: {"private-api-generic": {
        "display_name": "Private API (Generic)", "auth_mode": "API_KEY", "proxy": {"base_url": "https://api.nango.dev/"}}})
    monkeypatch.setattr(integrations, "_list_integrations", lambda: [
        {"unique_key": "custom-mollie", "provider": "private-api-generic", "display_name": "Mollie"}])
    monkeypatch.setattr(integrations, "list_connections", lambda email, is_admin=False: [] if is_admin else [
        {"provider_config_key": "custom-mollie", "connection_id": "c1", "errors": [], "end_user": {"id": "u"}}])
    resolver = app_connections.Resolver({"email": "a@example.test"})
    resolver._admin = False
    [row] = resolver.list()
    assert (row["app"], row["use"], row["api_base_url"]) == ("Mollie", "request", None)


def test_only_admins_reach_the_route(monkeypatch):
    import inspect
    from api import routes
    source = inspect.getsource(routes)
    block = source.split('if parsed.path == "/api/integrations/custom-api":', 1)[1].split("if parsed.path ==", 1)[0]
    assert block.index("request_is_admin(handler)") < block.index("create_custom_api(request_owner_email")
