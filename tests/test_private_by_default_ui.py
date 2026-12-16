"""Private by default, shared on purpose: the screens that show it.

Source-level guards for the skills panel, saved prompts (composer popup and
Studio Prompts tab), "Save as prompt" on a sent message and task templates.
The backend contracts are pinned in test_private_by_default_skills.py and
test_private_by_default_prompts.py.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def _locale_value(bundle: str, key: str) -> str:
    m = re.search(r"^\s+" + re.escape(key) + r":\s*'((?:\\'|[^'])*)'", bundle, re.M)
    assert m, key
    return m.group(1).replace("\\'", "'")


NEW_KEYS = (
    "skills_library_explainer", "skill_enabled_hint", "skill_usable_now", "skill_vis_private_hint",
    "skill_vis_requested_hint", "skill_vis_org_hint", "skill_vis_admin_hint", "skill_share_title",
    "skill_share_approval", "skill_share_admin", "skill_share_requested", "skill_withdrawn",
    "skill_content_label", "skill_content_visible", "skill_content_use_only", "skill_use_only_body",
    "skill_saved_private", "share_status_private", "share_status_requested", "share_status_org",
    "share_status_admin", "share_with_org", "share_withdraw", "share_done", "prompts_tab_mine",
    "prompts_tab_org", "prompts_review", "prompts_approve", "prompts_reject", "prompts_legacy_note",
    "prompt_share_approval", "prompt_share_direct", "prompt_saved_mine", "msg_save_as_prompt",
    "task_template", "task_template_schedule", "task_template_make_own", "task_template_ask",
    "cron_template_button", "cron_template_saved", "cron_template_share_title",
)


def test_new_keys_exist_in_english_and_dutch():
    en, nl = read("static/i18n/en.js"), read("static/i18n/nl.js")
    for key in NEW_KEYS:
        assert _locale_value(en, key), key
        assert _locale_value(nl, key), key


def test_dutch_wording_matches_the_agreed_copy():
    nl = read("static/i18n/nl.js")
    expected = {
        "share_status_private": "Privé",
        "share_status_requested": "Gedeeld aanvraag",
        "share_status_org": "Organisatie",
        "share_status_admin": "Alleen beheerders",
        "skill_usable_now": "Je kunt deze skill nu al zelf gebruiken.",
        "skill_enabled_hint": "Aan: ADI mag deze skill gebruiken in je gesprekken.",
        "skill_use_only_body": "Je kunt deze skill gebruiken. De instructies zijn niet zichtbaar.",
        "skill_saved_private": "Opgeslagen in Studio > Skills, alleen zichtbaar voor jou.",
        "skills_library_explainer": "Een skill is een vaste werkwijze die ADI gebruikt als je erom vraagt. "
                                    "Een geplande taak draait vanzelf op een vast moment.",
        "share_with_org": "Delen met organisatie",
        "share_withdraw": "Delen intrekken",
        "prompts_tab_mine": "Mijn prompts",
        "prompts_tab_org": "Organisatie",
        "prompts_review": "Te beoordelen",
        "prompts_legacy_note": "Oude prompt zonder eigenaar, alleen voor beheerders",
        "prompt_share_approval": "Een beheerder keurt dit eerst goed.",
        "prompt_saved_mine": "Opgeslagen bij Mijn prompts",
        "msg_save_as_prompt": "Opslaan als prompt",
        "task_template_make_own": "Maak mijn eigen taak",
        "cron_template_button": "Deel als sjabloon",
        "cron_template_saved": "Sjabloon opgeslagen bij Mijn prompts. Collega's krijgen een eigen taak, "
                               "nooit die van jou.",
        "cron_share_title": "Resultaten laten meekijken",
    }
    for key, value in expected.items():
        assert _locale_value(nl, key) == value, key
    en = read("static/i18n/en.js")
    assert _locale_value(en, "prompts_tab_org") == "Organisation"
    assert _locale_value(en, "msg_save_as_prompt") == "Save as prompt"


def test_new_copy_has_no_en_or_em_dashes():
    for rel in ("static/i18n/en.js", "static/i18n/nl.js"):
        bundle = read(rel)
        for key in NEW_KEYS:
            assert not re.search("[\\u2013\\u2014]", _locale_value(bundle, key)), (rel, key)


def test_skills_show_status_not_a_bare_pending_badge():
    panels = read("static/panels.js")
    assert "skills_library_pending" not in panels
    assert "Pending approval" not in panels
    assert "skills_library_pending" not in read("static/i18n/en.js")
    for key in ("share_status_private", "share_status_requested", "share_status_org", "share_status_admin",
                "skill_usable_now", "skill_enabled_hint"):
        assert f"t('{key}')" in panels, key
    # "You can already use it" for your own skill until it is an org skill.
    assert "skill.mine && skill.visibility !== 'org'" in panels
    assert "data-i18n=\"skills_library_explainer\"" in read("static/index.html")


def test_skill_share_withdraw_and_content_mode_calls():
    panels = read("static/panels.js")
    assert "api('/api/skills/share'" in panels
    assert "api('/api/skills/withdraw'" in panels
    assert "api('/api/skills/content-mode'" in panels
    assert "content: mode" in panels
    # Non-admins are told an admin approves first; admins publish at once.
    assert "_skillsViewerIsAdmin ? t('skill_share_admin') : t('skill_share_approval')" in panels
    # The admin flag comes from GET /api/skills.
    assert '"is_admin": bool(viewer.is_admin)' in read("api/routes.py")
    assert "t('skill_saved_private')" in panels


def test_use_only_skill_shows_description_without_editor():
    panels = read("static/panels.js")
    body = panels[panels.index("function _renderSkillUseOnly("):]
    body = body[:body.index("\n}\n")]
    assert "t('skill_use_only_body')" in body
    assert "textarea" not in body and "renderMd" not in body
    assert "_setSkillHeaderButtons('error')" in body
    assert "body.error === 'use_only'" in panels
    assert "_skillUseOnlyPayload(e)" in panels


def test_approvals_note_says_reject_keeps_the_skill():
    gov = read("static/governance.js")
    assert "also deletes it from disk" not in gov
    assert "never deletes it" in gov
    for rel in ("static/i18n/en.js", "static/i18n/nl.js"):
        note = _locale_value(read(rel), "governance_approvals_note")
        assert "verwijderd." not in note and "deletes it from disk" not in note


def test_composer_popup_has_mine_and_org_tabs_with_share_actions():
    js = read("static/messages.js")
    assert "['mine','prompts_tab_mine','My prompts']" in js
    assert "['org','prompts_tab_org','Organisation']" in js
    assert "op:'share'" in js and "op:'withdraw'" in js
    assert "api('/api/prompts?pending=1'" in js
    assert "api('/api/prompts/decide'" in js
    assert "prompt_share_approval" in js and "prompt_share_direct" in js
    assert "prompts_legacy_note" in js
    # Studio library groups use locale strings, not hard-coded Dutch labels.
    assert "'Organisatie'" not in js and "'Afdeling '" not in js
    assert "prompts_team" in js and "prompts_department" in js
    assert re.search(r"api\('/api/prompts',\{method:'DELETE'", js)


def test_studio_prompts_default_private_and_org_scope_for_admins_only():
    js = read("static/studio_prompts.js")
    assert "P.form = { scope: 'me' }" in js
    assert "scope: (P.data.my_teams || [])[0] ? 'team' : 'org'" not in js
    assert "const orgOption = d.is_admin" in js
    assert "data-pr-tab" in js and "prompts_tab_mine" in js and "prompts_tab_org" in js
    assert "op: 'update', id: f.id" in js
    assert "call('/api/prompts', { method: 'DELETE', body: JSON.stringify({ id: p.id }) })" in js
    assert "sp.share(p, P.meta)" in js and "sp.withdraw(p)" in js
    assert "'approve' : 'reject'" in js
    assert "card(p, 'legacy')" in js and "card(p, 'review')" in js


def test_save_as_prompt_button_on_sent_messages():
    ui = read("static/ui.js")
    assert "const savePromptBtn = isUser ?" in ui
    assert "onclick=\"saveMessageAsPrompt(this)\"" in ui
    assert "${forkBtn}${savePromptBtn}${copyBtn}" in ui
    fn = ui[ui.index("async function saveMessageAsPrompt("):]
    fn = fn[:fn.index("\n}\n")]
    assert "api('/api/prompts',{method:'POST',body:JSON.stringify({text,label})})" in fn
    assert ".slice(0,60)" in fn
    assert "t('prompt_saved_mine')" in fn


def test_cron_template_flow_and_results_only_share_dialog():
    panels = read("static/panels.js")
    fn = panels[panels.index("async function shareCronAsTemplate("):]
    fn = fn[:fn.index("\n}\n")]
    assert "api('/api/crons/template', { method: 'POST', body: JSON.stringify({ job_id: job.id }) })" in fn
    assert "op: 'share', id: template.id" in fn
    assert "showConfirmDialog" in fn and "t('cron_template_saved')" in fn
    assert "shareCronAsTemplate('${esc(job.id)}')" in panels
    # "Make my own task" opens the create form prefilled.
    assert "function openCronCreateFromTemplate(template)" in panels
    assert "schedule: template.schedule" in panels
    js = read("static/messages.js")
    assert "openCronCreateFromTemplate(p)" in js and "task_template_ask" in js
    en = read("static/i18n/en.js")
    assert _locale_value(en, "cron_share_title") == "Let colleagues see the results"
