"""Limit WKWebView's local read-access directory to the four demo files."""
from pathlib import Path
import sys

site = Path(sys.argv[1])
expected = {"index.html", "demo.css", "demo.js", "icon.png"}
if not site.is_dir() or site.is_symlink() or {p.name for p in site.iterdir()} != expected:
    sys.exit("De demomap bevat niet precies de vier vereiste bestanden.")
for filename in expected:
    asset = site / filename
    if asset.is_symlink() or not asset.is_file() or not asset.stat().st_size:
        sys.exit(f"Ongeldig demobestand {filename}")
