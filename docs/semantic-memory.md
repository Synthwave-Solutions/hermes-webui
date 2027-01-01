# Optional semantic memory

The server loads a trusted local adapter only if SYNTHPULSE_MEMORY_BRIDGE is set by the operator. Chat remains usable when retrieval fails. The adapter receives the authenticated identity and the frozen turn scope. Never use an identifier supplied by a model to select a bank.

The existing /api/memory and /api/memory/write handlers support section=learning. A session is required. Private preferences follow the user. Bot, team and department proposals require approval before use. A shared project chat can use its own approved project knowledge only. An ordinary group chat never receives private semantic results. A lesson can be withdrawn, and its content is checked against the live source before use.

New tool outcomes must be classified locally. Only predefined recovery patterns with no payload, arguments or human names are eligible for bot-level learning. The default installation has no external adapter. Removing the adapter environment variable and restarting WebUI restores the original memory path.

## Continuity and scheduled runs

The WebUI adds a fixed memory policy to each authenticated turn. Recalled material remains reference data. Agent reuse depends on the selected project, its private context path and current participants. A failed local lookup leaves the other sources available. User statements follow the existing capture and correction path. Generated summaries are not promoted to confirmed facts.

In managed deployments, a scheduled run is filed by profile and job owner. The scheduler receipt links the session to a job. Older sessions can use the structured cron ID. Ambiguous receipts and mismatched Scout identities leave the run unfiled. Project ownership does not grant access to the bot.

Scout feedback is processed on the following run. Only a single unambiguous status for a code in the pending run can update an existing item. Local-only jobs retain their existing restrictions. A silent or skipped run need not create new memory.

Packaged WebUI images set `SYNTHPULSE_MEMORY_BRIDGE=builtin`. This stores reviewed lessons and outcome counters in the local state volume under `learning/`. Matching uses the bundled, digest-checked multilingual MiniLM model alongside word overlap and the native personal and company providers. Scouts retain their own job ledger. No external model or central account credentials are required. An operator can select a separately installed trusted adapter for central indexing and model-based analysis. Never copy a deployment database, account registry or API key into the image.

Memory Explorer shows learned records only for the signed-in viewer. This list spans that person's authorized sources and bypasses the dashboard result cache. Lifecycle counts active episodes in the selected store separately from the paged previews. The personal backend in packaged images never scans a central account directory. Devices resolve private and organization facts and Scout feedback directly from their own authorized sources.

## Learning after a completed turn

A completed, authenticated WebUI turn contributes an outcome to the active bot or project. An interrupted or delegated turn is skipped. A tool success means only that the last recognized operation reported success. User ratings are counted separately. Automatic patterns use fixed wording and require three different sessions in thirty days. Repeated failures require a reviewer. Tool arguments, tool output and generated conclusions are excluded from lessons.

Single-line corrections beginning with “Correctie”, “Voortaan” or “From now on” become proposals. Repeated identical corrections count once per session. “Projectbesluit”, “Besluit”, “We hebben besloten” and “We decided” capture an explicit decision in a project. A private project owner's explicit decision is active immediately. Shared decisions await approval. Withdrawing clears lesson content and prevents reactivation by repeated observation. Original chat messages and independently curated facts have their own removal controls.

Under personal memory, open **Leeractiviteit en werkwijzen** to review outcomes, evidence and feedback. Preparing a proposal only fills a draft. Check the destination and strip confidential details before submitting. Bots serving the same authorized team can use its approved lessons. Two negative reviews from distinct people in separate sessions suspend an active lesson.

## Image checks

The Pi and Cloud builds fetch the same pinned model during build. Runtime inference is offline. The cloud layer includes hash-locked CPython 3.14 wheels for both Linux architectures. Only the matching architecture is loaded. On an unavailable or cold model the keyword and native providers remain available. No central account directory, model provider credentials or existing database is included.

For an isolated test, install the memory requirements from packaging/pi, run install_memory.py with a fresh target and point SP_WEBUI_MEMORY_MODEL at it. Run ./scripts/test.sh tests/test_learning_cycle.py tests/test_semantic_adapter.py. SP_TEST_BRIDGE_DIR optionally points at a trusted bridge source checkout for the managed-provider contract. The tests copy only the adapter code into a temporary directory.
