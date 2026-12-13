"""Resumable semantic review of active personal banks. No chat re-import."""

import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fcntl
import json
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

from scripts.consolidate_personal_memory import database, facts, STATE_DIR, personal
from scripts.consolidate_personal_episodes import extract_episode
from api.memory_banks import active_paths


def review(path, extractor=extract_episode):
    processed = updated = failures = 0
    size = 100
    with database(path) as mem:
        facts.prune(mem)
    while True:
        with database(path) as mem:
            pending = facts.pending_sources(mem.conn, replay=True)
            if not pending:
                return processed, updated
            catalog = [
                dict(r)
                for r in mem.conn.execute("""
                SELECT f.topic,f.category,f.manual,f.deleted,f.updated_at,w.content
                FROM personal_facts f LEFT JOIN working_memory w ON f.memory_id=w.id
                ORDER BY updated_at DESC LIMIT 250""")
            ]
        batch = []
        length = 0
        for row in pending[:size]:
            length += len(row["content"])
            if length > 80000 and batch:
                break
            batch.append(row)
        try:
            proposals = (
                extractor(facts.SYSTEM, batch, catalog)
                if any(len(r["content"]) >= 15 for r in batch)
                else []
            )
            with database(path) as mem:
                updated += facts.apply(mem, proposals, batch)
            size = min(100, size + 5)
            processed += len(batch)
            failures = 0
            print(
                json.dumps(
                    dict(
                        processed=len(batch),
                        remaining_in_bank=len(pending) - len(batch),
                    )
                ),
                flush=True,
            )
        except Exception as exc:
            failures += 1
            print(
                json.dumps(dict(retry=failures, error_type=type(exc).__name__)),
                flush=True,
            )
            if failures >= 4:
                raise
            size = max(1, size // 2)
            time.sleep(2**failures)


def main():
    directory = Path(STATE_DIR) / "personal_context"
    lock = personal.pc._safe(directory / "consolidation.lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        paths = sorted(active_paths(), key=lambda p: p.stat().st_size, reverse=True)
        with ThreadPoolExecutor(max_workers=8) as pool:
            jobs = [pool.submit(copy_context().run, review, p) for p in paths]
        results = [job.result() for job in jobs if not job.exception()]
        print(
            json.dumps(
                dict(
                    banks=len(paths),
                    complete=len(results),
                    processed=sum(v[0] for v in results),
                    updated=sum(v[1] for v in results),
                )
            ),
            flush=True,
        )
        return int(len(results) != len(paths))
    finally:
        os.close(fd)


if __name__ == "__main__":
    sys.exit(main())
