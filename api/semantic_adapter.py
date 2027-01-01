"""Optional server-side semantic memory. A failed index never blocks core chat."""

from functools import lru_cache
import importlib.util
import logging
import os
from pathlib import Path


@lru_cache(maxsize=1)
def module():
    path = os.environ.get("SYNTHPULSE_MEMORY_BRIDGE")
    if path == "builtin":
        from api import device_memory

        return device_memory
    if not path:
        return None
    spec = importlib.util.spec_from_file_location("synthpulse_memory", Path(path))
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    return adapter


def extra(identity, session, query, existing):
    try:
        index = module()
        if not index:
            return ""
        recalled = index.prefetch(identity, session, query, existing)
        if getattr(session, "project_id", None) and hasattr(index, "ROOT") and not (index.ROOT / "disabled").exists():
            try:
                from api.studio_dossier import project_recall
                notes = project_recall(identity, session, query)
                if notes:
                    return (notes + "\n" + (recalled or ""))[:2400]
            except Exception as exc:
                logging.getLogger(__name__).debug("Studio recall skipped (%s)", type(exc).__name__)
        return recalled
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Semantic index unavailable (%s)", type(exc).__name__
        )
        return ""


def panel(identity, session, body=None):
    index = module()
    if not index:
        raise PermissionError("Semantic index not configured")
    result = index.panel(identity, session, body)
    if body is not None or not hasattr(index, "db"):
        return result
    from api.learning_cycle import enrich

    return enrich(index, identity, session, result)


def observe(identity, session, messages, user_text=""):
    try:
        index = module()
        if index:
            from api.learning_cycle import reflect

            if hasattr(index, "routes") and hasattr(index, "db"):
                reflect(index, identity, session, messages, user_text)
            else:
                index.learn(identity, session, messages)
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Outcome tracking skipped (%s)", type(exc).__name__
        )


def register(kind, key=None, **context):
    """Provision only after the parent object is committed. A timer retries offline."""
    try:
        index = module()
        if index:
            index.register(kind, key, **context)
    except Exception as exc:
        logging.getLogger(__name__).warning(
            "Memory registration queued for retry (%s)", type(exc).__name__
        )
