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
    for config in (watch, ordinary):
        assert config["audio"]["input"]["transcription"]["languages"] == ["nl"]
        assert "Nederlands uit Nederland" in config["instructions"]
    assert watch["audio"]["input"]["noise_reduction"] == {"type": "near_field"}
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


def test_watch_lists_interactive_conversations_by_origin(monkeypatch):
    from api import cron_bots, watch_center
    monkeypatch.setattr(cron_bots, "_load_chats", lambda **_: {"chats":{"default/old":{"session_id":"renamed"}}})
    rows = [
        {"session_id":"manual", "title":"Cron audit", "source_tag":"webui", "message_count":3},
        {"session_id":"legacy", "title":"Weekly"},
        {"session_id":"fork", "session_source":"fork", "parent_session_id":"manual"},
        {"session_id":"terminal", "session_source":"external_agent"},
        {"session_id":"managed", "cron_job":{"job_id":"j"}},
        {"session_id":"scout", "cron_job":{"job_id":"s","kind":"scout"}},
        {"session_id":"renamed", "title":"Weekly"},
        {"session_id":"cron_old"}, {"session_id":"hook", "raw_source":"webhook"},
        {"session_id":"child", "source_tag":"subagent", "session_source":"webui"},
    ]
    assert [r["session_id"] for r in watch_center.conversations(rows)] == ["manual","legacy","fork","terminal"]


def test_watch_push_only_sends_visible_snapshots_and_ends(monkeypatch):
    import queue
    from api import config, watch_voice
    monkeypatch.setitem(config.STREAM_SESSION_OWNERS, 'test-run', 'chat')
    monkeypatch.setitem(config.STREAM_PARTIAL_TEXT, 'test-run', '<think>privé</think>Antwoord')
    events = queue.Queue()
    events.put(('tool_call', {'arguments': 'internal'}))
    events.put(('stream_end', {}))
    assert list(watch_voice.updates('chat', 'test-run', events)) == [
        ('watch_text', {'text': 'Antwoord'}), ('watch_end', {})]
    assert list(watch_voice.updates('other', 'test-run', events)) == [('watch_end', {})]
