"""Luna: the spending limit holds, the key stays hidden, and nobody in town ever sees the thinking."""
import http.client
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import run
from tests.fake_model import FakeModel
from town import luna
from town.brain import BadReply, ModelAsleep, ModelConfigError
from town.loop import TownLoop
from town.luna import CACHE_WRITE, CACHED, DOLLAR, INPUT, OUTPUT, LunaClient, SpendLimit, Wallet
from town.observer import events, read
from town.record import Record

KEY = "sk-test-not-real"
FIELDS = {"plan_1": {"type": "string", "enum": ["yes", "no"]}, "days": {"type": "integer", "minimum": 0, "maximum": 5}}
USAGE = {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 200, "cache_write_tokens": 100}, "output_tokens": 300,
         "output_tokens_details": {"reasoning_tokens": 250}}
COST = 700 * INPUT + 200 * CACHED + 100 * CACHE_WRITE + 300 * OUTPUT


def answer(text='{"plan_1": "yes", "days": 2}', usage=USAGE, thinking="**Why** I trust Odo.", **more):
    return {"output": [{"type": "reasoning", "summary": [{"type": "summary_text", "text": thinking}] if thinking else []},
                       {"type": "message", "content": [{"type": "output_text", "text": text}]}], "usage": usage, **more}


def refusal(code, text="no"):
    return urllib.error.HTTPError(luna.URL, code, "x", {}, io.BytesIO(text.encode()))


class OpenAI:
    """Stands in for the internet. Gives each prepared answer in turn, and the last one for ever."""

    def __init__(self, *answers):
        self.answers, self.requests = list(answers), []

    def __call__(self, request, timeout, local=False):
        self.requests.append(request)
        now = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(now, Exception):
            raise now
        return io.BytesIO(now if isinstance(now, bytes) else json.dumps(now).encode())

    def body(self, number=-1):
        return json.loads(self.requests[number].data)


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file = self.folder / "openai-spend.json"

    def client(self, *answers, limit=2.0):
        self.web = OpenAI(*(answers or (answer(),)))
        patcher = patch.object(luna, "_open", self.web)
        patcher.start()
        self.addCleanup(patcher.stop)
        return LunaClient(KEY, Wallet(self.file, limit))

    def spent(self):
        return json.loads(self.file.read_text())["spent"]


class Asking(Base):
    def test_the_request_and_the_reply(self):
        client = self.client()
        self.assertEqual(client.ask("role", "task", FIELDS), {"plan_1": "yes", "days": 2})
        body = self.web.body()
        self.assertEqual((body["model"], body["store"], body["reasoning"]), ("gpt-6-luna", False, {"effort": "low", "summary": "auto"}))
        self.assertNotIn("temperature", body)
        self.assertNotIn("minimum", json.dumps(body["text"]))
        self.assertEqual(client.last_thinking, "**Why** I trust Odo.")
        self.assertEqual(self.spent(), COST)

    def test_every_try_is_paid_for(self):
        client = self.client(answer("not json"), answer('{"plan_1": "yes", "days": 9}'),
                             answer(status="incomplete", incomplete_details={"reason": "max_output_tokens"}))
        with self.assertRaises(BadReply):
            client.ask("role", "task", FIELDS)
        self.assertEqual((len(self.web.requests), self.spent()), (3, 3 * COST))

    def test_old_thinking_is_not_kept_for_the_next_person(self):
        client = self.client(answer(), answer(thinking=""))
        client.ask("role", "task", FIELDS)
        client.ask("role", "task", FIELDS)
        self.assertEqual(client.last_thinking, "")

    def test_a_refused_summary_is_dropped_and_reported(self):
        client = self.client(refusal(400, "Your organization must be verified to generate reasoning summaries."), answer(thinking=""))
        client.ask("role", "task", FIELDS)
        self.assertEqual(self.web.body()["reasoning"], {"effort": "low"})
        self.assertIn("verified", client.thinking_problem)
        self.assertEqual(self.spent(), COST)

    def test_odd_answers_never_break_the_town(self):
        good = answer()
        part = {"type": "message", "content": [None, "x", {"type": "output_text", "text": '{"plan_1": "yes", "days": 1}'}]}
        for odd in ({**good, "output": [{"type": "reasoning", "summary": [None, "a"]}, part]}, {**good, "usage": [1]},
                    {**good, "usage": {**USAGE, "input_tokens_details": [1], "output_tokens_details": "x"}}):
            self.assertEqual(self.client(odd).ask("role", "task", FIELDS)["plan_1"], "yes")
        for odd in ([], None, {"output": 5}, {**good, "incomplete_details": "max", "output": None}, answer("[" * 200_000),
                    {"output": [{"type": "message", "content": [{"type": "refusal", "refusal": "no \ud83d"}]}]}):
            with self.assertRaises(BadReply) as caught:
                self.client(odd).ask("role", "task", FIELDS)
            str(caught.exception).encode()

    def test_a_problem_that_breaks_off_half_way_is_tried_again(self):
        for cut in (TimeoutError(), ConnectionResetError(), http.client.IncompleteRead(b"x")):
            problem = refusal(503)
            problem.read = lambda *_, cut=cut: (_ for _ in ()).throw(cut)
            with self.assertRaises(ModelAsleep):
                self.client(problem).ask("role", "task", FIELDS)

    def test_the_key_never_shows_in_an_error(self):
        client = self.client(refusal(401, f"bad key {KEY}"))
        with self.assertRaises(ModelConfigError) as caught:
            client.ask("role", "task", FIELDS)
        self.assertNotIn(KEY, str(caught.exception))

    def test_a_rejected_question_is_skipped_but_not_for_ever(self):
        client = self.client(refusal(400), refusal(400), refusal(400))
        for expected in (BadReply, BadReply, ModelConfigError):
            with self.assertRaises(expected):
                client.ask("role", "task", FIELDS)
        self.assertEqual(self.spent(), 0)


class Spending(Base):
    def test_the_limit_is_never_passed(self):
        client = self.client(limit=0.01)
        with self.assertRaises(SpendLimit):
            for _ in range(1000):
                client.ask("role", "task", FIELDS)
        self.assertGreater(len(self.web.requests), 10)
        self.assertLessEqual(self.spent(), 0.01 * DOLLAR)
        sent = len(self.web.requests)
        with self.assertRaises(SpendLimit):         # nor after a restart
            LunaClient(KEY, Wallet(self.file, 0.01)).ask("role", "task", FIELDS)
        self.assertEqual(len(self.web.requests), sent)

    def test_the_reserved_amount_covers_the_dearest_answer(self):
        client = self.client()
        reserved = []
        with patch.object(client.wallet, "reserve", reserved.append):
            client._send(client._build_body("é" * 9000, "task", FIELDS))
        self.assertGreaterEqual(reserved[0], 18000 * CACHE_WRITE + luna.MAX_OUTPUT_TOKENS * OUTPUT)

    def test_an_unclear_bill_counts_as_the_dearest(self):
        for usage in (None, {}, {"input_tokens": "many", "output_tokens": 1}, {"input_tokens": -5, "output_tokens": 1}):
            with self.subTest(usage=usage):
                self.file.unlink(missing_ok=True)
                self.client(answer(usage=usage)).ask("role", "task", FIELDS)
                self.assertGreater(self.spent(), luna.MAX_OUTPUT_TOKENS * OUTPUT)
        self.assertEqual(luna._read_bill({"input_tokens": 10, "output_tokens": 0})[0], 10 * CACHE_WRITE)

    def test_only_questions_that_may_be_charged_are_counted(self):
        for problem, counted in ((refusal(503), False), (refusal(429, "insufficient_quota"), False), (urllib.error.URLError("x"), False),
                                 (TimeoutError(), True), (ConnectionResetError(), True), (b"half an ans", True)):
            with self.subTest(problem=problem):
                self.file.unlink(missing_ok=True)
                with self.assertRaises(ModelAsleep):
                    self.client(problem).ask("role", "task", FIELDS)
                self.assertEqual(self.spent() > 0, counted)

    def test_useless_answers_stop_the_town_before_they_use_up_the_limit(self):
        for useless, posts in ((answer("not json"), 15), (answer(status="failed", output=[], usage=None), 5), (TimeoutError(), 5)):
            with self.subTest(useless=useless):
                self.file.unlink(missing_ok=True)
                client = self.client(useless)
                with self.assertRaises(ModelConfigError):
                    for _ in range(50):
                        try:
                            client.ask("role", "task", FIELDS)
                        except (BadReply, ModelAsleep):
                            pass
                self.assertEqual(len(self.web.requests), posts)

    def test_one_good_answer_forgives_the_bad_ones(self):
        client = self.client(*[TimeoutError(), TimeoutError(), TimeoutError(), TimeoutError(), answer()] * 3)
        for _ in range(15):
            try:
                client.ask("role", "task", FIELDS)
            except ModelAsleep:
                pass
        self.assertEqual(client.wallet.totals["calls"], 3)

    def test_a_damaged_record_or_a_silly_limit_stops_everything(self):
        for text in ("", "{}", "[]", json.dumps({**dict.fromkeys(luna.COUNTS, 0), "spent": -1})):
            self.file.write_text(text)
            with self.assertRaises(ModelConfigError):
                Wallet(self.file, 2)
        self.file.unlink()
        for limit in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ModelConfigError):
                Wallet(self.file, limit)

    def test_an_unknown_model_has_no_price(self):
        with self.assertRaises(ModelConfigError):
            LunaClient(KEY, Wallet(self.file, 2), model="gpt-6-sol")


class ThinkingLoop(Base):
    """Runs whole days with a model that thinks about one unmistakable word."""

    def live(self, limit=None, days=3):
        fake, seen = FakeModel(), []
        path = self.folder / "town.db"

        class Thinker:
            wallet = Wallet(self.file, 2)
            last_thinking = ""

            def ask(self, role, prompt, fields, check=lambda r: r):
                if limit and len(seen) >= limit:
                    raise SpendLimit("The spending limit is reached")
                seen.append(role + prompt)
                self.last_thinking = "XYZZY half an emoji \ud83d"
                return fake(role, prompt, fields, check)

        self.loop = TownLoop(lambda: Record(path), ask=Thinker().ask, last_day=days)
        self.loop.start()
        self.loop.join(30)
        self.assertFalse(self.loop.is_alive())
        record = Record(path)
        self.addCleanup(record.close)
        return record, seen

    def test_nobody_in_town_ever_sees_the_thinking(self):
        record, seen = self.live()
        self.assertEqual(self.loop.status["state"], "finished")
        self.assertFalse([s for s in seen if "XYZZY" in s])
        self.assertNotIn("XYZZY", record.db.execute("SELECT town FROM state").fetchone()[0])
        self.assertNotIn("XYZZY", "".join(f.read_text() for f in (self.folder / "town-agents").rglob("*") if f.is_file()))
        everyone = [e for e in events(record, "*", 3, limit=-1) if e["kind"] == "thinking"]
        self.assertEqual(len(everyone), len(seen))
        self.assertTrue({"Clerk", "Odo", "Wren"} <= {e["speaker"] for e in everyone})
        for viewer in ("", "Odo"):
            for section in ("overview", "timeline", "justice", "profile", "search"):
                fresh = Record(record.path)
                shown = json.dumps(read(fresh, {"viewer": [viewer], "section": [section], "name": ["Odo"], "q": [""]}))
                fresh.close()
                self.assertNotIn("XYZZY", shown)

    def test_the_limit_stops_the_town_and_says_so(self):
        record, seen = self.live(limit=30)
        self.assertEqual((self.loop.status["state"], len(seen)), ("stopped", 30))
        self.assertIn("limit", self.loop.status["detail"])
        self.assertEqual(self.loop.diagnostics()["spend"]["limit"], 2)


class Starting(Base):
    def test_the_key_comes_from_the_keychain(self):
        found = type("Done", (), {"returncode": 0, "stdout": KEY + "\n"})
        with patch.dict("os.environ", {luna.KEY_VARIABLE: ""}), patch.object(luna.sys, "platform", "darwin"), \
                patch.object(luna.subprocess, "run", return_value=found) as asked:
            self.assertEqual(luna.find_key(), KEY)
        self.assertIn(luna.KEYCHAIN_NAME, asked.call_args.args[0])

    def test_no_key_means_no_town(self):
        with patch.object(run, "SPENDING_FOLDER", self.folder), \
                patch.object(run, "find_key", side_effect=ModelConfigError("No OpenAI key found.")), patch("sys.stderr", io.StringIO()) as said:
            self.assertEqual(run.main(["--provider", "openai", "--db", str(self.folder / "t.db"), "--port", "0"]), 1)
        self.assertIn("No OpenAI key", said.getvalue())

    def test_two_towns_cannot_share_one_limit_at_once(self):
        lock = run._acquire_lock(self.folder / "openai-spend.lock")
        self.addCleanup(run._release_lock, lock)
        with patch.object(run, "SPENDING_FOLDER", self.folder), patch.object(run, "find_key", return_value=KEY), patch("sys.stderr", io.StringIO()) as said:
            self.assertEqual(run.main(["--provider", "openai", "--db", str(self.folder / "elsewhere" / "t.db"), "--port", "0"]), 1)
        self.assertIn("already spending", said.getvalue())


if __name__ == "__main__":
    unittest.main()
