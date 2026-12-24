"""Day 1's election, the pace, temptation and the view-only phone page."""
import http.client
import json
import socket
import threading
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

from tests.fake_model import FakeModel
from tests.test_day import only
from tests.test_loop_and_web import Base, until
from town import prompts
from town.day import Day
from town.government import first_election_due, first_leader
from town.loop import TownLoop
from town.people import starting_town
from town.phone import MOST_CONNECTIONS, PhoneServer
from town.work import possible_work
from town.world import Law


class ElectionBase(Base):
    def live(self, **answers):
        town = self.record.load_town(starting_town)
        self.ask = FakeModel(**answers)
        after = Day(town, self.record, self.ask).live()
        self.events = self.record.events_of(1)
        return after

    def of(self, kind):
        return [e for e in self.events if e["kind"] == kind]


class FirstElection(ElectionBase):
    def test_the_town_elects_a_leader_who_then_decides_alone(self):
        town = self.live(leader=only("Wren", "Wren", "Odo"), propose="no")
        self.assertEqual((town.law.method, town.law.leader, town.law.day, town.voted_on), ("leader", "Odo", 1, 1))
        [result] = self.of("election")
        self.assertIn("Leader: Odo (votes: Odo 2, Wren 1).", result["text"])
        self.assertNotIn("lots", result["text"])
        self.assertEqual(self.record.laws()["laws"][0]["law"]["leader"], "Odo")
        self.assertIn("next on day 30", prompts.situation(town, 2))

    def test_everyone_speaks_before_the_secret_vote(self):
        self.live(leader="Odo", propose="no")
        kinds = [e["kind"] for e in self.events if e["kind"] in ("election_call", "speech", "vote", "election")][:8]
        self.assertEqual(kinds, ["election_call", *["speech"] * 3, *["vote"] * 3, "election"])
        self.assertTrue(all(e["private"] for e in self.of("vote")))

    def test_the_town_may_choose_nobody(self):
        town = self.live()
        self.assertEqual((town.law.day, town.voted_on), (0, 1))
        self.assertIn("No leader was chosen", self.of("election")[0]["text"])

    def test_unusable_votes_leave_no_leader(self):
        self.assertIsNone(first_leader(starting_town(), {}, lambda: 0))

    def test_counting(self):
        town = starting_town()
        self.assertIsNone(first_leader(town, {"Odo": "Odo", "Wren": "nobody"}, lambda: 0))
        self.assertEqual(first_leader(town, {"Odo": "Odo", "Wren": "nobody", "Tamsin": "Odo"}, lambda: 0), "Odo")
        lots = iter((3, 1, 2))
        self.assertEqual(first_leader(town, {n: n for n in town.names()}, lambda: next(lots)), "Odo")

    def test_a_tie_says_that_lots_were_drawn(self):
        self.live(leader=lambda role, _: role.removeprefix("You are ").split(",")[0], propose="no")
        self.assertIn("Tied people drew lots.", self.of("election")[0]["text"])

    def test_only_a_new_town_has_one(self):
        self.assertTrue(first_election_due(starting_town(), 1))
        self.assertFalse(first_election_due(starting_town(), 2))
        self.assertFalse(first_election_due(replace(starting_town(), law=Law("x", "x", day=1)), 1))


class Temptation(unittest.TestCase):
    def test_nobody_is_told_that_people_are_honest(self):
        town = starting_town()
        person = town.people[0]
        task, fields = prompts.work_task(possible_work(person, town, town.weather), person, town, ["Odo"])
        self.assertNotIn("honest.", task)
        self.assertIn("Your nature and your needs decide", task)
        self.assertEqual(fields["steal_from"]["enum"], ["nobody", "Odo"])


@patch("town.loop.RETRY_SECONDS", 0.01)
class Pace(Base):
    def start(self, pace):
        loop = TownLoop(self.open_record, FakeModel(), last_day=2, pace=pace)
        loop.start()
        self.addCleanup(loop.join, 5)
        self.addCleanup(loop.stop)
        return loop

    def test_it_waits_between_days_and_says_until_when(self):
        loop = self.start(3600)
        self.assertTrue(until(lambda: loop.status["state"] == "resting"))
        self.assertRegex(loop.status["detail"], r"^Day 2 starts at \d\d:\d\d$")
        self.assertEqual(self.record.finished_day(), 1)

    def test_running_until_a_day_skips_the_wait(self):
        loop = self.start(3600)
        self.assertTrue(until(lambda: loop.status["state"] == "resting"))
        loop.control(self.record, {"mode": "until", "day": 2})
        self.assertTrue(until(lambda: self.record.finished_day() == 2))

    def test_pause_works_during_the_wait(self):
        loop = self.start(3600)
        self.assertTrue(until(lambda: loop.status["state"] == "resting"))
        self.record.set_paused(True)
        self.assertTrue(until(lambda: loop.status["state"] == "paused"))

    def test_no_pace_means_no_wait(self):
        loop = self.start(0)
        self.assertTrue(until(lambda: loop.status["state"] == "finished"))


class Phone(Base):
    def setUp(self):
        super().setUp()
        self.record.load_town(starting_town)
        self.server = PhoneServer(0, TownLoop(self.open_record), self.open_record, "127.0.0.1")
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, host=None):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            link.request(method, path, body, {"Host": host} if host else {})
            answer = link.getresponse()
            return answer.status, answer.read()
        finally:
            link.close()

    def test_the_phone_can_look(self):
        self.assertEqual({self.call("GET", p)[0] for p in ("/", "/desk.js", "/api/live", "/api/day", "/api/view?section=overview")}, {200})
        self.assertTrue(json.loads(self.call("GET", "/api/live")[1])["view_only"])

    def test_the_phone_cannot_change_anything(self):
        for path in ("/api/announce", "/api/pause", "/api/control"):
            self.assertEqual(self.call("POST", path, '{"text": "x", "paused": true, "mode": "pause"}')[0], 403)
        self.assertEqual((self.record.waiting_notices(), self.record.is_paused()), ([], False))
        self.assertEqual(self.call("GET", "/classic")[0], 404)

    def test_a_website_cannot_borrow_the_address(self):
        for host in (f"evil.example:{self.port}", "127.0.0.1:1", "127.0.0.1", f"8.8.8.8:{self.port}", "[::1]", "é"):
            with socket.create_connection(("127.0.0.1", self.port), 5) as link:
                link.sendall(f"GET /api/live HTTP/1.1\r\nHost: {host}\r\n\r\n".encode())
                self.assertIn(b" 403 ", link.recv(100), host)

    def test_only_private_addresses_are_answered(self):
        self.assertTrue(self.server.verify_request(None, ("192.168.1.9", 5)))
        self.assertFalse(self.server.verify_request(None, ("8.8.8.8", 5)))

    def test_idle_connections_are_capped_and_let_go(self):
        held = []
        self.addCleanup(lambda: [link.close() for link in held])
        for _ in range(MOST_CONNECTIONS + 20):
            held.append(socket.create_connection(("127.0.0.1", self.port), 5))
            held[-1].sendall(b"GET / HTTP/1.1\r\n")
        self.assertTrue(until(lambda: not self.server.slots.acquire(blocking=False) or self.server.slots.release()))
        for link in held:
            link.close()

        def works():
            try:
                return self.call("GET", "/api/live")[0] == 200
            except OSError:
                return False
        self.assertTrue(until(works))


class ReviewFindings(ElectionBase):
    def test_the_first_election_is_in_the_history_and_nobody_wrote_its_law(self):
        town = self.live(leader="Odo", propose="no")
        [regime] = self.record.laws()["laws"]
        self.assertEqual([m["kind"] for m in regime["milestones"]], ["election"])
        self.assertEqual(town.law.author, "the town")
        self.assertEqual(self.record.biography("Odo")["stats"]["laws_passed"], 0)

    def test_nobody_envies_an_empty_post(self):
        town = self.live()
        self.assertEqual(town.society["minds"]["Odo"]["emotions"]["envy"], 0)
        self.assertFalse(any("the town chose" in prompt for _, prompt in self.ask.seen))

    def test_a_clock_set_back_does_not_hold_the_town(self):
        loop = TownLoop(self.open_record, FakeModel(), pace=.3)
        loop.record = self.record
        started = time.time()
        loop._rest_until_morning(started + 3600, 2)
        self.assertRegex(loop.status["detail"], "^Day 2 starts ")
        self.assertLess(time.time() - started, 3)


if __name__ == "__main__":
    unittest.main()
