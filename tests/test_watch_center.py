from types import SimpleNamespace


def test_scout_ceiling_strict_and_localized():
    from api.watch_center import below_price
    assert below_price("Vraagprijs: € 249,95", 250)
    assert not below_price("€ 1.249,95", 250)
    assert not below_price("Prijs €250", 250)
    assert not below_price("Geen prijs bekend.", 250)
    assert not below_price("Budget: €150", 250)


def test_waiting_includes_only_current_personal_questions(monkeypatch):
    from api import watch_center as center, clarify
    a=clarify.submit_pending("watch-question-a", {"question":"Wanneer?", "choices_offered":["09.00","14.00"]})
    clarify.submit_pending("watch-question-b", {"question":"Andere gebruiker"})
    try:
        monkeypatch.setattr(center, "get_session", lambda sid, **kw: SimpleNamespace(
            session_id=sid, owner_email="m@example.test" if sid.endswith("-a") else "q@example.test",
            profile="default", title="Overleg", archived=False))
        rows=center.waiting("m@example.test", "default")
        assert [(r["question"], r["id"], r["choices"]) for r in rows] == [("Wanneer?",a.clarify_id,["09.00","14.00"])]
    finally:
        for sid in ("watch-question-a","watch-question-b"):
            clarify.clear_pending(sid)


def test_followed_runs_notify_only_for_selected_origin(monkeypatch, tmp_path):
    from api import watch_center as c, watch_push as push
    monkeypatch.setattr(push.config,"STATE_DIR",tmp_path)
    monkeypatch.setattr(c,"_owned",lambda *a: SimpleNamespace())
    monkeypatch.setattr("api.watch_voice.related_run",lambda sid,run: {"state":"settled","run_id":run})
    monkeypatch.setattr("api.session_ops._live_active_stream_id",lambda session:"new-run")
    monkeypatch.setattr("api.run_journal.latest_run_summary",lambda sid,run:{"terminal":True,"terminal_event":"done","terminal_state":"completed"})
    monkeypatch.setattr("api.routes._session_attention_summary",lambda sid:{"kind":"approval"})
    import time
    with push._db() as db:
        db.execute("INSERT INTO devices(endpoint,owner) VALUES('device','me')")
        for sid,run,mode in [("first","old","result"),("second","other","attention"),("third","new-run","attention")]:
            db.execute("INSERT INTO follow(owner,sid,profile,run,mode,created) VALUES('me',?,'default',?,?,?)",
                       (sid,run,mode,int(time.time())))
    c.poll_followed()
    c.poll_followed()
    with push._db() as db:
        assert [(r[0],r[1]) for r in db.execute("SELECT sid,kind FROM notices ORDER BY sid")]==[("first","result"),("third","attention")]
        assert db.execute("SELECT pending FROM devices").fetchone()[0]==2
        assert db.execute("SELECT COUNT(*) FROM follow").fetchone()[0]==1


def test_face_pairing_only_counts_while_original_login_and_grant_are_valid(monkeypatch,tmp_path):
    import time
    from api import watch_center as c, watch_push as push, auth
    monkeypatch.setattr(push.config,"STATE_DIR",tmp_path)
    monkeypatch.setattr(c,"_json", lambda h,value:value)
    monkeypatch.setattr(c,"bad", lambda h,msg,status:status)
    owner = "me@example.test"
    monkeypatch.setattr(auth,"parse_cookie",lambda h:"login.signature")
    monkeypatch.setattr(auth,"verify_session",lambda cookie:True)
    monkeypatch.setattr(auth,"_sessions",{"login":{"email":owner,"exp":time.time()+120,"method":"test"}})
    monkeypatch.setattr("api.governance.enforce.evaluate_request",lambda *a:SimpleNamespace(allow=True))
    monkeypatch.setattr("api.governance.enforce.is_profile_allowed_for",lambda *a:True)
    monkeypatch.setattr(c,"waiting",lambda *a:[{"secret":"question"}])
    handler=SimpleNamespace(headers={})
    assert c.badge(handler)==401
    key=c.pair(handler,owner,"default","pair")["key"]
    handler.headers["X-SynthPulse-Watch"]=key
    assert c.badge(handler)=={"count":1}
    del auth._sessions["login"]
    assert c.badge(handler)==403
    c.pair(handler,owner,"default","unpair")
    assert c.badge(handler)==401


def test_answer_requires_current_owned_question(monkeypatch):
    from api import watch_center as c, clarify
    monkeypatch.setattr(c,"bad",lambda h,msg,status:status)
    monkeypatch.setattr(c,"request_owner_email",lambda h:h)
    monkeypatch.setattr(c,"get_session",lambda *a,**kw:SimpleNamespace(owner_email="me",archived=False,profile="default"))
    monkeypatch.setattr("api.profiles.get_active_profile_name",lambda:"default")
    entry=clarify.submit_pending("watch-test-reply",{"question":"Wanneer?"})
    monkeypatch.setattr("api.routes._handle_clarify_respond",lambda h,b:clarify.resolve_clarify_by_id(b["session_id"],b["clarify_id"],b["response"]))
    body={"session_id":"watch-test-reply","clarify_id":entry.clarify_id,"response":"14.00"}
    try:
        assert c.answer("other",body)==404
        assert c.answer("me",dict(body,clarify_id="old"))==409
        assert c.answer("me",body) is True
        assert entry.result=="14.00"
        assert c.answer("me",body)==409
    finally:
        clarify.clear_pending(body["session_id"])


def test_engine_question_batch_resumes_with_stable_answers():
    import threading
    from api.streaming import _synthpulse_clarify_adapter
    calls = []
    def respond(question, choices, sid, cancel, event):
        calls.append((sid, question))
        return choices[-1]
    response = _synthpulse_clarify_adapter(
        respond, "watch-chat", threading.Event(), None,
        [{"qid":"q0", "question":"Wanneer?", "choices":["09.00","14.00"]},
         {"qid":"q1", "question":"Waar?", "choices":["Online","Kantoor"]}])
    assert calls == [("watch-chat","Wanneer?"), ("watch-chat","Waar?")]
    assert response == {"answers":{"q0":"14.00","q1":"Kantoor"}, "outcome":"submitted"}
