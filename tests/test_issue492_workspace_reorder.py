"""Tests for issue #492 — workspace drag-to-reorder."""
import json, pytest
from unittest.mock import patch, MagicMock, call
from api.routes import _handle_workspace_reorder


def _make_handler():
    """Create a mock HTTP handler."""
    h = MagicMock()
    h.wfile = MagicMock()
    return h


def _as(monkeypatch, identity):
    from api import ownership
    monkeypatch.setattr(ownership, "_request_identity", lambda _handler: identity)


@pytest.fixture
def local_admin(monkeypatch):
    """Single-user install without sign-in: the shared registry is the order."""
    _as(monkeypatch, {"email": "", "groups": [], "method": "auth_disabled"})


class TestSignedInReorder:
    """With sign-in, the order is personal and the shared registry stays put."""

    ROWS = [
        {"path": "/a", "name": "A"},
        {"path": "/b", "name": "B"},
        {"path": "/c", "name": "C"},
    ]

    @pytest.mark.parametrize("admin,scope,shared", [
        (False, None, False), (False, "default", False),
        (True, None, False), (True, "default", True),
    ])
    @patch("api.routes.save_workspaces")
    @patch("api.routes.load_workspaces")
    def test_only_an_admin_with_scope_default_changes_the_shared_order(
        self, mock_load, mock_save, monkeypatch, tmp_path, admin, scope, shared,
    ):
        from api import config, ownership, user_prefs
        from api.profiles import get_active_profile_name

        me = "person@example.test"
        _as(monkeypatch, {"email": me, "groups": [], "method": "oidc"})
        monkeypatch.setattr(config, "STATE_DIR", tmp_path)
        monkeypatch.setattr(ownership, "request_is_admin", lambda _handler: admin)
        monkeypatch.setattr(ownership, "request_owner_scope", lambda _handler: "all" if admin else me)
        monkeypatch.setattr("api.workspace_access.ensure_workspace_selection", lambda *a, **kw: None)
        mock_load.return_value = [dict(row) for row in self.ROWS]
        body = {"paths": ["/c", "/a", "/b", "/not-visible"]}
        if scope:
            body["scope"] = scope

        handler = _make_handler()
        _handle_workspace_reorder(handler, body)

        handler.send_response.assert_called_with(200)
        personal = user_prefs.get_workspace_order(me, get_active_profile_name())
        if shared:
            assert [w["path"] for w in mock_save.call_args[0][0]] == ["/c", "/a", "/b"]
            assert personal == []
        else:
            mock_save.assert_not_called()
            assert personal == ["/c", "/a", "/b"]


@pytest.mark.usefixtures("local_admin")
class TestWorkspaceReorderEndpoint:
    """Backend endpoint /api/workspaces/reorder."""

    @patch("api.routes.save_workspaces")
    @patch("api.routes.load_workspaces")
    def test_reorder_changes_order(self, mock_load, mock_save):
        mock_load.return_value = [
            {"path": "/home/user/a", "name": "Alpha"},
            {"path": "/home/user/b", "name": "Beta"},
            {"path": "/home/user/c", "name": "Gamma"},
        ]
        mock_save.side_effect = lambda wss: wss
        handler = _make_handler()
        _handle_workspace_reorder(handler, {
            "paths": ["/home/user/c", "/home/user/a", "/home/user/b"]
        })
        mock_save.assert_called_once()
        saved = mock_save.call_args[0][0]
        assert saved[0]["path"] == "/home/user/c"
        assert saved[1]["path"] == "/home/user/a"
        assert saved[2]["path"] == "/home/user/b"
        handler.send_response.assert_called()

    @patch("api.routes.save_workspaces")
    @patch("api.routes.load_workspaces")
    def test_reorder_strips_whitespace(self, mock_load, mock_save):
        mock_load.return_value = [
            {"path": "/a", "name": "A"},
            {"path": "/b", "name": "B"},
        ]
        mock_save.side_effect = lambda wss: wss
        handler = _make_handler()
        _handle_workspace_reorder(handler, {"paths": [" /b ", " /a "]})
        saved = mock_save.call_args[0][0]
        assert saved[0]["path"] == "/b"

    @patch("api.routes.save_workspaces")
    @patch("api.routes.load_workspaces")
    def test_reorder_preserves_unmentioned_workspaces(self, mock_load, mock_save):
        mock_load.return_value = [
            {"path": "/a", "name": "A"},
            {"path": "/b", "name": "B"},
            {"path": "/c", "name": "C"},
        ]
        mock_save.side_effect = lambda wss: wss
        handler = _make_handler()
        _handle_workspace_reorder(handler, {"paths": ["/c"]})
        saved = mock_save.call_args[0][0]
        assert len(saved) == 3
        assert saved[0]["path"] == "/c"
        assert saved[1]["path"] == "/a"
        assert saved[2]["path"] == "/b"

    @patch("api.routes.load_workspaces")
    def test_reorder_rejects_empty_paths(self, mock_load):
        mock_load.return_value = [{"path": "/a", "name": "A"}]
        handler = _make_handler()
        _handle_workspace_reorder(handler, {"paths": []})
        handler.send_response.assert_called_with(400)

    @patch("api.routes.load_workspaces")
    def test_reorder_rejects_missing_paths_key(self, mock_load):
        mock_load.return_value = [{"path": "/a", "name": "A"}]
        handler = _make_handler()
        _handle_workspace_reorder(handler, {})
        handler.send_response.assert_called_with(400)

    @patch("api.routes.save_workspaces")
    @patch("api.routes.load_workspaces")
    def test_reorder_deduplicates(self, mock_load, mock_save):
        mock_load.return_value = [
            {"path": "/a", "name": "A"},
            {"path": "/b", "name": "B"},
        ]
        mock_save.side_effect = lambda wss: wss
        handler = _make_handler()
        _handle_workspace_reorder(handler, {
            "paths": ["/b", "/a", "/a", "/b"]
        })
        saved = mock_save.call_args[0][0]
        assert len(saved) == 2
        assert saved[0]["path"] == "/b"
        assert saved[1]["path"] == "/a"

    @patch("api.routes.save_workspaces")
    @patch("api.routes.load_workspaces")
    def test_reorder_ignores_unknown_paths(self, mock_load, mock_save):
        mock_load.return_value = [
            {"path": "/a", "name": "A"},
            {"path": "/b", "name": "B"},
        ]
        mock_save.side_effect = lambda wss: wss
        handler = _make_handler()
        _handle_workspace_reorder(handler, {"paths": ["/nonexistent", "/b"]})
        saved = mock_save.call_args[0][0]
        assert saved[0]["path"] == "/b"
        assert saved[1]["path"] == "/a"


class TestWorkspaceReorderFrontend:
    """Frontend: drag handle and i18n keys."""

    def test_i18n_keys_present_in_all_locales(self):
        """workspace_drag_hint and workspace_reorder_failed must exist in all locales."""
        with open("static/i18n.js", "r", encoding="utf-8") as f:
            content = f.read()
        for key in ("workspace_drag_hint", "workspace_reorder_failed"):
            count = content.count(key)
            assert count >= 7, f"{key} found {count} times, expected >= 7"

    def test_grip_vertical_icon_exists(self):
        with open("static/icons.js", "r", encoding="utf-8") as f:
            content = f.read()
        assert "'grip-vertical'" in content

    def test_renderWorkspacesPanel_has_drag_attrs(self):
        with open("static/panels.js", "r", encoding="utf-8") as f:
            content = f.read()
        for attr in ("draggable=true", "dragstart", "dragover", "dragend",
                      "ws-drag-handle", "/api/workspaces/reorder"):
            assert attr in content, f"Missing: {attr}"

    def test_css_drag_classes_exist(self):
        with open("static/style.css", "r", encoding="utf-8") as f:
            content = f.read()
        for cls in (".ws-drag-handle", ".ws-row.dragging", ".ws-row.drag-over"):
            assert cls in content, f"Missing CSS: {cls}"
