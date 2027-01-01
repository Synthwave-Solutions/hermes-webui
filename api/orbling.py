"""Local Orbling renders, tinted from the stable profile ID."""
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1] / 'static/vendor/orbling'
# Stable v1 positions. Reuse matching silhouettes for slots 5–7 so that
# retiring an eye style never reshuffles the other profiles.
_FORMS = tuple(_ROOT / (stem + '.png') for stem in (
    'chrome-cube', 'chrome-pyramid', 'clay-cube', 'clay-pyramid', 'ghost-round',
    'clay-cube', 'chrome-pyramid', 'jelly-round',
    'ice-cube', 'ice-pyramid', 'jelly-cube', 'jelly-pyramid', 'jelly-round',
    'nova-cube', 'nova-pyramid', 'pixel-cube', 'pixel-round', 'plush-cube',
    'yarn-pyramid',
))


def appearance(name):
    seed = sha256(('orbling-v1/' + name).encode()).digest()
    form = _FORMS[int.from_bytes(seed[:4], 'big') % len(_FORMS)]
    return form, seed[4]


@lru_cache(maxsize=256)
def render(name):
    from PIL import Image

    form, hue_shift = appearance(name)
    with Image.open(form) as source:
        rgba = source.convert('RGBA')
    hue, sat, value = rgba.convert('RGB').convert('HSV').split()
    hue = hue.point([(n + hue_shift) % 256 for n in range(256)])
    sat = sat.point(lambda s: s * 1.16)
    tinted = Image.merge('HSV', (hue, sat, value)).convert('RGB')
    tinted.putalpha(rgba.getchannel('A'))
    out = BytesIO()
    tinted.save(out, format='PNG', compress_level=2)
    return out.getvalue()
