"""Talks to the model: LM Studio on this computer, or Azure Foundry OpenAI if you choose it. Nothing leaves the computer unless you do."""
import http.client
import ipaddress
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ADDRESS = "http://127.0.0.1:1234"
MODEL = "gov-9b"
TIMEOUT_SECONDS = 120
MAX_TOKENS = 500
AZURE_MAX_TOKENS = 1000
AZURE_REASONING_MAX_TOKENS = 2000
TRIES = 3
MOST_REJECTED = 3        # turns in a row a cloud model may reject before the town waits for you to look

_STRICT_UNSUPPORTED = frozenset({
    "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf",
    "minLength", "maxLength", "pattern", "format",
})
_DEPLOYMENT_IN_PATH = re.compile(r"/openai/deployments/([^/]+)/")
_REASONING_MODEL_PREFIXES = ("o1", "o3", "o4", "gpt-5")


class BadReply(RuntimeError):
    """The model answered, but never with something usable."""


class ModelAsleep(RuntimeError):
    """The model server is unreachable, overloaded, or temporarily unavailable."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class ModelConfigError(RuntimeError):
    """Required model configuration or credentials are missing or rejected."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would take the key to another address, so it counts as a refusal."""

    def redirect_request(self, *_):
        return None


def _open(request, timeout, local=False):
    """A local request also skips any proxy, which would take it off this computer."""
    skip_proxy = [urllib.request.ProxyHandler({})] if local else []
    return urllib.request.build_opener(_NoRedirect, *skip_proxy).open(request, timeout=timeout)


def is_this_computer(url: str) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _checked_secret(value: str, name: str) -> str:
    """A badly pasted key is refused here, without repeating it, so it can never reach the town file or the page."""
    if value and not re.fullmatch(r"[!-~]+", value):
        raise ModelConfigError(f"{name} has spaces, line breaks or odd characters in it. Paste only the key itself.")
    return value


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE pairs from a local .env file without overriding existing environment variables."""
    env_path = path or (Path(__file__).resolve().parent.parent / ".env")
    if not env_path.is_file():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


def _deployment_from_url(endpoint: str) -> str:
    match = _DEPLOYMENT_IN_PATH.search(urllib.parse.urlsplit(endpoint).path)
    return urllib.parse.unquote(match.group(1)) if match else ""


def _parse_float(value: str | None, name: str) -> float | None:
    if value is None or not str(value).strip():
        return None
    try:
        return float(value)
    except ValueError as error:
        raise ModelConfigError(f"{name} must be a number (got {value!r}).") from error


def _parse_int(value: str | None, name: str) -> int | None:
    if value is None or not str(value).strip():
        return None
    try:
        parsed = int(value)
    except ValueError as error:
        raise ModelConfigError(f"{name} must be a whole number (got {value!r}).") from error
    if parsed <= 0:
        raise ModelConfigError(f"{name} must be positive (got {value!r}).")
    return parsed


def azure_chat_url(endpoint: str, deployment: str = "", api_version: str = "") -> str:
    """Build the Azure Foundry OpenAI chat completions URL from a resource, v1, project, or full target URI."""
    raw = endpoint.strip()
    if not raw:
        raise ModelConfigError("AZURE_OPENAI_ENDPOINT is not set.")
    parsed = urllib.parse.urlsplit(raw)
    if not parsed.netloc or not (parsed.scheme == "https" or parsed.scheme == "http" and is_this_computer(raw)):
        raise ModelConfigError(f"AZURE_OPENAI_ENDPOINT must be an https:// URL (got {raw!r}).")
    path = parsed.path.rstrip("/")
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    if path.endswith("/chat/completions"):
        if api_version and "api-version" not in query and not path.endswith("/openai/v1/chat/completions"):
            query["api-version"] = [api_version]
        return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path,
                                        urllib.parse.urlencode(query, doseq=True), ""))
    if "/api/projects/" in path:
        path = ""
    if path.endswith("/openai/v1"):
        full_path = f"{path}/chat/completions"
    elif path.endswith("/models"):
        full_path = f"{path}/chat/completions"
        if api_version and "api-version" not in query:
            query["api-version"] = [api_version]
    elif api_version:
        if not deployment:
            raise ModelConfigError("AZURE_OPENAI_DEPLOYMENT is not set.")
        dep = urllib.parse.quote(deployment, safe="")
        base = path if path.endswith("/openai") else f"{path}/openai"
        full_path = f"{base}/deployments/{dep}/chat/completions"
        query.setdefault("api-version", [api_version])
    else:
        base = path if path.endswith("/openai") else f"{path}/openai"
        full_path = f"{base}/v1/chat/completions"
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, full_path,
                                    urllib.parse.urlencode(query, doseq=True), ""))


@dataclass(frozen=True)
class ModelConfig:
    provider: str = "local"
    endpoint: str = ""
    model: str = ""
    api_key: str = ""
    bearer_token: str = ""
    api_version: str = ""
    reasoning_effort: str | None = None
    temperature: float | None = 0.8
    max_tokens: int | None = None
    timeout: int = TIMEOUT_SECONDS

    @classmethod
    def from_env(cls, env: dict | None = None, **overrides) -> "ModelConfig":
        if env is None:
            load_dotenv()
            source = os.environ
        else:
            source = env
        provider = (overrides.get("provider") or source.get("MODEL_PROVIDER") or "local").strip().lower()
        if provider not in ("azure", "local"):
            raise ModelConfigError(f"Unknown MODEL_PROVIDER {provider!r}. Use 'azure' or 'local'.")
        if provider == "local":
            endpoint = (overrides.get("endpoint") or source.get("LOCAL_MODEL_ADDRESS") or ADDRESS).strip()
            model = (overrides.get("model") or source.get("LOCAL_MODEL_NAME") or MODEL).strip()
            max_tokens = overrides.get("max_tokens") or MAX_TOKENS
            reasoning = overrides.get("reasoning_effort") if overrides.get("reasoning_effort") is not None else "none"
            temperature = overrides.get("temperature") if overrides.get("temperature") is not None else 0.8
            return cls(provider="local", endpoint=endpoint, model=model, reasoning_effort=reasoning,
                       temperature=temperature, max_tokens=max_tokens)

        endpoint = (overrides.get("endpoint") or source.get("AZURE_OPENAI_ENDPOINT")
                    or source.get("AZURE_FOUNDRY_ENDPOINT") or "").strip()
        deployment = (overrides.get("model") or source.get("AZURE_OPENAI_DEPLOYMENT")
                      or source.get("AZURE_OPENAI_MODEL") or _deployment_from_url(endpoint)).strip()
        api_key = (overrides.get("api_key") or source.get("AZURE_OPENAI_API_KEY")
                   or source.get("AZURE_FOUNDRY_API_KEY") or "").strip()
        bearer = (overrides.get("bearer_token") or source.get("AZURE_OPENAI_BEARER_TOKEN") or "").strip()
        api_version = (overrides.get("api_version") if overrides.get("api_version") is not None
                       else source.get("AZURE_OPENAI_API_VERSION", "")).strip()
        raw_effort = (overrides.get("reasoning_effort") if overrides.get("reasoning_effort") is not None
                      else source.get("AZURE_OPENAI_REASONING_EFFORT", ""))
        reasoning_effort = raw_effort.strip() or None
        raw_temp = overrides.get("temperature")
        if raw_temp is None and "AZURE_OPENAI_TEMPERATURE" in source:
            temperature = _parse_float(source.get("AZURE_OPENAI_TEMPERATURE"), "AZURE_OPENAI_TEMPERATURE")
        elif raw_temp is not None:
            temperature = float(raw_temp)
        else:
            temperature = 0.8
        raw_max = overrides.get("max_tokens")
        if raw_max is None:
            max_tokens = _parse_int(source.get("AZURE_OPENAI_MAX_TOKENS"), "AZURE_OPENAI_MAX_TOKENS")
        else:
            max_tokens = int(raw_max)
        return cls(provider="azure", endpoint=endpoint, model=deployment, api_key=api_key, bearer_token=bearer,
                   api_version=api_version, reasoning_effort=reasoning_effort, temperature=temperature,
                   max_tokens=max_tokens)

    def effective_max_tokens(self) -> int:
        if self.max_tokens is not None:
            return self.max_tokens
        if self.provider == "local":
            return MAX_TOKENS
        if self.reasoning_effort and self.reasoning_effort != "none":
            return AZURE_REASONING_MAX_TOKENS
        if self.model.lower().startswith(_REASONING_MODEL_PREFIXES):
            return AZURE_REASONING_MAX_TOKENS
        return AZURE_MAX_TOKENS

    def chat_url(self) -> str:
        if self.provider == "local":
            base = (self.endpoint or ADDRESS).rstrip("/")
            return base if base.endswith("/chat/completions") else f"{base}/v1/chat/completions"
        return azure_chat_url(self.endpoint, self.model, self.api_version)

    def headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.provider == "azure":
            if self.bearer_token:
                headers["Authorization"] = f"Bearer {self.bearer_token}"
            elif self.api_key:
                headers["api-key"] = self.api_key
        return headers

    def validate(self) -> None:
        if self.provider != "azure":
            if not is_this_computer(self.chat_url()):
                raise ModelConfigError("The local model must be on this computer, such as http://127.0.0.1:1234. "
                                       "To use a cloud model, choose --provider azure.")
            return
        _checked_secret(self.api_key, "AZURE_OPENAI_API_KEY")
        _checked_secret(self.bearer_token, "AZURE_OPENAI_BEARER_TOKEN")
        missing = []
        if not self.endpoint:
            missing.append("AZURE_OPENAI_ENDPOINT")
        if not (self.api_key or self.bearer_token):
            missing.append("AZURE_OPENAI_API_KEY (or AZURE_OPENAI_BEARER_TOKEN)")
        if not self.model and not _deployment_from_url(self.endpoint):
            missing.append("AZURE_OPENAI_DEPLOYMENT")
        if missing:
            raise ModelConfigError(
                "Azure Foundry OpenAI is not configured. Missing: " + ", ".join(missing)
                + ". Set them in your environment, in a .env file, or via CLI flags, or run without --provider azure to use the local model."
            )
        self.chat_url()


def _strict_schema(fields: dict) -> dict:
    """Strip numeric and string constraint keywords rejected by OpenAI strict json_schema."""
    clean = {name: {k: v for k, v in spec.items() if k not in _STRICT_UNSUPPORTED} for name, spec in fields.items()}
    return {"type": "object", "properties": clean, "required": list(clean), "additionalProperties": False}


def _validate_fields(reply: dict, fields: dict) -> None:
    """Enforce field types, enums, and numeric ranges locally after JSON decoding."""
    if not isinstance(reply, dict):
        raise ValueError("reply must be a JSON object")
    for name, spec in fields.items():
        if name not in reply:
            raise ValueError(f"missing field {name}")
        value = reply[name]
        kind = spec.get("type")
        if kind == "integer":
            if type(value) is not int:
                raise ValueError(f"{name} must be a whole number")
            if "minimum" in spec and value < spec["minimum"]:
                raise ValueError(f"{name} must be at least {spec['minimum']}")
            if "maximum" in spec and value > spec["maximum"]:
                raise ValueError(f"{name} must be at most {spec['maximum']}")
        elif kind == "string":
            if not isinstance(value, str):
                raise ValueError(f"{name} must be text")
            if "enum" in spec and value not in spec["enum"]:
                raise ValueError(f"{name} must be one of {spec['enum']}")


def _retry_after(error: urllib.error.HTTPError) -> float | None:
    if not error.headers:
        return None
    header = error.headers.get("Retry-After") or error.headers.get("retry-after")
    if not header:
        return None
    try:
        return max(0.0, min(float(header), 60.0))
    except ValueError:
        return None


class ModelClient:
    """Sends chat completion requests and adapts request parameters when a deployment rejects optional fields."""

    def __init__(self, config: ModelConfig):
        self.config = config
        self.total_tokens = 0
        self._rejected = 0      # turns in a row
        self._drop_temperature = (
            config.provider == "azure"
            and (
                (config.reasoning_effort is not None and config.reasoning_effort != "none")
                or config.model.lower().startswith(_REASONING_MODEL_PREFIXES)
            )
        )
        self._use_max_tokens = config.provider == "local"

    def _build_body(self, system: str, prompt: str, fields: dict) -> dict:
        schema = _strict_schema(fields) if self.config.provider == "azure" else {
            "type": "object", "properties": fields, "required": list(fields), "additionalProperties": False
        }
        body: dict = {
            "model": self.config.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "reply", "strict": True, "schema": schema},
            },
        }
        token_key = "max_tokens" if self._use_max_tokens else "max_completion_tokens"
        body[token_key] = self.config.effective_max_tokens()
        if self.config.temperature is not None and not self._drop_temperature:
            body["temperature"] = self.config.temperature
        if self.config.reasoning_effort is not None:
            body["reasoning_effort"] = self.config.reasoning_effort
        return body

    def _adapt_on_400(self, body: dict, reason: str) -> dict | None:
        lower = reason.lower()
        if "temperature" in lower and "temperature" in body:
            self._drop_temperature = True
            return {k: v for k, v in body.items() if k != "temperature"}
        if "max_completion_tokens" in lower and "max_completion_tokens" in body:
            self._use_max_tokens = True
            updated = {k: v for k, v in body.items() if k != "max_completion_tokens"}
            updated["max_tokens"] = body["max_completion_tokens"]
            return updated
        if "max_tokens" in lower and "max_tokens" in body and "max_completion_tokens" in lower:
            self._use_max_tokens = False
            updated = {k: v for k, v in body.items() if k != "max_tokens"}
            updated["max_completion_tokens"] = body["max_tokens"]
            return updated
        return None

    def _without_secrets(self, text: str) -> str:
        for secret in filter(None, (self.config.api_key, self.config.bearer_token)):
            text = text.replace(secret, "(key hidden)")
        return text

    def post(self, body: dict) -> dict:
        self.config.validate()
        url = self.config.chat_url()
        headers = self.config.headers()
        label = "Azure OpenAI" if self.config.provider == "azure" else "LM Studio"
        payload = body
        for _ in range(3):
            request = urllib.request.Request(url, json.dumps(payload).encode(), headers)
            try:
                with _open(request, self.config.timeout, is_this_computer(url)) as response:
                    answer = json.load(response)
                self._rejected = 0
                return answer
            except urllib.error.HTTPError as error:
                try:
                    reason = self._without_secrets(error.read().decode(errors="replace"))[:500]
                    retry_after = _retry_after(error)
                finally:
                    error.close()
                lower = reason.lower()
                if error.code == 400:
                    adapted = self._adapt_on_400(payload, reason)
                    if adapted is not None:
                        payload = adapted
                        continue
                    if "context" in lower or "maximum context length" in lower:
                        raise BadReply("the question was too long for the model") from error
                    if "content_filter" in lower or "content management policy" in lower:
                        raise BadReply("the reply was blocked by the Azure content filter") from error
                    self._rejected += 1
                    if self.config.provider == "azure" and self._rejected < MOST_REJECTED:
                        raise BadReply(f"Azure OpenAI rejected the request (400): {reason}") from error
                if error.code == 401 and self.config.provider == "azure":       # a new key needs a restart anyway
                    raise ModelConfigError(f"Azure OpenAI refused ({error.code}): {reason}") from error
                if error.code == 429:
                    raise ModelAsleep(f"{label} rate limited (429): {reason}", retry_after=retry_after) from error
                raise ModelAsleep(f"{label} refused ({error.code}): {reason}") from error
            except (OSError, http.client.HTTPException) as error:
                raise ModelAsleep(f"{label} is not answering") from error
        raise ModelAsleep(f"{label} rejected adapted requests")

    def ask(self, system: str, prompt: str, fields: dict, check=lambda reply: reply, post=None):
        """Ask for a reply with exactly these fields. A reply that fails `check` is asked for again."""
        send = post or self.post
        problem = ""
        for _ in range(TRIES):
            note = f"\n\nYour last reply could not be used: {problem}. Try again." if problem else ""
            body = self._build_body(system, prompt + note, fields)
            try:
                response = send(body)
                self.total_tokens += (response.get("usage") or {}).get("total_tokens") or 0
                choice = response["choices"][0]
                finish = choice.get("finish_reason")
                if finish == "length":
                    raise ValueError("it was too long")
                if finish == "content_filter":
                    raise ValueError("it was filtered by content policy")
                message = choice["message"]
                if message.get("refusal"):
                    raise ValueError(f"the model refused: {message['refusal']}")
                content = message.get("content")
                if not isinstance(content, str):
                    raise ValueError("the model returned no text")
                reply = json.loads(content)
                _validate_fields(reply, fields)
                json.dumps(reply, ensure_ascii=False).encode()      # half an emoji cannot be saved: a ValueError, so ask again
                return check(reply)
            except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError) as error:
                problem = str(error).encode(errors="replace").decode()      # it is saved, so it must be savable
        raise BadReply(f"no usable reply after {TRIES} tries: {problem}")


def _post(body: dict) -> dict:
    return ModelClient(ModelConfig.from_env()).post(body)


def ask(system: str, prompt: str, fields: dict, check=lambda reply: reply, post=None,
        config: ModelConfig | None = None):
    """Ask for a reply with exactly these fields. A reply that fails `check` is asked for again."""
    return ModelClient(config or ModelConfig.from_env()).ask(system, prompt, fields, check, post=post)
