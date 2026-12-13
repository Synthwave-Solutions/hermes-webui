"""One current, source-checked projection for the personal memory tabs."""

from api import personal_lifecycle as life
from api.personal_consolidation import fingerprint

TABS = ("facts", "timelines", "instructions", "kg", "preferences")


def snapshot(db, tab=None):
    rows = {name: [] for name in TABS}
    live = life.parents(db)
    if tab in (None, "facts", "instructions", "preferences"):
        for record in db.execute(
            "SELECT * FROM personal_facts WHERE deleted=0 ORDER BY updated_at DESC"
        ):
            source = live.get(record["memory_id"])
            if not source:
                continue
            category = record["category"]
            text = source["content"]
            if category == "instruction":
                rows["instructions"].append(
                    dict(instruction=text, active=1, topic=record["topic"])
                )
            elif category == "preference":
                rows["preferences"].append(dict(preference=text))
            else:
                rows["facts"].append(dict(key=text, fact_type=category))
    if tab in (None, "timelines"):
        events = sorted(
            (s for s in live.values() if s["kind"] == "episode"),
            key=lambda s: s["timestamp"] or "",
            reverse=True,
        )
        rows["timelines"] = [
            dict(date=(s["timestamp"] or "")[:10], description=s["content"])
            for s in events
        ]
    if tab in (None, "kg") and life.exists(db, "personal_graph_edges"):
        for r in db.execute("""SELECT t.subject,t.predicate,t.object,t.confidence,e.memory_id,
                              e.quote,e.fingerprint FROM personal_graph_edges e
                              JOIN triples t ON t.id=e.triple_id ORDER BY t.id DESC"""):
            parent = live.get(r["memory_id"])
            if (
                parent
                and fingerprint(parent["content"]) == r["fingerprint"]
                and r["quote"]
                and r["quote"] in parent["content"]
            ):
                rows["kg"].append(
                    {k: r[k] for k in ("subject", "predicate", "object", "confidence")}
                )
    rows["audit"] = (
        dict(db.execute("SELECT reason,amount FROM personal_review_counts"))
        if life.exists(db, "personal_review_counts")
        else {}
    )
    return rows


def read(store, view, kwargs):
    tab = view.split("/")[1]
    with store.connect() as db:
        db.execute("BEGIN")
        if not {
            "personal_facts",
            "personal_evidence",
            "working_memory",
        } <= store._tables(db):
            return None
        rows = snapshot(db, None if tab == "stats" else tab)
        if tab == "stats":
            from collections import Counter

            return dict(
                tables={"memoria_" + k: dict(count=len(rows[k])) for k in TABS},
                categories=dict(Counter(r["fact_type"] for r in rows["facts"])),
                audit=rows["audit"],
                personal=True,
            )
        q = kwargs.get("q", "").casefold()
        items = [
            r
            for r in rows[tab]
            if not q or any(q in str(v).casefold() for v in r.values())
        ]
        start = kwargs.get("offset", 0)
        return dict(
            items=items[start : start + kwargs.get("limit", 200)], total=len(items)
        )
