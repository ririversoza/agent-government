"""Keeps the days coming until it is told to stop. Waits politely if paused or if the model goes away."""
import sqlite3
import threading
import traceback
import time
from datetime import date, datetime

from town.brain import ModelAsleep, ask as ask_model
from town.day import Day
from town.luna import SpendLimit
from town.people import starting_town
from town.record import Record

RETRY_SECONDS = 10


class Stopped(Exception):
    pass


class TownLoop(threading.Thread):
    def __init__(self, open_record=Record, ask=ask_model, wake_model=lambda: None, last_day=None, model_label="", pace=0, new_town=starting_town):
        super().__init__(name="town", daemon=True)
        self.open_record, self.ask_model, self.wake_model, self.last_day = open_record, ask, wake_model, last_day
        self.model_label = model_label
        self.new_town = new_town        # makes the first morning, if the file is new
        self.pace = pace            # the shortest time from one morning to the next, in seconds
        self.stopping = threading.Event()
        self.status = {"state": "starting", "detail": ""}
        self.record = None
        self.backup = {"last": None, "error": ""}
        self.phase = ""
        self.today = 0
        self.current = ""
        self.started = None
        self.turns = self.failures = 0
        self.latency = 0
        self.until = {}
        self.control_lock = threading.Lock()

    def control(self, record, body):
        mode = body.get("mode")
        if mode not in ("turn","phase","day","until","event","pause","resume"):
            raise ValueError("Unknown run control")
        if mode == "until" and (type(body.get("day")) is not int or body["day"] <= record.finished_day()):
            raise ValueError("Choose an unfinished day.")
        if mode=="event" and body.get("kind") not in ("death","birth","home","theft","trial","law","election","alliance","project","pledge","late","discovery","shortage","warning","injury","separation"):
            raise ValueError("Choose an event.")
        with self.control_lock:
            self.until = {} if mode in ("pause","resume") else dict(mode=mode,kind=body.get("kind"),day=body.get("day"),name=str(body.get("name",""))[:40])
            record.set_paused(mode=="pause")

    def _check(self, boundary, kind="", speaker="", text="", data=None):
        with self.control_lock:
            rule=self.until
            if not rule:
                return
            mode=rule["mode"]
            hit=mode==boundary or (mode=="until" and boundary=="day" and self.today>=rule["day"])
            if boundary=="day" and mode=="phase":
                hit=True
            if boundary=="event" and mode=="event":
                event=rule["kind"]
                name=rule["name"]
                hit=(event==kind and (not name or name==speaker or name in text))
                if event=="injury" and kind=="work":
                    hit=any(r["change"]<0 and (not name or r["name"]==name) for r in data)
                if event=="late" and kind=="pledge":
                    hit=data["status"]=="late" and (not name or name in text)
                if event=="separation" and kind=="home":
                    hit=("separated" in text or "alone" in text) and (not name or name in text)
                if event=="discovery" and kind=="work":
                    hit=any("discovered " in r["did"] and (not name or name==r["name"]) for r in data)
            if hit:
                self.record.set_paused(True)
                self.until={}

    def _gate(self):
        while self.record.is_paused():
            self._set("paused")
            self._rest(.15)
        self._rest(0)

    def _phase(self,phase,day):
        if phase!="Morning":
            self._check("phase")
        self.phase,self.today=phase,day
        self._gate()

    def diagnostics(self):
        client=getattr(self.ask_model,"__self__",None)
        started=self.started
        return dict(phase=self.phase,day=self.today,current=self.current,
                    seconds=round(time.monotonic()-started) if started else 0,
                    turns=self.turns,failures=self.failures,latency=round(self.latency,2),
                    tokens=getattr(client,"total_tokens",0),until=self.until,
                    spend=client.wallet.report() if hasattr(client,"wallet") else None,
                    thinking_problem=getattr(client,"thinking_problem",""))

    def _set(self, state, detail=""):
        self.status = {"state": state, "detail": detail}

    def _rest(self, seconds):
        if self.stopping.wait(seconds):
            raise Stopped

    def _ask(self, *args):
        """Ask the model, but first respect pause and stop. If the model is away, keep trying for ever."""
        while True:
            self._gate()
            try:
                self._set("running")
                fields=args[2]
                action=next((title for key,title in (("diary","writing a diary"),("work","choosing work"),
                    ("accept","considering an offer"),("propose","reviewing the law"),("guilty","weighing evidence"),
                    ("plan_1","voting"),("headline","closing the day"),("story","reviewing memories"),
                    ("buy_amount","trading"),("speech","speaking")) if key in fields),"taking a turn")
                who=args[0].split(",")[0].removeprefix("You are ") if "Your own AGENTS.md" in args[0] else "Clerk"
                self.current=f"{who} · {action}"
                self.started=time.monotonic()
                try:
                    result=self.ask_model(*args)
                except ModelAsleep:
                    self.failures+=1
                    raise
                except Exception:
                    self.failures+=1
                    self._check("turn")
                    raise
                finally:
                    self.latency=time.monotonic()-self.started
                    self.started=None
                    self.current=""
                    self.turns+=1
                self._keep_thinking(who)
                self._check("turn")
                return result
            except ModelAsleep as error:
                wait = max(RETRY_SECONDS, getattr(error, "retry_after", None) or 0)
                self._set("waiting", f"{error}. Trying again in {int(round(wait))} seconds.")
                self.wake_model()
                self._rest(wait)

    def _keep_thinking(self, who):
        """Saved for the page only, like a diary nobody in town can open."""
        thinking = getattr(getattr(self.ask_model, "__self__", None), "last_thinking", "")
        if thinking:
            self.record.event(self.today, "thinking", who, thinking.encode(errors="replace").decode().replace("**", ""), private=True)

    def _rest_until_morning(self, began, day):
        """Wait out the rest of the pace. "Run until" on the page skips the wait."""
        morning = began + self.pace
        while time.time() < morning and not self.until:
            self._gate()
            morning = min(morning, time.time() + self.pace)      # the clock may have been set back
            when = datetime.fromtimestamp(morning)
            self._set("resting", f"Day {day} starts {'' if morning - time.time() < 20 * 3600 else f'on {when:%d %b} '}at {when:%H:%M}")
            self._rest(min(.5, max(0, morning - time.time())))

    def _back_up(self):
        """A backup that fails must be seen on the page, but must not stop the town."""
        try:
            copy = self.record.back_up(date.today().isoformat())
            self.backup = {"last": copy and copy.name, "error": ""}
        except (OSError, sqlite3.Error) as error:
            print(f"Could not back up the town: {error}", flush=True)
            self.backup = {**self.backup, "error": str(error)}

    def run(self):
        self.record = self.open_record()
        self.record.on_phase=self._phase
        self.record.on_event=lambda *args:self._check("event",*args)
        try:
            town = self.record.load_town(self.new_town)
            self._back_up()
            while self.last_day is None or town.day < self.last_day:
                self._gate()
                began = time.time()
                town = Day(town, self.record, self._ask).live()
                if min(town.society["resources"].values()) < 20:
                    self._check("event","shortage")
                self._check("day")
                print(f"Day {town.day} done. {len(town.people)} people, law: {town.law.title}", flush=True)
                self._back_up()
                if self.last_day is None or town.day < self.last_day:
                    self._rest_until_morning(began, town.day + 1)
            self._set("finished", f"Reached day {town.day}.")
        except Stopped:
            self._set("stopped")
        except SpendLimit as limit:
            print(limit, flush=True)
            self._set("stopped", str(limit))
        except Exception as error:      # the thread's last line of defence: show it on the page, never hide it
            traceback.print_exc()
            self._set("broken", f"{type(error).__name__}: {error}")
        finally:
            self.record.close()

    def stop(self):
        self.stopping.set()
