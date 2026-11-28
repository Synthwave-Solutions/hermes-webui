from api.streaming import _webui_surface_context_prompt


def test_watch_instructions_are_per_turn_and_preserve_human_approval():
    watch = _webui_surface_context_prompt({"source": "watch"})
    chat = _webui_surface_context_prompt({"source": "webui"})
    for phrase in ("Nederlands", "zelfstandig", "goedkeuring"):
        assert phrase in watch
        assert phrase not in chat


def test_watch_follows_only_its_own_delivered_results(tmp_path, monkeypatch):
    from api import bot_specialists, watch_voice
    monkeypatch.setattr("api.config.STATE_DIR", tmp_path)
    with bot_specialists._db() as db:
        db.execute("""INSERT INTO jobs(id,session_id,origin_stream,source_bot,target_bot,task,authority,ceiling,depth,state,target_stream,created,updated)
            VALUES ('1','s','origin','a','b','t','a','c',1,'completed','handoff',1,1)""")
    assert watch_voice.related_run('s', 'origin') == {'run_id':'handoff','state':'settled'}
    assert watch_voice.related_run('other', 'origin') == {'run_id':'origin','state':'settled'}
    with bot_specialists._db() as db:
        db.execute("UPDATE jobs SET state='ready'")
    assert watch_voice.related_run('s', 'origin')['state'] == 'pending'
