"""Regression: files the agent links with MEDIA: outside the active workspace
must download (docx/xlsx/csv/zip), while unlinked files, user-authored tokens and
sessions not visible to the requester stay blocked."""
import io
import os
import pathlib
import tempfile
import urllib.parse
from types import SimpleNamespace
from unittest import mock

import pytest

from api import routes


class _H:
    def __init__(self):
        self.status = None
        self.headers = {}
        self.wfile = io.BytesIO()

    def send_response(self, code):
        self.status = code

    def send_header(self, k, v):
        self.headers[k.lower()] = v

    def end_headers(self):
        pass


def _call(target, session, visible=True):
    with tempfile.TemporaryDirectory() as home:
        hh = pathlib.Path(home) / ".hermes"
        ws = hh / "workspace"
        ws.mkdir(parents=True)
        h = _H()
        with mock.patch.dict(os.environ, {"HERMES_HOME": str(hh), "MEDIA_ALLOWED_ROOTS": ""}), \
             mock.patch.object(routes, "get_last_workspace", lambda: str(ws)), \
             mock.patch.object(routes, "get_session", return_value=session), \
             mock.patch.object(routes, "_session_visible_to_request", lambda s, hd=None: visible), \
             mock.patch("api.auth.is_auth_enabled", lambda: False):
            q = f"path={urllib.parse.quote(str(target.resolve()))}&session_id=s1"
            routes._handle_media(h, SimpleNamespace(query=q))
        return h


@pytest.mark.parametrize("ext", [".docx", ".xlsx", ".pptx", ".csv", ".md", ".txt", ".zip"])
def test_linked_document_outside_workspace_downloads(ext):
    with tempfile.TemporaryDirectory() as out:
        f = pathlib.Path(out) / f"deliverable{ext}"
        f.write_bytes(b"data")
        s = SimpleNamespace(messages=[{"role": "assistant", "content": f"Klaar\nMEDIA:{f}"}])
        h = _call(f, s)
        assert h.status == 200
        assert h.headers.get("content-disposition", "").startswith("attachment")


def test_unlinked_document_stays_blocked():
    with tempfile.TemporaryDirectory() as out:
        linked = pathlib.Path(out) / "a.docx"
        other = pathlib.Path(out) / "b.docx"
        linked.write_bytes(b"a")
        other.write_bytes(b"b")
        s = SimpleNamespace(messages=[{"role": "assistant", "content": f"MEDIA:{linked}"}])
        assert _call(other, s).status == 403


def test_user_authored_token_does_not_grant():
    with tempfile.TemporaryDirectory() as out:
        f = pathlib.Path(out) / "x.xlsx"
        f.write_bytes(b"a")
        s = SimpleNamespace(messages=[{"role": "user", "content": f"MEDIA:{f}"}])
        assert _call(f, s).status == 403


def test_other_persons_session_does_not_grant():
    with tempfile.TemporaryDirectory() as out:
        f = pathlib.Path(out) / "x.docx"
        f.write_bytes(b"a")
        s = SimpleNamespace(messages=[{"role": "assistant", "content": f"MEDIA:{f}"}])
        assert _call(f, s, visible=False).status == 403


def test_secret_names_stay_blocked_even_when_linked():
    with tempfile.TemporaryDirectory() as home:
        hh = pathlib.Path(home) / ".hermes"
        hh.mkdir()
        secret = hh / "auth.json"
        secret.write_text("{}")
        s = SimpleNamespace(messages=[{"role": "assistant", "content": f"MEDIA:{secret}"}])
        ws = pathlib.Path(home) / "ws"
        ws.mkdir()
        h = _H()
        with mock.patch.dict(os.environ, {"HERMES_HOME": str(hh), "MEDIA_ALLOWED_ROOTS": ""}), \
             mock.patch.object(routes, "get_last_workspace", lambda: str(ws)), \
             mock.patch.object(routes, "get_session", return_value=s), \
             mock.patch.object(routes, "_session_visible_to_request", lambda s, hd=None: True), \
             mock.patch("api.auth.is_auth_enabled", lambda: False):
            routes._handle_media(h, SimpleNamespace(query=f"path={urllib.parse.quote(str(secret))}&session_id=s1"))
        assert h.status == 403
