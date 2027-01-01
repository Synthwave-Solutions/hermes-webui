"""Optional server-side semantic memory. A failed index never blocks core chat."""
from functools import lru_cache
import importlib.util
import logging
import os
from pathlib import Path

@lru_cache(maxsize=1)
def module():
    path=os.environ.get('SYNTHPULSE_MEMORY_BRIDGE')
    if path == 'builtin':
        from api import device_memory
        return device_memory
    if not path:
        return None
    spec=importlib.util.spec_from_file_location('synthpulse_memory',Path(path))
    adapter=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    return adapter

def extra(identity,session,query,existing):
    try:
        index=module()
        return index.prefetch(identity,session,query,existing) if index else ''
    except Exception as exc:
        logging.getLogger(__name__).warning('Semantic index unavailable (%s)',type(exc).__name__)
        return ''

def panel(identity,session,body=None):
    index=module()
    if not index:
        raise PermissionError('Semantic index not configured')
    return index.panel(identity,session,body)

def observe(identity, session, messages):
    try:
        index = module()
        if index:
            index.learn(identity, session, messages)
    except Exception as exc:
        logging.getLogger(__name__).warning('Outcome tracking skipped (%s)', type(exc).__name__)

def register(kind, key=None, **context):
    """Provision only after the parent object is committed. A timer retries offline."""
    try:
        index = module()
        if index:
            index.register(kind, key, **context)
    except Exception as exc:
        logging.getLogger(__name__).warning('Memory registration queued for retry (%s)', type(exc).__name__)
