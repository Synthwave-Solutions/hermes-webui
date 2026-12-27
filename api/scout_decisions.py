"""Asynchronous, tool-free routing decisions. Only closed enums/booleans reach the model."""

from __future__ import annotations

import json
import logging
import time
from scripts.scout import scout_team as team

log = logging.getLogger(__name__)
SYSTEM = """You are the independent triage model for read-only personal Scouts.
For each source_messages row decide whether to prepare work, verify a source, wait for
more evidence, or just record a routine repeat. Use priority 5 for immediate risk, 1 for
background. Personal focus raises relevance. Prefer a concrete draft for requests, a
brief for meetings, dependencies for blocked work, independent evidence or risk checks
when assisting. Avoid repeating a reported update. Never ignore incidents or deadlines.
Respond with JSON only: {"facts":[{"index":0,"action":"prepare","task":"brief","priority":4}]}.
Supply one row for every input index. Allowed action: prepare, verify, wait, record.
Allowed task: draft, evidence, risks, dependencies, brief. No other fields."""


def decide(keys, extractor=None):
    if extractor is None:
        from api.memory_extraction import extract as extractor
    batch = [dict(index=i, **team.describe(key)) for i, key in enumerate(keys)]
    rows = extractor(
        SYSTEM, batch, [], provider="custom:omniroute", model="synthpulse-fast"
    )
    decisions = {}
    for row in rows:
        index = row.get("index") if isinstance(row, dict) else None
        if (
            type(index) is not int
            or not 0 <= index < len(keys)
            or keys[index] in decisions
        ):
            raise ValueError("unmatched index")
        decisions[keys[index]] = team.validate(row)
    if len(decisions) != len(keys):
        raise ValueError("incomplete batch")
    return decisions


def seed(state):
    now = time.time()
    with team.database(state) as db, db:
        db.executemany(
            "INSERT OR IGNORE INTO decisions(pattern,requested) VALUES(?,?)",
            [
                (team.pattern(kind, stage, focus), now)
                for stage, focus in [
                    ("new", False),
                    ("new", True),
                    ("assisting", False),
                    ("repeat", False),
                    ("reported", False),
                ]
                for kind in team.KINDS
            ],
        )


def refresh(state, extractor=None):
    now = time.time()
    with team.database(state) as db:
        rows = db.execute(
            """SELECT pattern FROM decisions WHERE requested>? AND updated<?
            ORDER BY updated,requested DESC LIMIT 15""",
            (now - team.TTL * 7, now - 3 * team.TTL),
        ).fetchall()
        if not rows:
            return 0
        values = decide([r[0] for r in rows], extractor)
        with db:
            db.executemany(
                "UPDATE decisions SET advice=?,updated=? WHERE pattern=?",
                [(json.dumps(v), time.time(), k) for k, v in values.items()],
            )
        return len(values)
