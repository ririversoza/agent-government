"""Run the town for ever and show it at http://127.0.0.1:8750. Press Ctrl-C to stop; it carries on next time."""
import argparse
import ctypes
import signal
import subprocess
import random
import sys
import threading
import urllib.parse
from functools import partial
from pathlib import Path

from town.brain import ModelClient, ModelConfig, ModelConfigError
from town.loop import TownLoop
from town.luna import SPENDING_FOLDER, LunaClient, Wallet, find_key
from town.model_server import ModelServer
from town.record import DB_PATH, Record
from town.people import LARGEST_TOWN, starting_town
from town.phone import PhoneServer
from town.web import TownServer
from town.world import SMALLEST_TOWN

try:
    import fcntl
except ImportError:
    fcntl = None

try:
    import msvcrt
except ImportError:
    msvcrt = None

_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001


def _acquire_lock(path: Path):
    lock = open(path, "a+b")
    try:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif msvcrt is not None:
            lock.seek(0)
            if not lock.read(1):
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        lock.close()
        return None
    return lock


def _release_lock(lock) -> None:
    if lock is None:
        return
    try:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_UN)
        elif msvcrt is not None:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    finally:
        lock.close()


def _keep_awake_start():
    if sys.platform == "darwin":
        return subprocess.Popen(["/usr/bin/caffeinate", "-i"])
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(_ES_CONTINUOUS | _ES_SYSTEM_REQUIRED)
        return "win32"
    print("Warning: --keep-awake is only supported on Windows and macOS.", file=sys.stderr)
    return None


def _keep_awake_stop(handle) -> None:
    if handle == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(_ES_CONTINUOUS)
    elif handle is not None:
        handle.terminate()


def main(argv: list[str] | None = None) -> int:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--port", type=int, default=8750)
    options.add_argument("--days", type=int, help="stop after this day number")
    options.add_argument("--db", type=Path, default=DB_PATH, help="use a different town file")
    options.add_argument("--keep-awake", action="store_true", help="stop the computer from sleeping while this runs")
    options.add_argument("--provider", choices=("azure", "local", "openai"), help="model provider (default: local; azure and openai send the town's words to the cloud and can cost money)")
    options.add_argument("--endpoint", help="Azure Foundry OpenAI endpoint URL (or local LM Studio address)")
    options.add_argument("--deployment", "--model", dest="model",
                         help="Azure Foundry OpenAI deployment name (or local model name)")
    options.add_argument("--api-version", help="optional Azure OpenAI api-version for deployment URLs")
    options.add_argument("--reasoning-effort", help="optional reasoning effort for reasoning models")
    options.add_argument("--max-tokens", type=int, help="maximum completion tokens per model turn")
    options.add_argument("--spend-limit", type=float, default=2.0,
                         help="openai only: the most dollars to spend in total, by every town on this computer, ever (default: 2)")
    options.add_argument("--day-every", type=float, default=0, metavar="MINUTES",
                         help="start a new day at most this often (default: 0, no waiting)")
    options.add_argument("--phone", action="store_true",
                         help="also open the page to phones on your own network, 10 ports higher, to look, post announcements and set off sudden events; use only on a network you trust")
    options.add_argument("--people", type=int, default=SMALLEST_TOWN,
                         help=f"how many people a new town starts with, {SMALLEST_TOWN} to {LARGEST_TOWN} (default: {SMALLEST_TOWN}); a town that already exists is not changed")
    args = options.parse_args(argv)
    if not SMALLEST_TOWN <= args.people <= LARGEST_TOWN:
        options.error(f"--people must be from {SMALLEST_TOWN} to {LARGEST_TOWN}")
    if not 0 <= args.day_every <= 7 * 24 * 60:
        options.error("--day-every must be from 0 to 10080 minutes")
    if args.phone and not 0 < args.port <= 65525:
        options.error("--phone needs a --port from 1 to 65525")

    purse = None
    try:
        if args.provider == "openai":
            SPENDING_FOLDER.mkdir(exist_ok=True)
            purse = _acquire_lock(SPENDING_FOLDER / "openai-spend.lock")
            if purse is None:
                raise ModelConfigError("Another town is already spending from this OpenAI limit.")
            client = LunaClient(find_key(), Wallet(SPENDING_FOLDER / "openai-spend.json", args.spend_limit),
                                **{k: v for k, v in (("model", args.model), ("effort", args.reasoning_effort)) if v})
            config = client.config
        else:
            config = ModelConfig.from_env(
                provider=args.provider,
                endpoint=args.endpoint,
                model=args.model,
                api_version=args.api_version,
                reasoning_effort=args.reasoning_effort,
                max_tokens=args.max_tokens,
            )
            config.validate()
            client = ModelClient(config)
    except ModelConfigError as error:
        print(error, file=sys.stderr)
        _release_lock(purse)
        return 1

    args.db.parent.mkdir(parents=True, exist_ok=True)
    lock = _acquire_lock(Path(f"{args.db}.lock"))
    if lock is None:
        print("This town is already running in another window.", file=sys.stderr)
        _release_lock(purse)
        return 1

    model = ModelServer(address=config.endpoint, model=config.model) if config.provider == "local" else None
    model_label = f"OpenAI · {config.model} · thinking {config.reasoning_effort}" if config.provider == "openai" else f"Azure Foundry · {config.model}" if config.provider == "azure" else f"Local · {config.model}"
    open_record = partial(Record, args.db)
    loop = TownLoop(open_record, ask=client.ask, wake_model=model.wake if model else (lambda: None),
                    last_day=args.days, model_label=model_label, pace=args.day_every * 60,
                    new_town=lambda: starting_town(random.randrange(1, 10**6), args.people))
    server = None
    try:
        server = TownServer(args.port, loop, open_record)
        if args.phone:
            server.phone = PhoneServer(args.port + 10, loop, open_record)
    except OSError as error:
        if server:
            server.server_close()
        _release_lock(lock)
        _release_lock(purse)
        print(f"Could not open port {args.port}{f" or {args.port + 10}" if args.phone else ""} ({error}). Try --port 8755.", file=sys.stderr)
        return 1

    awake = _keep_awake_start() if args.keep_awake else None
    for name in ("SIGTERM", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, signal.default_int_handler)

    if config.provider == "azure":
        print("Cloud model: everything the townspeople read and say is sent to it, and it can cost money.", flush=True)
        host = urllib.parse.urlsplit(config.chat_url()).netloc
        print(f"Using Azure Foundry OpenAI deployment {config.model or '(from URL)'} at {host}", flush=True)
    elif config.provider == "openai":
        spend = client.wallet.report()
        print(f"Using OpenAI {config.model}, thinking {config.reasoning_effort}. The town's words go to OpenAI and cost money: "
              f"${spend['spent']:.2f} spent of at most ${spend['limit']:.2f}.", flush=True)
    else:
        print(f"Using local LM Studio model {config.model} at {config.endpoint}", flush=True)
    print(f"The town is at http://127.0.0.1:{args.port}  (Ctrl-C to stop)", flush=True)
    if server.phone:
        print(f"Phones on this network can look, post announcements and set off sudden events at {server.phone.link() or '(no home network found)'}", flush=True)
        threading.Thread(target=server.phone.serve_forever, name="phone", daemon=True).start()
    loop.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping. A day that was cut short starts again next time.", flush=True)
    finally:
        server.server_close()
        if server.phone:
            server.phone.shutdown()
            server.phone.server_close()
        loop.stop()
        loop.join(timeout=130)
        if model is not None:
            model.put_away()
        _keep_awake_stop(awake)
        _release_lock(lock)
        _release_lock(purse)
    return 0


if __name__ == "__main__":
    sys.exit(main())
