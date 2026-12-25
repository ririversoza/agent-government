import http.client
import json
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from functools import partial
from pathlib import Path
from unittest.mock import patch

from tests.fake_model import FakeModel
from tests.test_day import only
from town.brain import ModelAsleep
from town.day import Day
from town.loop import TownLoop
from town.people import starting_town
from town.record import Record
from town.web import TownServer
from town.world import Child, Law


def until(ready, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if ready():
            return True
        time.sleep(0.01)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.open_record = partial(Record, self.folder / "t.db")
        self.record = self.open_record()
        self.addCleanup(self.record.close)


class PastTownsfolk(Base):
    def test_who_died_and_how(self):
        town = starting_town()
        self.record.load_town(lambda: town)
        self.assertEqual(self.record.past_townsfolk(), {"total": 0, "people": []})
        odo = replace(town.person("Odo"), items={"food": 0}, health=2)
        town = replace(town.with_person(odo), law=Law("x", "x", store_for="givers", day=1))
        for _ in range(2):
            town = Day(town, self.record, FakeModel(work="rest")).live()
        found = self.record.past_townsfolk()
        self.assertEqual(found["total"], 1)
        [person] = found["people"]
        self.assertEqual([person[k] for k in ("name", "job", "arrived", "day", "cause")], ["Odo", town.dead[0][1], 0, 2, "hunger"])
        self.assertEqual(person["last_days"], [{"day": 1, "text": "Chose to rest, had nothing to eat. Health 1 of 10 (-1)."},
                                               {"day": 2, "text": "Chose to rest, had nothing to eat. Health 0 of 10 (-1)."}])

    def test_who_was_banished_and_why(self):
        town = self.record.load_town(lambda: replace(starting_town(), last_theft=0, day=0))
        ask = FakeModel(accuse=only("Wren", "Odo", "nobody"), guilty="yes", punishment="banishment", work="rest")
        Day(town, self.record, ask).live()
        found = self.record.past_townsfolk()
        [person] = found["people"]
        self.assertEqual([person[k] for k in ("name", "job", "arrived", "day", "fate", "cause")],
                         ["Odo", town.person("Odo").job, 0, 1, "banished", "2 of 2 say Odo is guilty of theft"])

    def test_a_town_saved_with_healers_now_has_doctors(self):
        old = replace(starting_town(), day=1, coming=((9, "healer", ""),), dead=(("Bo", "healer", 1, "hunger"),),
                      children=(Child("Ada", 1, ("Wren", "Odo"), "healer"),))
        old = old.with_person(replace(old.person("Wren"), job="healer", diary=("I am the healer.",)))
        self.record.load_town(lambda: old)
        self.record.show_day(old, "spring")
        town = self.record.load_town(None)
        self.assertEqual((town.person("Wren").job, town.children[0].job, town.dead[0][1], town.coming[0][1]), ("doctor",) * 4)
        self.assertEqual(town.person("Wren").diary, ("I am the healer.",))      # nobody's words are rewritten
        jobs = [p["job"] for p in self.record.day()["town"]["people"]]
        self.assertEqual(sorted(jobs), ["builder", "doctor", "farmer"])
        self.assertEqual(self.record.past_townsfolk()["people"][0]["job"], "doctor")
        self.assertIn("doctor", {j.job for j in Day(town, self.record, FakeModel()).live().people})

    def test_a_death_shows_before_the_day_is_over_and_long_lists_are_cut(self):
        town = replace(starting_town(), day=4, dead=(("Ann", "hunter", 3, "the storm"), ("Bo", "doctor", 4, "hunger")))
        self.record.load_town(lambda: replace(town, dead=town.dead[:1]))
        self.record.show_day(town, "spring")
        found = self.record.past_townsfolk(limit=1)
        self.assertEqual((found["total"], [p["name"] for p in found["people"]]), (2, ["Bo"]))
        self.record.show_day(replace(town, dead=tuple((f"P{i}", "doctor", 4, "hunger") for i in range(6))), "spring")
        self.assertEqual(self.record.past_townsfolk()["total"], 7)


class Loop(Base):
    def run_loop(self, ask=None, **more):
        loop = TownLoop(self.open_record, ask or FakeModel(), **more)
        loop.start()
        self.addCleanup(loop.join, 5)
        self.addCleanup(loop.stop)
        return loop

    @patch("builtins.print")
    def test_days_go_on_and_carry_on_after_a_restart(self, _):
        self.run_loop(last_day=3).join(10)
        self.run_loop(last_day=5).join(10)
        self.assertEqual(self.record.last_day(), 5)
        self.assertEqual([h["day"] for h in self.record.history()], [0, 1, 2, 3, 4, 5])

    @patch("builtins.print")
    def test_a_day_cut_short_is_played_again_with_its_notices(self, _):
        self.record.post_notice("A storm")
        started = threading.Event()

        def slow(*args):
            if len(self.record_events()) > 3:
                started.set()
                time.sleep(0.05)
            return FakeModel()(*args)
        loop = self.run_loop(slow)
        self.assertTrue(started.wait(10))
        loop.stop()
        loop.join(10)
        self.assertEqual(loop.status["state"], "stopped")
        self.run_loop(last_day=1).join(10)
        kinds = [e["kind"] for e in self.record.events_of(1)]
        self.assertEqual((kinds.count("notice"), kinds.count("clerk")), (1, 1))

    def record_events(self):
        return self.open_and(lambda r: r.events_of(1))

    def open_and(self, read):
        record = self.open_record()
        try:
            return read(record)
        finally:
            record.close()

    @patch("builtins.print")
    @patch("town.loop.RETRY_SECONDS", 0.01)
    def test_a_sleeping_model_is_woken_and_the_day_goes_on(self, _):
        woken, model = [], FakeModel()

        def ask(*args):
            if not woken:
                raise ModelAsleep("asleep")
            return model(*args)
        loop = self.run_loop(ask, wake_model=lambda: woken.append(1), last_day=1)
        loop.join(10)
        self.assertEqual((len(woken), loop.status["state"]), (1, "finished"))

    def test_pause_holds_the_town(self):
        self.record.set_paused(True)
        model = FakeModel()
        loop = self.run_loop(model)
        self.assertTrue(until(lambda: loop.status["state"] == "paused"))
        self.assertEqual(model.seen, [])

    @patch("traceback.print_exc")
    def test_a_bug_is_shown_not_hidden(self, _):
        loop = self.run_loop(lambda *_: 1 / 0)
        loop.join(10)
        self.assertEqual(loop.status["state"], "broken")

    @patch("builtins.print")
    def test_agents_files_are_written_and_kept_after_death(self, _):
        self.run_loop(FakeModel(work="rest", edit="add", text="I learn."), last_day=12).join(20)
        text = (self.folder / "t-agents" / "Odo" / "AGENTS.md").read_text()
        self.assertIn("I learn.", text)
        self.assertIn("Died on day", text)


class Web(Base):
    def setUp(self):
        super().setUp()
        self.record.load_town(starting_town)
        self.server = TownServer(0, TownLoop(self.open_record, model_label="Azure Foundry · test"), self.open_record)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            link.request(method, path, json.dumps(body) if body is not None else None,
                         {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}})
            answer = link.getresponse()
            return answer.status, answer.read()
        finally:
            link.close()

    def test_reading(self):
        self.record.event(0, "speech", "Odo", "<b>hi</b>")
        status, body = self.call("GET", "/api/day")
        day = json.loads(body)
        self.assertEqual((status, day["day"], day["events"][0]["text"]), (200, 0, "<b>hi</b>"))
        after = day["events"][0]["id"]
        self.assertEqual(json.loads(self.call("GET", f"/api/day?day=0&after={after}")[1])["events"], [])
        self.assertEqual(self.call("GET", "/api/day?day=99")[0], 404)
        self.assertEqual({self.call("GET", p)[0] for p in ("/", "/app.js", "/chart.js", "/graph.js", "/style.css", "/favicon.svg", "/api/live", "/api/progress")}, {200})
        self.assertEqual(json.loads(self.call("GET", "/api/live")[1])["model"], "Azure Foundry · test")
        self.assertEqual({self.call("GET", p)[0] for p in ("/run.py", "/../run.py", "/data/t.db")}, {404})

    def test_laws_search_and_person_biography_endpoints(self):
        first_law = {"author": "Odo", "title": "First Pact", "method": "majority", "leader": None,
                     "food_share": 1, "timber_share": 0, "store_for": "anyone", "rule": "Help each other.",
                     "day": 1, "council": [], "council_name": "", "posts": {}}
        second_law = {"author": "Wren", "title": "Winter Council", "method": "council", "leader": None,
                      "food_share": 2, "timber_share": 1, "store_for": "givers", "rule": "",
                      "day": 4, "council": ["Odo", "Wren"], "council_name": "Elders",
                      "posts": {"storekeeper": ["Wren", "Keeper"]}}
        self.record.event(1, "law", "Clerk", "First Pact passed.", first_law)
        self.record.event(2, "speech", "Odo", "We must save 100% of our timber.")
        self.record.event(2, "whisper", "Odo", "To Wren: watch the store.", "Wren", private=True)
        self.record.event(2, "diary", "Odo", "Stored extra food before frost.", private=True)
        self.record.event(2, "agents_file", "Odo", 'Added: "Check food every morning."', private=True)
        self.record.event(3, "vote", "Odo", "I support this.", [True], private=True)
        self.record.event(3, "election", "Clerk", "Elected. Keeper: Wren.")
        self.record.event(4, "law", "Clerk", "Winter Council passed.", second_law)

        status, body = self.call("GET", "/api/laws")
        laws = json.loads(body)["laws"]
        self.assertEqual((status, len(laws), laws[0]["active"], laws[0]["law"]["title"]), (200, 2, True, "Winter Council"))
        self.assertEqual(laws[1]["duration"], 3)
        self.assertEqual(len(laws[1]["milestones"]), 1)
        self.assertTrue(any("Daily food share: 1 -> 2" in c for c in laws[0]["changes"]))
        self.assertTrue(any("Office created: Keeper (Wren)" in c for c in laws[0]["changes"]))

        status, body = self.call("GET", "/api/search?q=100%25&scope=public")
        found = json.loads(body)
        self.assertEqual((status, found["total"], found["matches"][0]["speaker"]), (200, 1, "Odo"))
        self.assertEqual(json.loads(self.call("GET", "/api/search?kind=whisper&scope=private")[1])["total"], 1)

        status, body = self.call("GET", "/api/person?name=Odo")
        bio = json.loads(body)
        self.assertEqual((status, bio["name"], bio["status"]), (200, "Odo", "living"))
        self.assertEqual((len(bio["diaries"]), len(bio["edits"]), len(bio["votes"])), (1, 1, 1))
        self.assertEqual(bio["stats"]["laws_passed"], 1)
        self.assertEqual(self.call("GET", "/api/person?name=NobodyHere")[0], 404)

        dead_town = replace(starting_town(), day=5, dead=(("Odo", "builder", 5, "hunger"),))
        self.record.show_day(dead_town.without("Odo"), "spring")
        status, body = self.call("GET", "/api/person?name=Odo")
        dead_bio = json.loads(body)
        self.assertEqual((status, dead_bio["status"], dead_bio["ended_day"], dead_bio["cause"]), (200, "dead", 5, "hunger"))

    def test_announce_and_pause(self):
        self.assertEqual(self.call("POST", "/api/announce", {"text": " Rain  soon "})[0], 200)
        self.assertEqual(self.record.waiting_notices()[0]["text"], "Rain soon")
        self.assertEqual(self.call("POST", "/api/sudden", {"event": "storm"})[0], 200)
        self.assertEqual(json.loads(self.call("GET", "/api/live")[1])["sudden"]["waiting"], ["storm"])
        self.assertEqual([self.call("POST", "/api/sudden", {"event": e})[0] for e in ("storm", "earthquake", 5)], [400, 400, 404])
        self.assertEqual(self.call("POST", "/api/sudden", {"event": "storm", "cancel": True})[0], 200)
        self.assertEqual(self.call("POST", "/api/sudden", {"event": "storm"}, Origin="https://evil.example")[0], 403)
        self.assertEqual(self.call("POST", "/api/pause", {"paused": True})[0], 200)
        self.assertTrue(self.record.is_paused())

    def test_bad_requests(self):
        self.assertEqual(self.call("POST", "/api/announce", {"text": " "})[0], 400)
        self.assertEqual(self.call("POST", "/api/announce", ["x"])[0], 400)
        self.assertEqual(self.call("POST", "/api/announce", {"text": 5})[0], 404)
        self.assertEqual(self.call("POST", "/api/announce", {"text": "x" * 20000})[0], 413)

    def test_other_websites_are_refused(self):
        self.assertEqual(self.call("POST", "/api/announce", {"text": "x"}, Origin="https://evil.example")[0], 403)
        self.assertEqual(self.call("GET", "/api/day", Host="evil.example")[0], 403)
        self.assertEqual(self.call("POST", "/api/announce", {"text": "x"}, Content_Type="text/plain")[0], 415)
