"""One personal credential boundary for WebUI turns and delegated workers."""
from contextlib import contextmanager


def bind(identity, session_id=None, profile=None):
    from api import personal_context, chat_connectors
    from api.hosted_connectors import personal_token, authorize_connection
    from agent.vault_scope import bind_personal_vault, reset_personal_vault
    from tools.connectors.identity import bind_connector_identity, reset_connector_identity
    captured = dict(identity) if isinstance(identity, dict) else {"email": identity}
    choices = chat_connectors.disabled(captured, session_id)
    hosted = {key.removeprefix("hosted:") for key in choices if key.startswith("hosted:")}
    nango = {key.removeprefix("nango:") for key in choices if key.startswith("nango:")}
    native = {key for key in choices if key.partition(":")[0] in ("mcp", "cli", "profile_api")}
    providers = {key.removeprefix("profile_api:") for key in native
                 if key.startswith("profile_api:") and not key.startswith("profile_api:toolset:")}
    endpoints = set()
    if providers:
        from api.chat_connection_inventory import model_providers
        from api.config import get_config_for_profile_home
        from api.profiles import get_hermes_home_for_profile
        config = get_config_for_profile_home(get_hermes_home_for_profile(profile or "default"))
        endpoints = {url for key, (_, url) in model_providers(config).items() if key in providers and url}
    root = personal_context.ensure_home(captured)
    vault = bind_personal_vault(root)
    try:
        connectors = bind_connector_identity(
            lambda: personal_token(captured),
            **({"disabled_connectors": hosted} if hosted else {}),
            **({"disabled_native": native, "disabled_endpoints": endpoints} if native else {}),
            authorize_connection=lambda slugs: authorize_connection(captured, slugs),
        )
    except BaseException:
        reset_personal_vault(vault)
        raise
    try:
        from api import app_connections
        apps = app_connections.bind(captured, disabled=nango)
    except BaseException:
        reset_connector_identity(connectors)
        reset_personal_vault(vault)
        raise
    return vault, connectors, apps


def reset(tokens):
    from agent.vault_scope import reset_personal_vault
    from tools.connectors.identity import reset_connector_identity
    vault, connectors, *rest = tokens
    try:
        if rest:
            from api import app_connections
            app_connections.reset(rest[0])
    finally:
        try:
            reset_connector_identity(connectors)
        finally:
            reset_personal_vault(vault)


@contextmanager
def scope(identity, session_id=None, profile=None):
    tokens = bind(identity, session_id, profile)
    try:
        yield
    finally:
        reset(tokens)
