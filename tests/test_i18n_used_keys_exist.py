"""Every key the interface asks for has an English text.

t() returns the key itself when no text exists, so a missing key is shown to
people as a technical name. `t('key') || 'fallback'` does not help: the key is
truthy.
"""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "static"
# These files look their own copy up in a local t(), not in the bundles.
OWN_COPY = {"artifacts.js", "scout-followups.js", "studio_portfolio.js", "studio_processes.js", "visual-boards.js"}


def test_every_key_used_by_shared_scripts_has_an_english_text():
    english = (STATIC / "i18n" / "en.js").read_text(encoding="utf-8")
    defined = set(re.findall(r"(?:^|[\s{,])['\"]?([A-Za-z]\w*)['\"]?\s*:", english))
    used = {}
    for path in sorted(STATIC.glob("*.js")):
        if path.name in OWN_COPY or path.name.startswith("help-"):
            continue
        for key in re.findall(r"(?<![\w.$])t\('([a-z]\w+)'[),]", path.read_text(encoding="utf-8")):
            used.setdefault(key, path.name)
    assert len(used) > 500
    assert {key: name for key, name in used.items() if key not in defined} == {}
