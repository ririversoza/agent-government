import http.client
import http.server
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import run
from town import brain
from town.model_server import ModelServer


def reply(content, finish="stop", refusal=None):
    message = {"content": content}
    if refusal is not None:
        message["refusal"] = refusal
    return {"choices": [{"finish_reason": finish, "message": message}]}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


AZURE_CONFIG = brain.ModelConfig(
    provider="azure",
    endpoint="https://demo.services.ai.azure.com/openai/v1/",
    model="gpt-4.1-mini",
    api_key="test-key",
)

LOCAL_CONFIG = brain.ModelConfig(
    provider="local",
    endpoint="http://127.0.0.1:1234",
    model="gov-9b",
    reasoning_effort="none",
)


class Ask(unittest.TestCase):
    def ask(self, replies, fields=None, check=lambda r: r, config=AZURE_CONFIG):
        self.sent, queue = [], list(replies)

        def post(body):
            self.sent.append(body)
            return queue.pop(0)
        return brain.ask("role", "task", fields if fields is not None else {"speech": {"type": "string"}},
                         check, post, config=config)

    def test_good_reply_azure_defaults(self):
        self.assertEqual(self.ask([reply('{"speech": "hi"}')]), {"speech": "hi"})
        sent = self.sent[0]
        self.assertEqual(sent["model"], "gpt-4.1-mini")
        self.assertEqual(sent["max_completion_tokens"], brain.AZURE_MAX_TOKENS)
        self.assertEqual(sent["temperature"], 0.8)
        self.assertNotIn("reasoning_effort", sent)
        self.assertNotIn("max_tokens", sent)

    def test_good_reply_local_keeps_local_parameters(self):
        self.assertEqual(self.ask([reply('{"speech": "hi"}')], config=LOCAL_CONFIG), {"speech": "hi"})
        sent = self.sent[0]
        self.assertEqual(sent["reasoning_effort"], "none")
        self.assertEqual(sent["max_tokens"], brain.MAX_TOKENS)

    def test_azure_strips_numeric_bounds_from_strict_schema_and_validates_locally(self):
        fields = {"amount": {"type": "integer", "minimum": 0, "maximum": 3}}
        result = self.ask([reply('{"amount": 5}'), reply('{"amount": 2}')], fields=fields)
        self.assertEqual(result, {"amount": 2})
        sent_schema = self.sent[0]["response_format"]["json_schema"]["schema"]
        self.assertEqual(sent_schema["properties"]["amount"], {"type": "integer"})
        self.assertIn("at most 3", self.sent[1]["messages"][1]["content"])

    def test_bad_replies_are_asked_again_with_the_reason(self):
        self.assertEqual(self.ask([reply("not json"), reply("{}", "length"), reply('{"speech": "ok"}')]),
                         {"speech": "ok"})
        self.assertIn("too long", self.sent[2]["messages"][1]["content"])

    def test_refusal_and_content_filter_retry_cleanly(self):
        self.assertEqual(
            self.ask([reply(None, finish="content_filter"), reply(None, refusal="nope"), reply('{"speech": "ok"}')]),
            {"speech": "ok"},
        )
        self.assertIn("content policy", self.sent[1]["messages"][1]["content"])
        self.assertIn("refused", self.sent[2]["messages"][1]["content"])

    def test_gives_up_with_a_clear_error(self):
        def refuse(_):
            raise ValueError("bad plan")
        with self.assertRaisesRegex(brain.BadReply, "bad plan"):
            self.ask([reply(json.dumps({}))] * 3, fields={}, check=refuse)

    def test_model_not_running_or_cut_off(self):
        for problem in (ConnectionRefusedError(), http.client.IncompleteRead(b"x")):
            with patch("town.brain._open", side_effect=problem), self.assertRaises(brain.ModelAsleep):
                brain.ask("role", "task", {}, config=AZURE_CONFIG)

    def test_a_question_that_is_too_long_is_skipped_not_repeated_for_ever(self):
        error = urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b"exceeds the context length"))
        self.addCleanup(error.close)
        with patch("town.brain._open", side_effect=error), self.assertRaises(brain.BadReply):
            brain.ask("role", "task", {}, config=AZURE_CONFIG)

    def test_content_filter_http_400_is_skipped(self):
        error = urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b'{"error":{"code":"content_filter"}}'))
        self.addCleanup(error.close)
        with patch("town.brain._open", side_effect=error), self.assertRaises(brain.BadReply):
            brain.ask("role", "task", {}, config=AZURE_CONFIG)

    def test_auth_error_fails_fast_as_config_error(self):
        error = urllib.error.HTTPError("u", 401, "unauthorized", {}, io.BytesIO(b"invalid key"))
        self.addCleanup(error.close)
        with patch("town.brain._open", side_effect=error), self.assertRaises(brain.ModelConfigError):
            brain.ask("role", "task", {}, config=AZURE_CONFIG)

    def test_rate_limit_preserves_retry_after(self):
        error = urllib.error.HTTPError("u", 429, "too many", {"Retry-After": "17"}, io.BytesIO(b"rate limited"))
        self.addCleanup(error.close)
        with patch("town.brain._open", side_effect=error):
            with self.assertRaises(brain.ModelAsleep) as ctx:
                brain.ask("role", "task", {}, config=AZURE_CONFIG)
        self.assertEqual(ctx.exception.retry_after, 17.0)

    def test_adapts_automatically_when_azure_rejects_temperature_or_max_completion_tokens(self):
        seen_bodies = []

        def fake_urlopen(req, timeout=None, local=False):
            body = json.loads(req.data)
            seen_bodies.append(body)
            if "temperature" in body:
                raise urllib.error.HTTPError(
                    req.full_url, 400, "bad", {},
                    io.BytesIO(b"Unsupported value: 'temperature' does not support 0.8 with this model."),
                )
            if "max_completion_tokens" in body:
                raise urllib.error.HTTPError(
                    req.full_url, 400, "bad", {},
                    io.BytesIO(b"Unrecognized request argument supplied: max_completion_tokens"),
                )
            return FakeResponse(json.dumps(reply('{"speech": "adapted"}')).encode())

        client = brain.ModelClient(AZURE_CONFIG)
        with patch("town.brain._open", side_effect=fake_urlopen):
            first = client.ask("role", "task", {"speech": {"type": "string"}})
            second = client.ask("role", "task", {"speech": {"type": "string"}})
        self.assertEqual(first, {"speech": "adapted"})
        self.assertEqual(second, {"speech": "adapted"})
        self.assertEqual(len(seen_bodies), 4)  # 3 on first turn (adapt temp + tokens), 1 remembered on second turn
        self.assertNotIn("temperature", seen_bodies[-1])
        self.assertIn("max_tokens", seen_bodies[-1])


class StartingTheModel(unittest.TestCase):
    def loads(self, config):
        server = ModelServer(address=config.endpoint, model=config.model)
        with patch.object(server, "_loaded", return_value=False), patch.object(server, "_lms", return_value=True) as lms:
            server.wake()
        return [call.args[0] for call in lms.call_args_list]

    def test_the_default_model_is_loaded_but_never_one_of_your_own(self):
        self.assertEqual(self.loads(brain.ModelConfig.from_env({})), ["load"])
        self.assertEqual(self.loads(brain.ModelConfig(endpoint="http://127.0.0.1:9999", model="mine")), [])


class SafeByDefault(unittest.TestCase):
    KEYS = {"AZURE_OPENAI_ENDPOINT": "https://res.openai.azure.com", "AZURE_OPENAI_API_KEY": "secret",
            "AZURE_OPENAI_DEPLOYMENT": "m"}

    def azure(self, **changes):
        return brain.ModelConfig.from_env({"MODEL_PROVIDER": "azure", **self.KEYS, **changes})

    def http_error(self, code, body=b"no"):
        error = urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(body))
        self.addCleanup(error.close)
        return error

    def test_the_local_model_is_used_even_when_azure_keys_are_set(self):
        for env in ({}, self.KEYS, {**self.KEYS, "MODEL_PROVIDER": ""}):
            config = brain.ModelConfig.from_env(env)
            config.validate()
            self.assertEqual(config.provider, "local")
            self.assertTrue(config.chat_url().startswith("http://127.0.0.1:1234/"))
        self.assertEqual(brain.ModelConfig().provider, "local")

    def test_local_mode_stays_on_this_computer(self):
        for address in ("http://example.com", "http://192.168.1.5:1234", "http://127.0.0.1.example.com", "http://127.0.0.1@example.com"):
            with self.subTest(address), self.assertRaises(brain.ModelConfigError):
                brain.ModelConfig(provider="local", endpoint=address).validate()
        brain.ModelConfig(provider="local", endpoint="http://localhost:9999").validate()

    def test_a_key_is_never_sent_over_plain_http(self):
        with self.assertRaisesRegex(brain.ModelConfigError, "https"):
            self.azure(AZURE_OPENAI_ENDPOINT="http://res.openai.azure.com").validate()

    def test_a_badly_pasted_key_is_refused_without_repeating_it(self):
        for name in ("AZURE_OPENAI_API_KEY", "AZURE_OPENAI_BEARER_TOKEN"):
            for bad in ("hush\nhush", "hush hush", "hush\u200b"):
                with self.subTest(name), self.assertRaises(brain.ModelConfigError) as caught:
                    self.azure(**{name: bad}).validate()
                self.assertNotIn("hush", str(caught.exception))

    def test_an_error_that_repeats_the_key_is_cleaned(self):
        for filler in (0, 495):         # the second would be cut in the middle of the key
            with patch("town.brain._open", side_effect=self.http_error(400, b"x" * filler + b"test-key")):
                with self.assertRaises(brain.BadReply) as caught:
                    brain.ModelClient(AZURE_CONFIG).ask("role", "task", {})
            self.assertNotIn("test-", str(caught.exception))

    def test_a_proxy_never_carries_a_request_to_this_computer(self):
        for address, direct in (("http://127.0.0.1:9999", True), ("https://res.openai.azure.com", False)):
            answer = FakeResponse(json.dumps(reply("{}")).encode())
            with patch("town.brain._open", return_value=answer) as opened:
                brain.ModelClient(self.azure(AZURE_OPENAI_ENDPOINT=address)).ask("role", "task", {})
            self.assertEqual(opened.call_args.args[2], direct)

    def test_one_rejected_request_is_skipped_but_many_make_the_town_wait(self):
        client = brain.ModelClient(AZURE_CONFIG)
        with patch("town.brain._open", side_effect=lambda *_: (_ for _ in ()).throw(self.http_error(400, b"odd"))):
            for _ in range(brain.MOST_REJECTED - 1):
                with self.assertRaises(brain.BadReply):
                    client.ask("role", "task", {})
            with self.assertRaises(brain.ModelAsleep):
                client.ask("role", "task", {})

    def test_a_short_403_or_404_is_waited_out(self):
        for code in (403, 404):
            with patch("town.brain._open", side_effect=self.http_error(code)), self.assertRaises(brain.ModelAsleep):
                brain.ModelClient(AZURE_CONFIG).ask("role", "task", {})

    def test_redirects_are_not_followed(self):
        asked = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                asked.append(self.path)
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()
            do_GET = do_POST

            def log_message(self, *_):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        config = brain.ModelConfig(provider="local", endpoint=f"http://127.0.0.1:{server.server_port}")
        with patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:9"}), self.assertRaises(brain.ModelAsleep):
            brain.ModelClient(config).ask("role", "task", {})
        self.assertEqual(asked, ["/v1/chat/completions"])


class AzureConfigTests(unittest.TestCase):
    def test_azure_chat_url_variants(self):
        self.assertEqual(
            brain.azure_chat_url("https://res.openai.azure.com", "gpt-4o"),
            "https://res.openai.azure.com/openai/v1/chat/completions",
        )
        self.assertEqual(
            brain.azure_chat_url("https://res.services.ai.azure.com/openai/v1/", "gpt-4.1"),
            "https://res.services.ai.azure.com/openai/v1/chat/completions",
        )
        self.assertEqual(
            brain.azure_chat_url("https://res.openai.azure.com/openai/v1", "gpt-6-luna", "2025-01-01-preview"),
            "https://res.openai.azure.com/openai/v1/chat/completions",
        )
        self.assertEqual(
            brain.azure_chat_url("https://res.services.ai.azure.com/api/projects/town-proj", "gpt-4.1"),
            "https://res.services.ai.azure.com/openai/v1/chat/completions",
        )
        self.assertEqual(
            brain.azure_chat_url("https://res.openai.azure.com/", "gpt-4o", "2024-10-21"),
            "https://res.openai.azure.com/openai/deployments/gpt-4o/chat/completions?api-version=2024-10-21",
        )
        target = "https://res.cognitiveservices.azure.com/openai/deployments/my-dep/chat/completions?api-version=2025-01-01-preview"
        self.assertEqual(brain.azure_chat_url(target), target)

    def test_from_env_and_headers(self):
        cfg = brain.ModelConfig.from_env({
            "MODEL_PROVIDER": "azure",
            "AZURE_OPENAI_ENDPOINT": "https://res.openai.azure.com/openai/deployments/gpt-4o/chat/completions?api-version=2024-10-21",
            "AZURE_OPENAI_API_KEY": "secret",
        })
        cfg.validate()
        self.assertEqual(cfg.model, "gpt-4o")
        self.assertEqual(cfg.headers()["api-key"], "secret")

        bearer_cfg = brain.ModelConfig.from_env({
            "MODEL_PROVIDER": "azure",
            "AZURE_OPENAI_ENDPOINT": "https://res.services.ai.azure.com",
            "AZURE_OPENAI_DEPLOYMENT": "gpt-5-mini",
            "AZURE_OPENAI_BEARER_TOKEN": "tok",
        })
        bearer_cfg.validate()
        self.assertEqual(bearer_cfg.headers()["Authorization"], "Bearer tok")
        self.assertEqual(bearer_cfg.effective_max_tokens(), brain.AZURE_REASONING_MAX_TOKENS)
        self.assertTrue(brain.ModelClient(bearer_cfg)._drop_temperature)

    def test_missing_azure_config_raises_clear_error(self):
        cfg = brain.ModelConfig.from_env({"MODEL_PROVIDER": "azure"})
        with self.assertRaisesRegex(brain.ModelConfigError, "AZURE_OPENAI_ENDPOINT"):
            cfg.validate()

    def test_load_dotenv_does_not_override_existing_env(self):
        with tempfile.TemporaryDirectory() as folder:
            env_file = Path(folder) / ".env"
            env_file.write_text('# comment\nTEST_AZ_A="from-file"\nTEST_AZ_B=from-file\n', encoding="utf-8")
            with patch.dict(os.environ, {"TEST_AZ_B": "from-shell"}, clear=False):
                os.environ.pop("TEST_AZ_A", None)
                brain.load_dotenv(env_file)
                self.assertEqual(os.environ["TEST_AZ_A"], "from-file")
                self.assertEqual(os.environ["TEST_AZ_B"], "from-shell")
                os.environ.pop("TEST_AZ_A", None)

    def test_run_main_fails_fast_when_azure_not_configured(self):
        with patch.dict(os.environ, {}, clear=True), patch("town.brain.load_dotenv"):
            stderr = io.StringIO()
            with patch("sys.stderr", stderr):
                code = run.main(["--provider", "azure"])
        self.assertEqual(code, 1)
        self.assertIn("AZURE_OPENAI_ENDPOINT", stderr.getvalue())
