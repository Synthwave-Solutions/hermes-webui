"""Reconcile abandoned remote work independently of the browser and its worker."""

from api import swarm_deerflow as deerflow


def reconcile(store, owner):
    for record in store.pending_remotes(owner):
        ref = owner, record["thread_id"], record["run_id"]
        try:
            remote = ref
            if ref[-1]:
                state = deerflow.status(*ref)["state"]
            else:
                record_on_server = deerflow.recover(owner, ref[1])
                if record_on_server is None:
                    store.close_remote(owner, record["id"], *ref[1:])
                    continue
                remote = owner, ref[1], record_on_server["run_id"]
                state = record_on_server["state"]
            if state in ("cancelled", "completed", "failed"):
                store.close_remote(owner, record["id"], *ref[1:])
            else:
                # A cancellation response is only an acknowledgement. Keep the
                # binding until a later read confirms a terminal remote state.
                deerflow.cancel(*remote)
        except deerflow.DeerFlowError:
            continue
