#!/usr/bin/env python3
"""sensor-vote: the vessel controller itself judges pressure by three transmitters voting: the middle reading is used, one that stays away from it is voted out and stays out until a person returns it, and when the two left disagree the feed is closed."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
from appplayer import AppPlayer  # noqa: E402
from mcpclient import Server  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "vessel_server")
CAP = os.path.join(HERE, "captures")
SERVER_ID = "com.makemind.sample.sensor_vote"
MAIN = os.path.join(SERVER, "bin", "server.dart")
C = "controller: "
VOTED_OUT = "transmitter C voted out · it read 7.2 bar where the middle reading was 6.0 bar"
STILL = "refused: transmitter C still reads 7.2 bar against 6.0 bar"
DISAGREE = "the two transmitters left disagree · no reading can be trusted · feed closed"
NEVER = "reports with the feed open at 8.0 bar or with the two left disagreeing: 0"
OPEN = "6.0 bar · feed open"
C_OUT = "A 6.0 bar · B 6.0 bar · C 7.2 bar (voted out)"


def run():
    return Server(["dart", "run", MAIN], cwd="/")


def until(s, test, tries=100):
    for _ in range(tries):
        st = s.call("sv.state")
        if test(st):
            return st
        time.sleep(0.1)
    raise AssertionError(st)


def last(st):
    return st["log"][-1]["line"] if st["log"] else ""


def ask(s, tool, args, answer, used=None):
    s.call(tool, args)
    return until(s, lambda st: last(st) == C + answer and (used is None or st["used"] == used))


def drift(s, t, tenths):
    s.call("sv.drift", {"transmitter": t, "tenths": tenths})


# The rule, over MCP. The server is started by its absolute path from a folder of no meaning.
with run() as s:
    st = until(s, lambda st: st["used"] == OPEN)
    assert st["transmitters"] == "A 6.0 bar · B 6.0 bar · C 6.0 bar", st
    drift(s, "c", 5)                                                        # 0.5 bar away is still in the vote
    time.sleep(1.5)
    st = s.call("sv.state")
    assert st["log"] == [] and st["transmitters"] == "A 6.0 bar · B 6.0 bar · C 6.5 bar", st
    drift(s, "c", 12)
    st = until(s, lambda st: last(st) == C + VOTED_OUT)
    assert (st["used"], st["transmitters"]) == (OPEN, C_OUT), st             # the feed never moved
    assert st["average"] == "an average of the three would say 6.4 bar", st
    ask(s, "sv.return", {"transmitter": "c"}, STILL, OPEN)
    drift(s, "c", 0)                                                        # mended: still out until a person returns it
    time.sleep(1.2)
    st = s.call("sv.state")
    assert st["transmitters"] == "A 6.0 bar · B 6.0 bar · C 6.0 bar (voted out)" and last(st) == C + STILL, st
    ask(s, "sv.return", {"transmitter": "c"}, "transmitter C returned to the vote", OPEN)

with run() as s:                                                            # a transmitter reading low cannot hide a high pressure
    until(s, lambda st: st["used"] == OPEN)
    drift(s, "a", -30)
    until(s, lambda st: "transmitter A voted out · it read 3.0 bar where the middle reading was 6.0 bar" in last(st))
    s.call("sv.pressure", {"tenths": 79})
    st = until(s, lambda st: st["used"] == "7.9 bar · feed open")
    time.sleep(0.7)
    assert s.call("sv.state")["used"] == "7.9 bar · feed open"
    ask(s, "sv.pressure", {"tenths": 80}, "8.0 bar · high pressure · feed closed", "8.0 bar · feed CLOSED")
    ask(s, "sv.reset", {}, "refused: still 8.0 bar", "8.0 bar · feed CLOSED")
    s.call("sv.pressure", {"tenths": 70})
    until(s, lambda st: st["used"] == "7.0 bar · feed CLOSED")
    time.sleep(0.7)
    assert s.call("sv.state")["used"] == "7.0 bar · feed CLOSED"            # lower again, and it does not open by itself
    st = ask(s, "sv.reset", {}, "reset · feed open at 7.0 bar", "7.0 bar · feed open")
    assert st["never"] == NEVER, st

with run() as s:                                                            # all three in: the middle one decides, high or not
    until(s, lambda st: st["used"] == OPEN)
    drift(s, "b", 25)
    until(s, lambda st: "transmitter B voted out · it read 8.5 bar where the middle reading was 6.0 bar" in last(st))
    st = s.call("sv.state")
    assert st["used"] == OPEN and st["never"] == NEVER, st                   # one transmitter at 8.5 bar did not close the feed

with run() as s:                                                            # two left, and they disagree
    until(s, lambda st: st["used"] == OPEN)
    drift(s, "c", 12)
    until(s, lambda st: last(st) == C + VOTED_OUT)
    drift(s, "b", 12)
    st = until(s, lambda st: last(st) == C + DISAGREE)
    assert st["used"] == "no trusted reading · feed CLOSED", st
    ask(s, "sv.reset", {}, "refused: the two transmitters left still disagree")
    drift(s, "b", 0)
    time.sleep(0.9)
    assert s.call("sv.state")["used"] == "6.0 bar · feed CLOSED"
    st = ask(s, "sv.reset", {}, "reset · feed open at 6.0 bar", OPEN)
    assert st["never"] == NEVER, st

# The same on the screen.
ap = AppPlayer()
ap.register_server(SERVER_ID, "Sensor Vote", server_dir=SERVER)
ap.restart()
ap.open_server(SERVER_ID)
ap.wait_text("HARLOW RESINS · VESSEL 3")
ap.wait_exact(OPEN, timeout=20)
ap.tap("Stand-in: C drifts +1.2 bar")
ap.wait_exact(C + VOTED_OUT, timeout=10)
ap.tap("Return C to the vote")
ap.wait_exact(C + STILL, timeout=10)
ap.expect_text(OPEN)
ap.expect_text(C_OUT)
ap.expect_text("an average of the three would say 6.4 bar")
ap.expect_text(NEVER)
ap.shot(f"{CAP}/01_one_transmitter_voted_out_feed_still_open.png")
ap.tap("Stand-in: B drifts +1.2 bar")
ap.wait_exact(C + DISAGREE, timeout=10)
ap.tap("Reset")
ap.wait_exact(C + "refused: the two transmitters left still disagree", timeout=10)
ap.expect_text("no trusted reading · feed CLOSED")
ap.expect_text(NEVER)
ap.shot(f"{CAP}/02_the_two_left_disagree_feed_closed.png")
print("sensor-vote: transmitter C reading 7.2 bar was voted out and the feed stayed open at the middle 6.0 bar; "
      "it could not return while it still disagreed; when B drifted too the two left disagreed and the feed closed")
