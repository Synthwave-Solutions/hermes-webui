"""A room device can share its camera when asked to look; those sentences are not work for the Super Agent."""
import json

import pytest

from api import watch_delegation as wd
from tests.test_watch_delegation import call, speech, tool  # noqa: F401

LOOK = ["Wat zie je?", "Kun je mij zien?", "Kijk eens mee.", "Hey SynthPulse, zet de camera aan.", "Wat heb ik in mijn hand?",
        "Zet de camera maar uit."]
WORK = ["Kijk even in mijn agenda.", "Wat zie je in mijn mail?", "Maak een foto van wat je ziet en stuur die naar Robin.",
        "Kijk naar het weer van morgen.", "Doe de lamp uit."]


@pytest.mark.parametrize("text", LOOK)
def test_look_request_is_answered_from_the_camera(call, text):
    c, starts, _, sent, _ = call
    c.camera = True
    speech(c, text)
    speech(c, "Even kijken.", "output")
    tool(c)
    assert not starts
    assert any("video frames" in json.dumps(e) for e in sent)


@pytest.mark.parametrize("text", LOOK[:2])
def test_without_camera_nothing_changes(call, text):
    c, starts, *_ = call
    assert not c.camera
    speech(c, text)
    tool(c)
    assert len(starts) == 1


@pytest.mark.parametrize("text", WORK)
def test_work_still_goes_to_the_super_agent(call, text):
    c, starts, *_ = call
    c.camera = True
    speech(c, text)
    tool(c)
    assert len(starts) == 1 and text in starts[0]["message"]


def test_guide_mentions_the_camera_only_for_a_room_device():
    room, watch = {}, {}
    wd.configure(room, "owner@example.test", "backend", camera=True)
    wd.configure(watch, "owner@example.test", "backend")
    assert wd.CAMERA_GUIDE in room["instructions"] and wd.CAMERA_GUIDE in room["delegation"]["responses"]["instructions"]
    assert wd.CAMERA_GUIDE not in watch["instructions"]
