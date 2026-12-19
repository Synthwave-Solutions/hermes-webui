"""Verify the synthetic review server without touching a real SynthPulse account."""
from http.client import HTTPConnection
from pathlib import Path
import json
import socket

site = Path(__file__).parent / "site"
class Review(HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(site.parent / "run/http.sock"))


for method, route, expected in [
    ("GET", "/health", 200), ("GET", "/?source=pwa", 200),
    ("GET", "/demo.js", 200), ("GET", "/demo.css", 200), ("GET", "/icon.png", 200),
    ("GET", "/api/sessions", 404), ("GET", "/.git/config", 404),
    ("POST", "/api/chat/start", 405), ("POST", "/health", 405),
    ("DELETE", "/", 405), ("GET", "/sw.js", 404),
]:
    client = Review("localhost", timeout=4)
    client.request(method, route)
    response = client.getresponse()
    content = response.read()
    assert response.status == expected, (method, route, response.status)
    assert not response.getheader("Set-Cookie")
    assert response.getheader("Cache-Control") == "no-store"
    assert "connect-src 'none'" in response.getheader("Content-Security-Policy")
    if route == "/health" and expected == 200:
        assert json.loads(content) == {"status": "ok", "mode": "demo"}
    elif expected == 200:
        assert content == (site / (route[1:] if "?" not in route else "index.html")).read_bytes()
    client.close()
print("Read-only review server, asset equality and API isolation passed.")
