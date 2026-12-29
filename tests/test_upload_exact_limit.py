import io
from types import SimpleNamespace
import pytest
from api import upload


@pytest.mark.parametrize('route', [upload.handle_upload, upload.handle_upload_extract, upload.handle_workspace_upload])
@pytest.mark.parametrize('size,status', [(1024, 404), (1025, 413)])
def test_file_limit_excludes_multipart_framing(monkeypatch, route, size, status):
    monkeypatch.setattr(upload, 'MAX_UPLOAD_BYTES', 1024)
    monkeypatch.setattr(upload, 'j', lambda h, data, status=200: status)
    def missing_session(sid):
        raise KeyError(sid)
    monkeypatch.setattr(upload, 'get_session', missing_session)
    body = (b'--test\r\nContent-Disposition: form-data; name="session_id"\r\n\r\nmissing\r\n'
            b'--test\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
            + b'X' * size + b'\r\n--test--\r\n')
    handler = SimpleNamespace(headers={'Content-Type': 'multipart/form-data; boundary=test',
                                      'Content-Length': str(len(body))}, rfile=io.BytesIO(body))
    assert route(handler) == status
