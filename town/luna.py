"""Talks to OpenAI's GPT-6 Luna, and never spends more than the limit you set. Only used with --provider openai."""
import http.client
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from town.brain import (BadReply, ModelAsleep, ModelClient, ModelConfig, ModelConfigError, _checked_secret, _open,
                        _retry_after, _strict_schema)

URL = "https://api.openai.com/v1/responses"
MODEL = "gpt-6-luna"
EFFORT = "low"
MAX_OUTPUT_TOKENS = 3000        # thinking counts as output
KEYCHAIN_NAME = "agent-government-openai"
KEY_VARIABLE = "AGENT_GOVERNMENT_OPENAI_KEY"
# Billionths of a dollar for one token, from OpenAI's price page in December 2026.
INPUT, CACHED, CACHE_WRITE, OUTPUT = 100, 10, 125, 500
DOLLAR = 1_000_000_000
SPENDING_FOLDER = Path.home() / ".agent-government"     # one place for every town on this computer
MOST_USELESS = 5                # turns or silences in a row before the town stops, so the limit is not used up for nothing
EXTRA_INPUT_TOKENS = 1000       # room for what OpenAI adds around the question
COUNTS = ("spent", "calls", "input_tokens", "cached_tokens", "output_tokens", "thinking_tokens")


class SpendLimit(ModelConfigError):
    """The next question might cost more than what is left, so it is not sent."""


def find_key() -> str:
    key = os.environ.get(KEY_VARIABLE, "").strip()
    if not key and sys.platform == "darwin":
        found = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN_NAME, "-w"],
                               capture_output=True, text=True, check=False)
        key = found.stdout.strip() if found.returncode == 0 else ""
    if not key:
        raise ModelConfigError(f"No OpenAI key found. On a Mac, run save_key.py to put it in the keychain. "
                               f"Elsewhere, set {KEY_VARIABLE}.")
    return _checked_secret(key, "The OpenAI key")


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _dicts(value) -> list:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


class Wallet:
    """Counts every dollar in a small file, so a restart or a fresh copy of the town cannot reset it."""

    def __init__(self, path: Path, limit_dollars: float):
        if not 0 < limit_dollars < 1000:
            raise ModelConfigError("The spending limit must be more than 0 and less than 1000 dollars.")
        self.path, self.limit = Path(path), int(limit_dollars * DOLLAR)
        self.totals = self._read()

    def _read(self) -> dict:
        if not self.path.exists():
            return dict.fromkeys(COUNTS, 0)
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            totals = {name: saved[name] for name in COUNTS}
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise ModelConfigError(f"The spending record {self.path.name} cannot be read, so nothing will be spent.") from error
        if any(type(value) is not int or value < 0 for value in totals.values()):
            raise ModelConfigError(f"The spending record {self.path.name} makes no sense, so nothing will be spent.")
        return totals

    def _save(self, totals: dict):
        fresh = self.path.with_name(self.path.name + ".new")
        try:
            with open(fresh, "w", encoding="utf-8") as file:
                json.dump(totals, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(fresh, self.path)
        except OSError as error:
            raise ModelConfigError(f"The spending record cannot be saved ({error}), so nothing more will be spent.") from error
        self.totals = totals

    def reserve(self, most: int):
        """Count the dearest this question could be, before it is sent."""
        if self.totals["spent"] + most > self.limit:
            raise SpendLimit(f"The spending limit of ${self.limit / DOLLAR:.2f} is reached (${self.totals['spent'] / DOLLAR:.2f} spent). "
                             "The day in progress is not saved. Restart with a higher --spend-limit to carry on.")
        self._save({**self.totals, "spent": self.totals["spent"] + most})

    def refund(self, amount: int):
        self._save({**self.totals, "spent": self.totals["spent"] - amount})

    def settle(self, reserved: int, usage):
        """Swap the reserved amount for the real cost. Without a clear bill, the reserved amount stays."""
        bill = _read_bill(usage)
        if bill is None:
            self._save({**self.totals, "calls": self.totals["calls"] + 1})
            return
        cost, counts = bill
        self._save({"spent": self.totals["spent"] - reserved + cost, "calls": self.totals["calls"] + 1,
                    **{name: self.totals[name] + counts[name] for name in COUNTS[2:]}})

    def report(self) -> dict:
        return {"spent": round(self.totals["spent"] / DOLLAR, 4), "limit": self.limit / DOLLAR, "calls": self.totals["calls"]}


def _read_bill(usage) -> tuple | None:
    """(cost, token counts), or None if the bill is unclear. Unexplained input is charged at the dearest rate."""
    usage = _dict(usage)
    into, out = usage.get("input_tokens"), usage.get("output_tokens")
    if type(into) is not int or type(out) is not int or into < 0 or out < 0:
        return None
    details = _dict(usage.get("input_tokens_details"))
    cached, written = details.get("cached_tokens"), details.get("cache_write_tokens")
    clear = type(cached) is int and type(written) is int and cached >= 0 and written >= 0 and cached + written <= into
    if not clear:
        cached, written = 0, into
    thinking = _dict(usage.get("output_tokens_details")).get("reasoning_tokens")
    cost = (into - cached - written) * INPUT + cached * CACHED + written * CACHE_WRITE + out * OUTPUT
    return cost, {"input_tokens": into, "cached_tokens": cached, "output_tokens": out,
                  "thinking_tokens": thinking if type(thinking) is int and thinking >= 0 else 0}


class LunaClient(ModelClient):
    def __init__(self, key: str, wallet: Wallet, model: str = MODEL, effort: str = EFFORT):
        if model != MODEL:
            raise ModelConfigError(f"Only {MODEL} can be used, because the spending limit needs to know the prices.")
        super().__init__(ModelConfig(provider="openai", endpoint=URL, model=model, api_key=key, reasoning_effort=effort,
                                     max_tokens=MAX_OUTPUT_TOKENS))
        self.wallet = wallet
        self.last_thinking = ""
        self.thinking_problem = ""
        self._useless = 0

    def _build_body(self, system: str, prompt: str, fields: dict) -> dict:
        thinking = {"effort": self.config.reasoning_effort, **({} if self.thinking_problem else {"summary": "auto"})}
        return {"model": self.config.model, "store": False, "service_tier": "default",
                "max_output_tokens": self.config.effective_max_tokens(), "reasoning": thinking,
                "input": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                "text": {"format": {"type": "json_schema", "name": "reply", "strict": True, "schema": _strict_schema(fields)}}}

    def ask(self, *args, **options):
        self.last_thinking = ""
        try:
            reply = super().ask(*args, **options)
        except BadReply as error:
            self._count_useless(f"The last problem: {error}", error)
            raise
        self._useless = 0
        return reply

    def _count_useless(self, detail: str, cause):
        self._useless += 1
        if self._useless >= MOST_USELESS:
            raise ModelConfigError(f"OpenAI gave nothing usable {MOST_USELESS} times in a row, so the town stopped to save your money. "
                                   f"{detail}") from cause

    def post(self, body: dict) -> dict:
        try:
            return self._send(body)
        except _NoSummary as error:
            self.thinking_problem = str(error)
            print(f"Luna's thinking cannot be shown: {error}", flush=True)
            return self._send({**body, "reasoning": {"effort": body["reasoning"]["effort"]}})

    def _send(self, body: dict) -> dict:
        data = json.dumps(body).encode()
        most = (len(data) + EXTRA_INPUT_TOKENS) * CACHE_WRITE + body["max_output_tokens"] * OUTPUT     # a token is at least one byte
        self.wallet.reserve(most)
        request = urllib.request.Request(URL, data, {"Content-Type": "application/json",
                                                     "Authorization": f"Bearer {self.config.api_key}"})
        try:
            with _open(request, self.config.timeout) as response:
                answer = json.load(response)
        except urllib.error.HTTPError as error:     # a refused question is not charged
            self.wallet.refund(most)
            raise self._explain(error, "summary" in body["reasoning"]) from error
        except urllib.error.URLError as error:      # it never reached OpenAI
            self.wallet.refund(most)
            raise ModelAsleep("OpenAI cannot be reached") from error
        except Exception as error:                  # it was sent, so it may be charged: the reserved amount stays
            self._count_useless("It stopped answering half way.", error)
            raise ModelAsleep("OpenAI did not finish its answer", retry_after=60) from error
        answer = _dict(answer)
        self.wallet.settle(most, answer.get("usage"))
        self._rejected = 0
        if answer.get("status") == "failed":
            self._count_useless("It said that it failed.", None)
            raise ModelAsleep("OpenAI failed to answer", retry_after=60)
        return self._as_chat(answer)

    def _explain(self, error, asked_for_summary: bool) -> Exception:
        try:
            with error:
                reason = self._without_secrets(error.read().decode(errors="replace"))[:500]
        except (OSError, http.client.HTTPException):
            reason = ""
        if error.code == 400 and asked_for_summary and "summar" in reason.lower():
            return _NoSummary(reason)
        if error.code in (401, 403):
            return ModelConfigError(f"OpenAI refused the key ({error.code}): {reason}")
        if error.code == 429 and "insufficient_quota" in reason:
            return ModelAsleep("The OpenAI account has no credit left", retry_after=60)
        if error.code == 400:
            self._rejected += 1
            if self._rejected < 3:
                return BadReply(f"OpenAI rejected the question: {reason}")
            return ModelConfigError(f"OpenAI keeps rejecting the questions: {reason}")
        return ModelAsleep(f"OpenAI is busy or has a problem ({error.code})", retry_after=_retry_after(error))

    def _as_chat(self, answer) -> dict:
        """The parts of OpenAI's answer that ModelClient.ask reads. Keeps the thinking aside for the page only."""
        items = _dicts(answer.get("output"))
        self.last_thinking = "\n\n".join(part["text"] for i in items if i.get("type") == "reasoning"
                                         for part in _dicts(i.get("summary")) if isinstance(part.get("text"), str)).strip()
        said = [part for i in items if i.get("type") == "message" for part in _dicts(i.get("content"))]
        reason = _dict(answer.get("incomplete_details")).get("reason")
        finish = "content_filter" if reason == "content_filter" else "length" if reason else "stop"
        text = "".join(part.get("text") or "" for part in said if part.get("type") == "output_text")
        message = {"content": text or None, "refusal": next((part.get("refusal") for part in said if part.get("type") == "refusal"), None)}
        return {"usage": _dict(answer.get("usage")), "choices": [{"finish_reason": finish, "message": message}]}


class _NoSummary(Exception):
    """This model or account may not show summaries of its thinking."""
