"""Skills are private by default and shared on purpose.

Root cause (Dec 2026): a skill directory without an ownership entry was
global, admins' saves were never registered, and skills the agent wrote
itself never got an entry, so a personal skill of one user showed up for
everyone on the same profile. Ownership now lives in ``.access.json`` inside
the skill directory (docs/skill-access-contract.md), shared with the agent.
"""
import io
import json
from types import SimpleNamespace

import pytest

ALICE = "alice@example.com"
BOB = "bob@example.com"
ADMIN = "admin@example.com"


class _Handler:
    def __init__(self, path=""):
        self.path = path
        self.wfile = io.BytesIO()
        self.headers = {}
        self.status = None

    def send_response(self, code):
        self.status = code

    def send_header(self, *_a):
        pass

    def end_headers(self):
        pass

    @property
    def body(self):
        return json.loads(self.wfile.getvalue().decode("utf-8"))


def _skill(root, key, description="does a thing"):
    d = root / key
    d.mkdir(parents=True)
    name = key.rsplit("/", 1)[-1]
    (d / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {description}\n---\nSecret steps for {name}\n",
                                encoding="utf-8")
    return d


@pytest.fixture
def env(tmp_path, monkeypatch):
    import api.config as config
    import api.governance.audit as audit_mod
    import api.ownership as ownership
    import api.routes as routes

    root = tmp_path / "skills"
    root.mkdir()
    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.delenv("HERMES_WEBUI_UNREGISTERED_SKILLS", raising=False)
    monkeypatch.setattr(routes, "_active_skills_dir", lambda: root)
    monkeypatch.setattr(routes, "_active_skill_search_dirs", lambda d: [d])
    who = SimpleNamespace(email=ALICE)
    monkeypatch.setattr(ownership, "request_owner_email", lambda _h: who.email)
    monkeypatch.setattr(ownership, "request_is_admin", lambda _h: who.email == ADMIN)
    monkeypatch.setattr(ownership, "request_owner_scope", lambda _h: "all" if who.email == ADMIN else who.email)
    audit = []
    monkeypatch.setattr(audit_mod, "append_audit_event", lambda event, **kw: audit.append((event, kw)))

    def as_(email):
        who.email = email
        return email

    def listed(email, query=""):
        as_(email)
        viewer = routes._skill_viewer(_Handler(), SimpleNamespace(query=query))
        for c in viewer.colleagues:
            routes._audit_colleague_view(_Handler(), viewer.email, c, "skills")
        return {s["name"]: s for s in routes._skills_list_from_dir(root, viewer=viewer)["skills"]}

    def post(fn, email, body):
        as_(email)
        h = _Handler()
        fn(h, body) if fn is not routes._handle_skill_sharing else fn(h, SimpleNamespace(path=body.pop("_path")), body)
        return h

    return SimpleNamespace(root=root, routes=routes, as_=as_, listed=listed, post=post, audit=audit)


def _save(env, email, name, category=""):
    h = env.post(env.routes._handle_skill_save, email,
                 {"name": name, "category": category, "content": f"---\nname: {name}\ndescription: d\n---\nsteps\n"})
    assert h.status == 200, h.body
    return h.body


def _share(env, email, name, path="/api/skills/share", **extra):
    return env.post(env.routes._handle_skill_sharing, email, dict(name=name, _path=path, **extra))


def test_two_users_on_one_profile_do_not_see_each_others_skills(env):
    _save(env, ALICE, "alice-notes")
    _save(env, BOB, "bob-notes")
    assert set(env.listed(ALICE)) == {"alice-notes"}
    assert set(env.listed(BOB)) == {"bob-notes"}


def test_admin_personal_skill_is_private_not_global(env):
    """The leak: an admin's own skill was never registered, hence global."""
    out = _save(env, ADMIN, "family-weekend")
    assert out["visibility"] == "private" and out["where"] == "Studio > Skills"
    assert "family-weekend" not in env.listed(ALICE)
    assert "family-weekend" in env.listed(ADMIN)


def test_skill_written_by_the_agent_without_entry_is_not_global(env):
    """A skill file dropped into the skills dir without .access.json (agent
    write_file, terminal) used to be global. Now: admins only."""
    _skill(env.root, "notes/stray")
    assert "stray" not in env.listed(ALICE)
    assert "stray" in env.listed(ADMIN)


def test_skill_created_by_the_agent_with_owner_file_is_private_to_its_creator(env):
    d = _skill(env.root, "notes/agent-made")
    (d / ".access.json").write_text(json.dumps({"owner_email": BOB, "visibility": "private"}))
    assert "agent-made" in env.listed(BOB)
    assert "agent-made" not in env.listed(ALICE)


def test_bundled_skills_stay_global(env):
    _skill(env.root, "tools/pdf-reader")
    (env.root / ".bundled_manifest").write_text("pdf-reader:abc123\n")
    assert "pdf-reader" in env.listed(ALICE)


def test_unregistered_global_escape_hatch(env, monkeypatch):
    monkeypatch.setenv("HERMES_WEBUI_UNREGISTERED_SKILLS", "global")
    _skill(env.root, "notes/stray")
    assert "stray" in env.listed(ALICE)


def test_share_request_admin_approve_reject_and_owner_withdraw(env):
    from api import approvals

    _save(env, ALICE, "offer-check")
    assert _share(env, BOB, "offer-check").status == 404, "a colleague cannot even find it"
    h = _share(env, ALICE, "offer-check")
    assert h.body["visibility"] == "share_requested"
    assert "offer-check" not in env.listed(BOB), "a request is not shared yet"
    env.as_(ADMIN)
    assert [r["key"] for r in approvals.list_pending(["skill"])] == ["offer-check"]
    approvals.decide("skill", "offer-check", "reject", ADMIN)
    assert (env.root / "offer-check" / "SKILL.md").exists(), "a rejected skill is never deleted"
    assert env.listed(ALICE)["offer-check"]["visibility"] == "private"
    _share(env, ALICE, "offer-check")
    env.as_(ADMIN)
    approvals.decide("skill", "offer-check", "approve", ADMIN)
    assert env.listed(BOB)["offer-check"]["visibility"] == "org"
    assert _share(env, BOB, "offer-check", path="/api/skills/withdraw").status == 403
    assert _share(env, ALICE, "offer-check", path="/api/skills/withdraw").body["visibility"] == "private"
    assert "offer-check" not in env.listed(BOB)


def test_private_skill_is_in_no_approval_queue(env):
    from api import approvals

    _save(env, ALICE, "just-mine")
    env.as_(ADMIN)
    assert approvals.list_pending(["skill"]) == []


def test_admin_publishes_own_skill_as_use_only(env):
    _save(env, ADMIN, "lead-script")
    h = _share(env, ADMIN, "lead-script")
    assert h.body == {"ok": True, "key": "lead-script", "visibility": "org", "content_mode": "use_only"}
    row = env.listed(BOB)["lead-script"]
    assert row["visibility"] == "org" and row["can_read"] is False and row["description"] == "d"


def test_use_only_skill_cannot_be_read_by_a_partner(env):
    _save(env, ADMIN, "lead-script")
    _share(env, ADMIN, "lead-script")
    d = env.root / "lead-script"
    env.as_(BOB)
    assert env.routes._skill_dir_visible_to_request(_Handler(), d) is True, "partner may use it"
    assert env.routes._skill_dir_readable_by_request(_Handler(), d) is False, "but not read it"
    env.as_(ADMIN)
    assert env.routes._skill_dir_readable_by_request(_Handler(), d) is True
    assert _share(env, BOB, "lead-script", path="/api/skills/content-mode", content="visible").status == 403
    assert _share(env, ADMIN, "lead-script", path="/api/skills/content-mode", content="visible").status == 200
    env.as_(BOB)
    assert env.routes._skill_dir_readable_by_request(_Handler(), d) is True


def test_partner_cannot_edit_or_delete_a_colleagues_skill(env):
    _save(env, ALICE, "alice-notes")
    h = env.post(env.routes._handle_skill_save, BOB, {"name": "alice-notes", "content": "x"})
    assert h.status == 403
    h = env.post(env.routes._handle_skill_delete, BOB, {"name": "alice-notes"})
    assert h.status == 403
    assert (env.root / "alice-notes" / "SKILL.md").read_text().endswith("steps\n")


def test_admin_default_list_hides_colleagues_private_skills(env):
    _save(env, ALICE, "alice-notes")
    _save(env, ADMIN, "admin-notes")
    assert set(env.listed(ADMIN)) == {"admin-notes"}
    assert not env.audit
    assert set(env.listed(ADMIN, "colleague=" + ALICE)) == {"admin-notes", "alice-notes"}
    assert env.audit[0][0] == "admin.colleague_view"
    assert env.audit[0][1]["extra"] == {"colleague": ALICE, "what": "skills"}


def test_legacy_registry_rows_still_apply_until_migrated(env):
    import api.skill_ownership as so

    _skill(env.root, "sales/follow-up")
    so.save({"sales/follow-up": {"owner_email": ALICE, "status": "pending"}})
    assert "follow-up" in env.listed(ALICE)
    assert "follow-up" not in env.listed(BOB)


def test_use_only_content_route_returns_name_and_description_only(env, monkeypatch):
    pytest.importorskip("tools.skills_tool")
    _save(env, ADMIN, "lead-script")
    _share(env, ADMIN, "lead-script")
    monkeypatch.setattr(env.routes, "_check_csrf", lambda _h: True, raising=False)

    def get(email):
        env.as_(email)
        h = _Handler("/api/skills/content?name=lead-script")
        env.routes.handle_get(h, SimpleNamespace(path="/api/skills/content", query="name=lead-script"))
        return h

    h = get(BOB)
    assert h.status == 403
    assert h.body["error"] == "use_only" and h.body["description"] == "d"
    assert "steps" not in json.dumps(h.body)
    h = get(ADMIN)
    assert h.status == 200 and "steps" in json.dumps(h.body)


def test_presentation_mode_lists_what_a_partner_sees(env):
    _skill(env.root, "notes/stray")                 # unregistered: admins only
    _save(env, ADMIN, "admin-notes")                # admin's own private skill
    _save(env, ADMIN, "lead-script")
    _share(env, ADMIN, "lead-script")               # org, use_only
    _save(env, ALICE, "alice-notes")
    shown = env.listed(ADMIN, "presentation=1&colleague=" + ALICE)
    partner = env.listed(BOB)
    assert set(shown) == set(partner) == {"lead-script"}, "exactly the partner view, own private skills hidden too"
    assert "stray" not in shown and "alice-notes" not in shown
    assert shown["lead-script"]["can_read"] is False, "no admin read rights on screen"
    assert not env.audit, "no colleague view while presenting"
