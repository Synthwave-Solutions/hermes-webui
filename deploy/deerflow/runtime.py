"""Attach trusted LangGraph routing metadata at the sandbox boundary."""

from contextvars import ContextVar
import httpx
import uvicorn
from langgraph.config import get_config
from deerflow.subagents.executor import SubagentExecutor

child = ContextVar("child", default=None)
execute = SubagentExecutor._aexecute


async def run_child(self, task, result_holder=None):
    token = child.set(
        (self.thread_id, result_holder.external_task_id if result_holder else None)
    )
    try:
        return await execute(self, task, result_holder)
    finally:
        child.reset(token)


SubagentExecutor._aexecute = run_child


def identify(request):
    if request.url.host == "127.0.0.1" and request.url.port == 20128:
        thread, task = child.get() or (get_config()["configurable"]["thread_id"], None)
        request.headers["X-Swarm-Thread"] = str(thread)
        request.headers["X-Swarm-Child"] = str(task or "")


sync = httpx.Client.send
asyn = httpx.AsyncClient.send


def send(self, request, *args, **kwargs):
    identify(request)
    return sync(self, request, *args, **kwargs)


async def asend(self, request, *args, **kwargs):
    identify(request)
    return await asyn(self, request, *args, **kwargs)


httpx.Client.send = send
httpx.AsyncClient.send = asend
uvicorn.run(
    "app.gateway.app:app", uds="/run/df/api.sock", access_log=False, log_level="warning"
)
