"""Day 1's election, the pace, temptation and the phone page."""
import http.client
import json
import socket
import threading
import time
import unittest
from unittest.mock import patch

from tests.fake_model import FakeModel, speaker
from tests.test_day import only
from tests.test_loop_and_web import Base, until
from town import prompts
from town.day import Day
from town.loop import TownLoop
from town.people import starting_town
from town.brain import BadReply
from town.phone import MOST_CONNECTIONS, MOST_WAITING, PhoneServer
from town.work import possible_work


class StartingSize(unittest.TestCase):
    def test_a_new_town_can_start_with_more_people(self):
        town = starting_town(7, 5)
        self.assertEqual(len(set(town.names())), 5)
        self.assertEqual({p.job for p in town.people}, {"farmer", "builder", "doctor", "hunter"})
        self.assertEqual({p.arrived for p in town.people}, {0})
        self.assertEqual(starting_town(7).people, town.people[:3])
        self.assertEqual(town, starting_town(7, 5))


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
    def test_the_town_elects_a_leader_before_it_has_any_law(self):
        town = self.live(leader=only("Wren", "Wren", "Odo"))
        self.assertEqual((town.law.leader, town.law.day, town.voted_on), ("Odo", 0, 1))
        [result] = self.of("election")
        self.assertIn("Leader: Odo (votes: Odo 2, Wren 1).", result["text"])
        self.assertEqual((len(self.of("election_call")), self.record.day(1)["town"]["law"]["leader"]), (1, "Odo"))
        self.assertEqual([m["kind"] for m in self.record.laws()["before_any_law"]], ["election"])
        role = next(role for role, prompt in reversed(self.ask.seen) if role.startswith("You are Odo"))
        self.assertIn("You are the elected leader", role)
        self.assertIn("next on day 30", role)

    def test_everyone_speaks_before_the_secret_vote(self):
        self.live(leader="Odo")
        kinds = [e["kind"] for e in self.events if e["kind"] in ("election_call", "speech", "vote", "election")][:8]
        self.assertEqual(kinds, ["election_call", *["speech"] * 3, *["vote"] * 3, "election"])
        self.assertTrue(all(e["private"] for e in self.of("vote")))

    def test_without_a_majority_two_people_face_a_second_vote(self):
        own = lambda role, prompt: prompt.split("pick only ")[1].split(" or ")[0] if "second and last" in prompt else speaker(role)
        town = self.live(leader=own)
        _, first = self.of("election_call")
        self.assertIn("second vote between", first["text"])
        self.assertIn(f"Leader: {town.law.leader} (votes: {town.law.leader} 3).", self.of("election")[0]["text"])

    def test_nobody_is_not_on_the_ballot(self):
        self.live()
        self.assertFalse(any("nobody" in prompt for _, prompt in self.ask.seen if "Vote in secret for the leader" in prompt))

    def test_unusable_votes_leave_the_post_empty_until_tomorrow(self):
        ask = FakeModel()

        def broken(role, prompt, fields, check=lambda r: r):
            if set(fields) == {"reason", "leader"}:
                raise BadReply("no")
            return ask(role, prompt, fields, check)
        town = Day(self.record.load_town(starting_town), self.record, broken).live()
        self.assertIsNone(town.law.leader)
        [result] = [e for e in self.record.events_of(1) if e["kind"] == "election"]
        self.assertEqual((result["data"], result["text"]), ({}, "No leader was chosen, because nobody voted. The town votes again tomorrow."))
        self.assertEqual(town.society["minds"]["Odo"]["emotions"]["envy"], 0)
        self.assertIsNotNone(Day(town, self.record, FakeModel()).live().law.leader)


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

    def call(self, method, path, body=None, host=None, **more):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            link.request(method, path, body, {"Content-Type": "application/json", **({"Host": host} if host else {}), **more})
            answer = link.getresponse()
            return answer.status, answer.read()
        finally:
            link.close()

    def test_the_phone_can_look(self):
        self.assertEqual({self.call("GET", p)[0] for p in ("/", "/desk.js", "/api/live", "/api/day", "/api/view?section=overview")}, {200})
        self.assertTrue(json.loads(self.call("GET", "/api/live")[1])["view_only"])

    def test_the_phone_cannot_change_anything_else(self):
        for path in ("/api/pause", "/api/control", "/api/nothing"):
            self.assertEqual(self.call("POST", path, '{"text": "x", "paused": true, "mode": "pause"}')[0], 403)
        self.assertEqual((self.record.waiting_notices(), self.record.is_paused()), ([], False))
        self.assertEqual(self.call("GET", "/classic")[0], 404)

    def test_the_phone_can_post_announcements(self):
        here = f"http://127.0.0.1:{self.port}"
        post = lambda **more: self.call("POST", "/api/announce", '{"text": "Rain is coming."}', **more)[0]
        self.assertEqual(post(Origin=here), 200)
        self.assertEqual([n["text"] for n in self.record.waiting_notices()], ["Rain is coming."])
        self.assertEqual([post(Origin="http://evil.example"), post(Origin="http://192.168.1.1"), post(**{"Content-Type": "text/plain"})], [403, 403, 415])
        self.assertEqual([post() for _ in range(MOST_WAITING)], [200] * (MOST_WAITING - 1) + [429])

    def test_the_phone_can_set_off_events_but_no_website_can(self):
        press = lambda **more: self.call("POST", "/api/sudden", '{"event": "storm"}', **more)[0]
        self.assertEqual([press(Origin="http://evil.example"), press(), press()], [403, 200, 400])
        self.assertEqual([row["event"] for row in self.record.waiting_sudden()], ["storm"])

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
    def test_the_first_election_is_in_the_history_of_the_first_law(self):
        self.live(leader="Odo", propose=only("Wren", "yes"), food_share=1, plan_1="yes")
        [regime] = self.record.laws()["laws"]
        self.assertEqual((regime["law"]["leader"], [m["kind"] for m in regime["milestones"]]), ("Odo", ["election"]))

    def test_a_clock_set_back_does_not_hold_the_town(self):
        loop = TownLoop(self.open_record, FakeModel(), pace=.3)
        loop.record = self.record
        started = time.time()
        loop._rest_until_morning(started + 3600, 2)
        self.assertRegex(loop.status["detail"], "^Day 2 starts ")
        self.assertLess(time.time() - started, 3)


if __name__ == "__main__":
    unittest.main()
