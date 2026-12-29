"""Exercise the actual WebUI fallback builder without starting a chat."""
from pathlib import Path
from textwrap import dedent


def test_only_auto_can_switch_routes():
    source = (Path(__file__).parents[1] / "api/streaming.py").read_text()
    block = source.split("# Fallback model chain from profile config", 1)[1]
    block = dedent(block.split("\n", 1)[1].split("# Build kwargs defensively", 1)[0])
    auto = {"provider": "custom:omniroute", "model": "synthwave-auto"}
    for selection in ("synthwave-uncensored", "synthpulse-sonnet",
                      "openuncensored/kimi-k3.1-pro-uncensored", "synthwave-auto"):
        cfg = {"fallback_providers": [auto], "fallback_model": auto,
               "webui_capacity_fallback": dict(auto, source_model=selection, model="backup")}
        scope = {"resolved_model": selection, "_cfg": cfg}
        exec(block, scope)
        chain = scope["_fallback_resolved"]
        if selection == "synthwave-auto":
            assert [item["model"] for item in chain] == [selection, "backup"]
            assert chain[-1]["capacity_only"]
        else:
            assert chain is None
