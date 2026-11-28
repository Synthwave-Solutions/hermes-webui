import importlib.util
from pathlib import Path


def test_native_watch_install_can_run_twice_and_preserves_original(tmp_path):
    path=Path(__file__).resolve().parents[1]/"deploy/watch-apps/native.py"
    spec=importlib.util.spec_from_file_location("watch_app_install",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    page=tmp_path/"index.html"
    page.write_text("<html><head><title>App</title></head><body>Content</body></html>")
    row={"name":"Test","file":str(page),"kind":"crm","url":"./synthwave-watch.js"}
    module.install(row)
    stamped=page.read_bytes()
    module.install(row)
    assert page.read_bytes()==stamped
    assert stamped.count(b'data-sw-owner="watch"')==1 and b"<body>Content" in stamped
    assert (tmp_path/"synthwave-watch.css").is_file()
    bundle=tmp_path/"app.js"
    bundle.write_text("window.existingApp=true;")
    row.update(file=str(bundle),mode="js")
    module.install(row)
    assert "function placeControls()" in bundle.read_text()
    assert bundle.read_text().startswith("window.existingApp=true;")
