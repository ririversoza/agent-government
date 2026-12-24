"""Starts the local model through LM Studio when needed, and puts it away afterwards."""
import json
import subprocess
from pathlib import Path

from town.brain import ADDRESS, MODEL, _open

LMS = Path.home() / ".lmstudio" / "bin" / "lms"
SOURCE_MODEL = "qwen/qwen3.5-9b"
IDLE_SECONDS_BEFORE_UNLOAD = 1800
START_TIMEOUT, LOAD_TIMEOUT = 60, 240


class ModelServer:
    def __init__(self, address: str = ADDRESS, model: str = MODEL):
        self.address = address.rstrip("/")
        self.model = model
        self.started_server = self.loaded_model = False

    def _lms(self, *args, timeout=START_TIMEOUT):
        try:
            done = subprocess.run([str(LMS), *args], capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"LM Studio did not respond: {error}", flush=True)
            return False
        if done.returncode:
            print(f"LM Studio said: {(done.stderr or done.stdout)[-300:]}", flush=True)
        return done.returncode == 0

    def _loaded(self) -> bool | None:
        """True or False if the server answers, None if it does not."""
        try:
            with _open(f"{self.address}/api/v0/models", 5, local=True) as response:
                models = json.load(response)["data"]
            return any(m.get("id") == self.model and m.get("state", "loaded") == "loaded" for m in models)
        except (OSError, ValueError, KeyError):
            return None

    def wake(self):
        """Safe to call at any time; does only what is missing."""
        if (self.address, self.model) != (ADDRESS, MODEL):
            return      # a model or address of your own: you start it, so the page never names the wrong model
        loaded = self._loaded()
        if loaded is None:
            self.started_server = self._lms("server", "start", "--port", "1234") or self.started_server
            loaded = self._loaded()
        if not loaded:
            print("Loading the 9B model. This takes a few seconds.", flush=True)
            self.loaded_model = self._lms("load", SOURCE_MODEL, "-c", "8192", "--parallel", "1", "--ttl",
                                          str(IDLE_SECONDS_BEFORE_UNLOAD), "--identifier", self.model, "-y",
                                          timeout=LOAD_TIMEOUT) or self.loaded_model

    def put_away(self):
        """Undo only what this program started."""
        if self.loaded_model:
            self._lms("unload", self.model)
        if self.started_server:
            self._lms("server", "stop")
