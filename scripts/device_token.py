#!/usr/bin/env python3
"""Manage per-device tokens for the phone ask/status routes.

create prints the token once to stdout; only its hash is written to
STATE_DIR/device_tokens.json. status never prints a token.
Run from the repo root so the webui state dir and signing key resolve the same
way as the server does (honours HERMES_WEBUI_STATE_DIR).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api import device_token as dt  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("--owner", required=True)
    c.add_argument("--label", required=True, help="device name, e.g. 'Xiaomi 18 Pro Yaser'")
    c.add_argument("--days", type=int, default=None)
    c.add_argument("--ip", action="append", default=[], help="pin to this tailnet IP (repeatable)")
    c.add_argument("--voice", action="store_true", help="may also open SynthPulse realtime voice calls")
    c.add_argument("--out", help="write the token to this file (mode 0600) instead of stdout")
    r = sub.add_parser("revoke")
    r.add_argument("token_id")
    sub.add_parser("status")
    pr = sub.add_parser("pair", help="one-time pairing code (10 min); the phone fetches the token itself")
    pr.add_argument("--owner", required=True)
    pr.add_argument("--label", required=True)
    pr.add_argument("--days", type=int, default=None)
    pr.add_argument("--minutes", type=int, default=dt.PAIR_TTL_MIN)
    a = ap.parse_args(argv)
    if a.cmd == "pair":
        try:
            code, expires = dt.pair_create(a.owner, a.label, a.days, a.minutes)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(f"code {code} (single use, valid until {expires})")
        return 0
    if a.cmd == "create":
        out = Path(a.out) if a.out else None
        if out is not None:
            # Claim the file first, so a bad path never leaves a token whose
            # secret was shown to nobody.
            try:
                out.touch(mode=0o600, exist_ok=False)
            except OSError as exc:
                print(f"error: cannot create {out}: {exc}", file=sys.stderr)
                return 2
        try:
            tid, token = dt.create(a.owner, a.label, a.days, a.ip, voice=a.voice)
        except ValueError as exc:
            if out is not None:
                out.unlink(missing_ok=True)
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if out is not None:
            out.write_text(token + "\n", encoding="utf-8")
            print(f"created {tid}; token written to {out}")
        else:
            print(token)
        return 0
    if a.cmd == "revoke":
        print("revoked" if dt.revoke(a.token_id) else "no such token")
        return 0
    print(json.dumps(dt.status(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
