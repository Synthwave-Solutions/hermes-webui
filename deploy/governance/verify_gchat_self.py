"""Run from the patched Hermes checkout. No network calls or live identities."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch


def verify(home):
    sys.path.insert(0, str(Path.cwd()))
    from hermes_cli import plugins
    from tools import approval_context, app_connections_tool

    deploy = Path("deploy/synthwave-policy")
    spec = importlib.util.spec_from_file_location(
        "chat_policy_test", deploy / "synthwave-policy/__init__.py")
    policy = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = policy
    spec.loader.exec_module(policy)
    source = (deploy / "policy/autonomy.example.yaml").read_text()
    (home / "policy").mkdir(exist_ok=True)
    (home / "policy/autonomy.yaml").write_text(source.replace("mode: observe", "mode: enforce"))
    actor = "example@synthwave.solutions"
    prefix = f"gchat --as {actor} "
    send = prefix + 'send --space spaces/ABCDEF12 --text "Hello team"'
    receipt = """ 2>&1 | python3 -c "import json,sys;d=json.load(sys.stdin);print(d.get('verified'),d.get('message_name'))" """

    def check(cmd, expected, other=()):
        args = {"command": cmd}
        directive = policy.check("terminal", args, home=home)
        with patch("hermes_cli.lifecycle.invoke_hook", return_value=[directive, *other]):
            result = plugins._get_pre_tool_call_directive_details("terminal", args)
        assert result.action == expected, (cmd, expected, result.action)

    with (patch.object(policy.pe, "root_home", return_value=home),
          patch.object(approval_context, "_get_approval_mode", return_value="off"),
          patch.object(approval_context, "_is_cron_approval_context", return_value=False),
          patch("hermes_cli.dashboard_governance.audit.append_audit_event")):
        check(send, "approve")
        token = app_connections_tool.bind_app_connections(SimpleNamespace(email=actor))
        try:
            check(send, None)
            check(send + receipt, None)
            check(prefix + "send --help 2>&1 | grep mention", None)
            check(prefix + "reply --space spaces/ABCDEF12 --thread spaces/ABCDEF12/threads/a --text hello", None)
            for cmd in (send.replace(actor, "other@synthwave.solutions"),
                        send.replace(actor, "info@synthwave.solutions"),
                        send.replace("Hello team", "<users/all>"),
                        send + "; echo other", send + ' | python3 -c "print(1)"'):
                check(cmd, "approve")
            check(send, "approve", [{"action": "approve", "message": "second rule"}])
            check(send, "block", [{"action": "block", "message": "veto"}])
            with patch.object(approval_context, "_get_approval_mode", return_value="manual"):
                check(send, "approve")
            with patch.object(approval_context, "_is_cron_approval_context", return_value=True):
                check(send, "approve")
        finally:
            app_connections_tool.reset_app_connections(token)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        os.environ.update(HOME=directory, HERMES_HOME=directory)
        verify(Path(directory))
        print("Google Chat policy checks passed")
