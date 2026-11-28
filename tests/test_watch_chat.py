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


def test_realtime_watch_language_and_prompt_are_per_call(monkeypatch):
    from api import realtime_voice as voice
    for fn in ("_studio_prompt", "interaction_preference_prompt", "actor_identity_prompt"):
        monkeypatch.setattr(voice, fn, lambda *a: "")
    monkeypatch.setattr(voice, "_studio_tools", lambda *a: [])
    ordinary = voice.session_config()
    watch = voice.session_config(watch=True)
    assert watch["audio"]["input"]["transcription"]["language"] == "nl"
    assert "language" not in ordinary["audio"]["input"]["transcription"]
    assert "zelfstandig" in watch["instructions"] and "zelfstandig" not in ordinary["instructions"]
    assert watch["tools"] == ordinary["tools"]


def test_watch_startup_without_client_redirect():
    from api.watch_voice import watch_base, watch_page
    agent = "Mozilla/5.0 (Linux; Android; SM-L330) SamsungBrowser"
    assert watch_page("/", {}, agent)
    assert watch_page("/session/s1/", {}, agent)
    assert watch_page("/watch/", {}, "Android")
    assert not watch_page("/", {"watch": ["0"]}, agent)
    assert not watch_page("/", {}, "SamsungBrowser Android Phone")
    assert watch_base("/watch") == "./"
    assert watch_base("/watch/") == "../"
    assert watch_base("/session/s1/") == "../../"


def test_watch_tasks_prefer_redacted_plan_and_hide_tool_arguments():
    from api.watch_voice import task_rows
    calls = [{"name": "web_search", "preview": "private argument", "done": False},
             {"name": "subagent_progress", "args": {"task": "Inspect schedule", "status": "running"}}]
    assert task_rows([], calls) == [{"label":"web_search","state":"running"},
                                    {"label":"Inspect schedule","state":"running"}]
    assert task_rows([{"content":"Check timing","status":"completed"}], calls) == [
        {"label":"Check timing","state":"completed"}]


def test_watch_live_text_is_scoped_and_contains_only_visible_prose(monkeypatch):
    from api import config, watch_voice
    monkeypatch.setattr(config, "STREAM_SESSION_OWNERS", {"r": "chat"})
    monkeypatch.setattr(config, "STREAM_PARTIAL_TEXT", {"r": "<think>internal detail</think>Hallo"})
    assert watch_voice.live_reply("other", "r") == ""
    assert watch_voice.live_reply("chat", "r") == "Hallo"
    config.STREAM_PARTIAL_TEXT["r"] = "<think>unfinished"
    assert watch_voice.live_reply("chat", "r") == ""
