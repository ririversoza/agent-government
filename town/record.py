"""Saves everything to one SQLite file. The town writes it, the page reads it."""
import json
import re
import sqlite3
import zlib
from contextlib import closing
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from town import abroad, realm
from town.agents_file import write_files
from town.sudden import EVENTS
from town.work import DayReport
from town.world import STORE_RULES, town_from_dict, town_to_dict, with_new_jobs

DB_PATH = Path(__file__).parent.parent / "data" / "government.db"
MAX_NOTICE_LENGTH = 500
NOTICES_AT_ONCE = 3          # the rest wait for the next turn, so a pile of them cannot swamp the town
DEATHS_SHOWN = 3
RECAP_LINES = 12
LAST_DAYS = 5                # how far back the page explains a death or banishment
BIG_NEWS = ("law", "election", "recall", "death", "arrival", "verdict", "home", "birth")
FIGHTS = ("trial", "rally", "accusation", "defiance", "theft", "refusal")     # worst first, to pick the biggest one
DATE = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
SECRET_FIELDS = ("planned", "coming", "plagues")
NOT_IN_COMMUNITY = ("minds", "education", "kingdom_from", "visits_coming", "abroad")      # secrets until their day comes; the page gets `abroad.overview` instead
BACKUPS_KEPT = 14
TABLES = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK (id = 1), town TEXT);
CREATE TABLE IF NOT EXISTS days(day INTEGER PRIMARY KEY, done INTEGER, season TEXT, headline TEXT, town TEXT);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER, at TEXT, kind TEXT, speaker TEXT,
  text TEXT, data TEXT, private INTEGER);
CREATE INDEX IF NOT EXISTS events_by_day ON events(day);
CREATE INDEX IF NOT EXISTS events_by_kind ON events(kind, id);
CREATE TABLE IF NOT EXISTS lives(name TEXT, day INTEGER, sample TEXT, archive TEXT, PRIMARY KEY(name, day));
CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY AUTOINCREMENT, posted TEXT, text TEXT, read_day INTEGER);
CREATE TABLE IF NOT EXISTS sudden(id INTEGER PRIMARY KEY AUTOINCREMENT, posted TEXT, event TEXT, read_day INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS sudden_waits_once ON sudden(event) WHERE read_day IS NULL;
CREATE TABLE IF NOT EXISTS phases(day INTEGER, phase TEXT, first_id INTEGER, PRIMARY KEY(day,phase));
CREATE TABLE IF NOT EXISTS portraits(day INTEGER, name TEXT, payload BLOB, PRIMARY KEY(day,name));
CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def snapshot(town) -> dict:
    """The town as the page shows it: no diaries (they are events) and none of the clerk's plans."""
    excluded = (*SECRET_FIELDS, "society", "topics", "seed", "evenings", "lineage")
    data = {k: v for k, v in town_to_dict(replace(town, society={})).items() if k not in excluded}
    people = [{k: v for k, v in person.items() if k not in ("diary", "story")} for person in data["people"]]
    minds = town.society.get("minds", {})
    for p in people:
        m = minds.get(p["name"])
        if not m:
            continue
        p["mood"] = max(m["emotions"], key=m["emotions"].get)
        p["faction"] = m["faction"]
        p["connections"] = {other: [b[k] for k in ("trust", "affection", "resentment", "loyalty")]
                            for other,b in m["bonds"].items() if other in minds}
    if minds:
        data["alliances"] = town.society["alliances"]
        data["environment"] = town.society["resources"]
        data["fires"] = town.society.get("fires", [])
        data["abroad"] = abroad.overview(town)
    if realm.of(town):
        data["realm"] = {"king": None, "queen": None, **{realm.title(town, name): name for name in realm.rulers(town)}, "council": realm.council(town), "since": realm.of(town)["since"]}
    today = sum(day == town.day for _, _, day, _ in town.dead)      # all of today's, which are not in the saved town yet
    return {**data, "people": people, "dead": data["dead"][-max(DEATHS_SHOWN, today):]}


def pack(data) -> bytes:
    return zlib.compress(json.dumps(data, ensure_ascii=False).encode(), 6)


def unpack(saved):
    """Towns saved before samples were packed have them as plain text."""
    return json.loads(zlib.decompress(saved) if isinstance(saved, bytes) else saved)


def read_town(saved: str) -> dict:
    """A town as it was saved, for the page."""
    return with_new_jobs(json.loads(saved))


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _law_method_label(law: dict) -> str:
    method = law.get("method", "majority")
    if method == "leader":
        return f"Leader: {law.get('leader') or 'nobody'}"
    if method == "council":
        name = law.get("council_name") or "Council"
        members = ", ".join(law.get("council") or ())
        return f"{name} ({members})" if members else name
    return "Every person must say yes" if method == "everyone" else "More than half must say yes"


def _diff_laws(prev: dict | None, curr: dict) -> list:
    if prev is None:
        return ["First law passed by the town."]
    changes = []
    before_how, after_how = _law_method_label(prev), _law_method_label(curr)
    if before_how != after_how:
        changes.append(f"Decision rule: {before_how} -> {after_how}")
    for key, label in (("food_share", "Daily food share"), ("timber_share", "Daily timber share"), ("tax", "Tax on a day's wage")):
        missing = 1 if key == "tax" else 0        # laws saved before there was a tax are read as having the usual one
        before, after = prev.get(key, missing), curr.get(key, missing)
        if before != after:
            changes.append(f"{label}: {before} -> {after}")
    if prev.get("store_for") != curr.get("store_for"):
        old_s = STORE_RULES.get(prev.get("store_for", "anyone"), prev.get("store_for", ""))
        new_s = STORE_RULES.get(curr.get("store_for", "anyone"), curr.get("store_for", ""))
        changes.append(f"Common store: {old_s} -> {new_s}")
    old_rule, new_rule = prev.get("rule") or "", curr.get("rule") or ""
    if old_rule != new_rule:
        if not old_rule:
            changes.append(f'Promise added: "{new_rule}"')
        elif not new_rule:
            changes.append(f'Promise removed: "{old_rule}"')
        else:
            changes.append(f'Promise changed: "{old_rule}" -> "{new_rule}"')
    old_posts, new_posts = prev.get("posts") or {}, curr.get("posts") or {}
    for post in sorted({*old_posts, *new_posts}):
        old_val, new_val = old_posts.get(post), new_posts.get(post)
        if old_val == new_val:
            continue
        if not old_val and new_val:
            changes.append(f"Office created: {new_val[1]} ({new_val[0]})")
        elif old_val and not new_val:
            changes.append(f"Office abolished: {old_val[1]} (was {old_val[0]})")
        else:
            changes.append(f"Office changed: {old_val[1]} ({old_val[0]}) -> {new_val[1]} ({new_val[0]})")
    return changes or ["Kept the same rules under a new title."]


class Record:
    def __init__(self, path=DB_PATH):
        self.path = Path(path)
        self.agents_folder = None if path == ":memory:" else Path(path).with_name(f"{Path(path).stem}-agents")
        self.db = sqlite3.connect(path, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(TABLES)

    def close(self):
        self.db.close()

    def back_up(self, today: str) -> Path | None:
        """Copy the whole town once a day, and keep the last two weeks. `today` is like 2026-12-24."""
        if self.agents_folder is None:      # a town that lives only in memory
            return None
        folder = self.path.parent / "backups"
        copy = folder / f"{self.path.stem}-{today}.db"
        if not copy.exists():
            folder.mkdir(exist_ok=True)
            for left_over in folder.glob(f"{self.path.stem}-{DATE}.unfinished*"):
                left_over.unlink()
            unfinished = copy.with_suffix(".unfinished")
            with closing(sqlite3.connect(unfinished)) as target:
                self.db.backup(target)
            unfinished.replace(copy)        # so a half-made copy never looks like a good one
            for old in sorted(folder.glob(f"{self.path.stem}-{DATE}.db"))[:-BACKUPS_KEPT]:
                old.unlink()
        return copy

    def _write(self, sql, values=()):
        with self.db:
            return self.db.execute(sql, values).lastrowid

    def _rows(self, sql, values=()):
        return [dict(row) for row in self.db.execute(sql, values)]

    # --- the town ---

    def load_town(self, fresh):
        """The town after its last complete day, or `fresh()` if this is the first run."""
        row = self.db.execute("SELECT town FROM state").fetchone()
        if row:
            return town_from_dict(json.loads(row["town"]))
        town = fresh()
        with self.db:
            self.db.execute("INSERT INTO state VALUES(1, ?)", (json.dumps(town_to_dict(town)),))
            self.db.execute("INSERT INTO days VALUES(0, 1, 'spring', 'The town begins.', ?)", (json.dumps(snapshot(town)),))
        self._write_agents_files(town)
        return town

    def _write_agents_files(self, town, died=()):
        if self.agents_folder:
            write_files(self.agents_folder, town.people, died)

    def begin_day(self, day: int):
        """Clear anything left over from a day that was cut short, and put its notices back on the board."""
        with self.db:
            self.db.execute("DELETE FROM events WHERE day >= ?", (day,))
            self.db.execute("DELETE FROM days WHERE day >= ?", (day,))
            self.db.execute("DELETE FROM phases WHERE day >= ?", (day,))
            self.db.execute("DELETE FROM portraits WHERE day >= ?", (day,))
            self.db.execute("DELETE FROM lives WHERE day >= ?", (day,))
            self.db.execute("UPDATE notices SET read_day = NULL WHERE read_day >= ?", (day,))
            self.db.execute("DELETE FROM sudden WHERE (read_day IS NULL OR read_day >= ?1) AND id NOT IN "
                            "(SELECT MIN(id) FROM sudden WHERE read_day IS NULL OR read_day >= ?1 GROUP BY event)", (day,))      # each waits only once
            self.db.execute("UPDATE sudden SET read_day = NULL WHERE read_day >= ?", (day,))

    def mark_phase(self, phase, day):
        self._write("INSERT OR REPLACE INTO phases SELECT ?, ?, COALESCE(MAX(id),0)+1 FROM events", (day,phase))
        if getattr(self,"on_phase",None):
            self.on_phase(phase,day)

    def show_day(self, town, season: str):
        self._write("INSERT OR REPLACE INTO days VALUES(?, 0, ?, '', ?)", (town.day, season, json.dumps(snapshot(town))))

    def finish_day(self, town, headline: str, died=()):
        with self.db:
            self.db.execute("UPDATE days SET done = 1, headline = ?, town = ? WHERE day = ?",
                            (headline, json.dumps(snapshot(town)), town.day))
            from town.observer import archive
            archive(self.db,town)
            for name, m in town.society.get("minds", {}).items():
                if m.get("ended", town.day) != town.day:
                    continue
                sample = {key:m[key] for key in ("emotions", "traits", "skills", "needs")}
                sample["history"] = m.get("decisions", [])
                sample["plan"] = next((r for r in m["plans"] if r["day"]==town.day), None)
                sample["memories"] = m.get("episodes", [])
                self.db.execute("INSERT OR REPLACE INTO lives VALUES(?,?,?,?)",
                                (name, town.day, pack(sample), pack(m) if m.get("ended") else None))
            self.db.execute("UPDATE state SET town = ?", (json.dumps(town_to_dict(town)),))
        self._write_agents_files(town, died)

    def event(self, day, kind, speaker, text, data=None, private=False):
        self._write("INSERT INTO events(day, at, kind, speaker, text, data, private) VALUES(?,?,?,?,?,?,?)",
                    (day, _now(), kind, speaker, text, json.dumps(data), int(private)))

        if getattr(self,"on_event",None):
            self.on_event(kind,speaker,text,data)

    # --- announcements ---

    def post_notice(self, text: str) -> int:
        clean = " ".join(text.split())
        if not clean:
            raise ValueError("The announcement is empty.")
        if len(clean) > MAX_NOTICE_LENGTH:
            raise ValueError(f"Keep announcements under {MAX_NOTICE_LENGTH} characters.")
        return self._write("INSERT INTO notices(posted, text) VALUES(?, ?)", (_now(), clean))

    def take_notices(self, day: int) -> list:
        rows = self._rows("SELECT id, text FROM notices WHERE read_day IS NULL ORDER BY id LIMIT ?", (NOTICES_AT_ONCE,))
        with self.db:
            self.db.executemany("UPDATE notices SET read_day = ? WHERE id = ?", [(day, r["id"]) for r in rows])
        return [r["text"] for r in rows]

    def waiting_notices(self) -> list:
        return self._rows("SELECT id, posted, text FROM notices WHERE read_day IS NULL ORDER BY id")

    # --- sudden events ---

    def post_sudden(self, event: str) -> int:
        """Each event waits only once, so a double press cannot start two."""
        if event not in EVENTS:
            raise ValueError("There is no such event.")
        try:
            return self._write("INSERT INTO sudden(posted, event) VALUES(?, ?)", (_now(), event))
        except sqlite3.IntegrityError:
            raise ValueError("That event is already on its way.") from None

    def cancel_sudden(self, event: str):
        with self.db:
            if not self.db.execute("DELETE FROM sudden WHERE event = ? AND read_day IS NULL", (event,)).rowcount:
                raise ValueError("It is too late to call that off.")

    def take_sudden(self, day: int, kinds: list) -> list:
        rows = [row for row in self.waiting_sudden() if row["event"] in kinds]
        with self.db:       # only what was not called off in the meantime
            return [r["event"] for r in rows if self.db.execute("UPDATE sudden SET read_day = ? WHERE id = ? AND read_day IS NULL", (day, r["id"])).rowcount]

    def waiting_sudden(self) -> list:
        return self._rows("SELECT id, posted, event FROM sudden WHERE read_day IS NULL ORDER BY id")

    # --- settings ---

    def set_paused(self, paused: bool):
        self._write("INSERT OR REPLACE INTO settings VALUES('paused', ?)", (str(int(paused)),))

    def is_paused(self) -> bool:
        row = self.db.execute("SELECT value FROM settings WHERE name = 'paused'").fetchone()
        return bool(row and row["value"] == "1")

    # --- reading, for the page ---

    def day(self, number: int | None = None) -> dict | None:
        rows = self._rows("SELECT * FROM days WHERE day = COALESCE(?, (SELECT MAX(day) FROM days))", (number,))
        return {**rows[0], "town": read_town(rows[0]["town"])} if rows else None

    def last_day(self) -> int:
        return self.db.execute("SELECT COALESCE(MAX(day), 0) FROM days").fetchone()[0]

    def finished_day(self) -> int:
        return self.db.execute("SELECT COALESCE(MAX(day), 0) FROM days WHERE done = 1").fetchone()[0]

    def events_of(self, day: int, after: int = 0) -> list:
        return [{**e, "data": json.loads(e["data"])} for e in
                self._rows("SELECT * FROM events WHERE day = ? AND id > ? ORDER BY id", (day, after))]

    def first_event(self, day: int) -> int:
        """Changes if the day was started again, so the page knows to redraw it."""
        return self.db.execute("SELECT COALESCE(MIN(id), 0) FROM events WHERE day = ?", (day,)).fetchone()[0]

    def highlights(self, limit: int = 40) -> list:
        return self._rows("SELECT day, kind, speaker, text FROM events WHERE kind IN (SELECT value FROM json_each(?)) "
                          "ORDER BY id DESC LIMIT ?", (json.dumps(BIG_NEWS), limit))

    def recap(self, since: int) -> dict:
        """What happened on the finished days after day `since`: the big news, the headlines and the worst fight."""
        last = self.finished_day()
        between = ("SELECT day, kind, text FROM events WHERE day > ? AND day <= ? "
                   "AND kind IN (SELECT value FROM json_each(?)) ORDER BY id")
        news = self._rows(between, (since, last, json.dumps(BIG_NEWS)))
        fights = self._rows(between, (since, last, json.dumps(FIGHTS)))[::-1]       # the latest of equals wins
        headlines = self._rows("SELECT day, headline FROM days WHERE done = 1 AND day > ? AND day <= ? ORDER BY day DESC LIMIT 10",
                               (since, last))
        return {"since": since, "last": last, "counts": {kind: sum(n["kind"] == kind for n in news) for kind in BIG_NEWS},
                "news": news[-RECAP_LINES:], "headlines": headlines,
                "fight": min(fights, key=lambda f: FIGHTS.index(f["kind"]), default=None)}

    def news_version(self) -> str:
        """Changes whenever the charts, headlines or big news on the page are out of date."""
        done = self.db.execute("SELECT MAX(day) FROM days WHERE done = 1").fetchone()[0]
        newest = self.db.execute("SELECT MAX(id) FROM events WHERE kind IN (SELECT value FROM json_each(?))",
                                 (json.dumps(BIG_NEWS),)).fetchone()[0]
        return f"{done}-{newest}"

    def headlines(self, limit: int = 30) -> list:
        return self._rows("SELECT day, season, headline FROM days WHERE done = 1 ORDER BY day DESC LIMIT ?", (limit,))

    def past_townsfolk(self, limit: int = 100, until: int | None = None) -> dict:
        """Who died or was banished, newest first, with their last few days. Names are never reused, so a name is one person."""
        saved = self.db.execute("SELECT town FROM state").fetchone()
        today = self.day()
        # the saved town knows everyone up to the last finished day; today's snapshot adds any since
        towns = [town for town in (saved and read_town(saved["town"]), today and today["town"]) if town]
        left = {name: (name, day, "banished", self._charge(name, day)) for town in towns for name, day in town.get("gone", ())}
        left |= {name: (name, day, "died", cause) for town in towns for name, _, day, cause in town["dead"]}
        newest = sorted((one for one in left.values() if until is None or one[1] <= until), key=lambda one: one[1])[::-1]
        jobs = {name: job for town in towns for name, job, _, _ in town["dead"]}
        return {"total": len(newest), "people": [self._past(*one, jobs.get(one[0])) for one in newest[:limit]]}

    def _charge(self, name, day) -> str:
        """What the town said when it banished them, such as "8 of 13 say Wren is guilty of theft"."""
        rows = self._rows("SELECT text, data FROM events WHERE day = ? AND kind = 'verdict' ORDER BY id DESC", (day,))
        return next((row["text"].split(". ")[0] for row in rows if (json.loads(row["data"]) or [""])[0] == name), "")

    def _past(self, name, day, fate, cause, job) -> dict:
        before = self.day(day - 1)
        person = next((p for p in before["town"]["people"] if p["name"] == name), {}) if before else {}
        rows = self._rows("SELECT day, data FROM events WHERE day BETWEEN ? AND ? AND kind = 'work' ORDER BY id",
                          (day - LAST_DAYS + 1, day))
        def told(report):
            text = DayReport(**report).text().removeprefix(f"{name} ")
            return text[:1].upper() + text[1:]
        last = [{"day": row["day"], "text": told(report)}
                for row in rows for report in json.loads(row["data"]) or [] if report["name"] == name]
        return {"name": name, "job": job or person.get("job", ""), "arrived": person.get("arrived", day), "day": day,
                "fate": fate, "cause": cause, "last_days": last}

    def history(self, points: int = 300) -> list:
        """Item and health totals for up to `points` complete days, evenly spread, always with the latest."""
        last = self.finished_day()
        step = last // points + 1
        rows = self._rows("SELECT day, town FROM days WHERE done = 1 AND (day % ? = 0 OR day = ?) ORDER BY day", (step, last))
        result = []
        for row in rows:
            town = read_town(row["town"])
            result.append({"day": row["day"], "store": town["store"],
                           "people": {p["name"]: {**p["items"], "health": p["health"]} for p in town["people"]}})
        return result

    def roster(self) -> list:
        """All residents ever known to this town: living, deceased, and banished."""
        saved_row = self.db.execute("SELECT town FROM state").fetchone()
        today_row = self.day()
        saved = read_town(saved_row["town"]) if saved_row else None
        latest = today_row["town"] if today_row else saved
        if not latest:
            return []
        people = {}
        for person in latest.get("people", ()):
            people[person["name"]] = {"name": person["name"], "job": person["job"], "status": "living",
                                      "arrived": person.get("arrived", 0), "ended": None}
        for town in (saved, latest):
            if not town:
                continue
            for name, job, died_day, cause in town.get("dead", ()):
                people[name] = {"name": name, "job": job, "status": "dead", "arrived": None,
                                "ended": died_day, "cause": cause}
            for name, gone_day in town.get("gone", ()):
                if name not in people:
                    people[name] = {"name": name, "job": "", "status": "banished", "arrived": None,
                                    "ended": gone_day}
        order = {"living": 0, "dead": 1, "banished": 2}
        return sorted(people.values(), key=lambda p: (order[p["status"]], p["name"]))

    def laws(self) -> dict:
        """Chronological governance timeline with durations, elections/recalls, and diffs vs prior laws."""
        last = self.last_day()
        rows = self._rows("SELECT id, day, at, kind, speaker, text, data FROM events "
                          "WHERE kind IN ('law', 'election', 'recall') ORDER BY id ASC")
        regimes, early = [], []         # early: an election held before there was any law
        for row in rows:
            data = json.loads(row["data"])
            if row["kind"] == "law" and isinstance(data, dict):
                prev = regimes[-1]["law"] if regimes else None
                if regimes:
                    regimes[-1]["end_day"] = row["day"]
                    regimes[-1]["duration"] = max(1, row["day"] - regimes[-1]["day"])
                regimes.append({
                    "id": row["id"],
                    "day": row["day"],
                    "end_day": None,
                    "duration": max(1, last - row["day"] + 1),
                    "active": False,
                    "law": data,
                    "summary": row["text"],
                    "changes": _diff_laws(prev, data),
                    "milestones": early,
                })
                early = []
            else:
                (regimes[-1]["milestones"] if regimes else early).append({"day": row["day"], "kind": row["kind"], "text": row["text"]})
        if regimes:
            regimes[-1]["active"] = True
        return {"current_day": last, "laws": list(reversed(regimes)), "before_any_law": early}

    def search(self, query: str = "", kind: str = "", speaker: str = "", scope: str = "all", limit: int = 120) -> dict:
        """Full-town search across all days and event types."""
        q = " ".join(query.split())
        kind = kind.strip()
        speaker = speaker.strip()
        scope = scope.strip().lower()
        limit = max(1, min(limit, 250))
        if not q and not kind and not speaker:
            return {"query": "", "total": 0, "matches": []}
        clauses, values = [], []
        if q:
            like = f"%{_escape_like(q)}%"
            clauses.append("(text LIKE ? ESCAPE '\\' OR speaker LIKE ? ESCAPE '\\')")
            values.extend([like, like])
        if kind:
            kind_groups = {
                "civic": ("pledge","alliance","project","built","fire","tax","appeal","culture"),
                "justice": ("accusation", "trial", "verdict", "theft", "truth"),
                "governance": ("law", "proposal", "election", "election_call", "rally", "ruling", "recall"),
                "trade": ("trade", "refusal", "deal", "merchant", "dice"),
                "abroad": ("guests", "guest_talk", "threat", "raid", "peace"),
            }
            if kind in kind_groups:
                placeholders = ",".join("?" for _ in kind_groups[kind])
                clauses.append(f"kind IN ({placeholders})")
                values.extend(kind_groups[kind])
            else:
                clauses.append("kind = ?")
                values.append(kind)
        if speaker:
            clauses.append("speaker = ?")
            values.append(speaker)
        if scope == "public":
            clauses.append("private = 0")
        elif scope == "private":
            clauses.append("private = 1")
        where = " WHERE " + " AND ".join(clauses)
        total = self.db.execute(f"SELECT COUNT(*) FROM events{where}", values).fetchone()[0]
        rows = self._rows(f"SELECT id, day, at, kind, speaker, text, data, private FROM events{where} "
                          "ORDER BY id DESC LIMIT ?", [*values, limit])
        matches = [{**r, "data": json.loads(r["data"])} for r in rows]
        return {"query": q, "total": total, "matches": matches}

    def _last_snapshot_of(self, name: str, before_day: int | None = None) -> dict | None:
        sql = "SELECT day, town FROM days" + (" WHERE day <= ?" if before_day is not None else "") + " ORDER BY day DESC"
        params = (before_day,) if before_day is not None else ()
        for row in self._rows(sql, params):
            town = read_town(row["town"])
            for person in town.get("people", ()):
                if person["name"] == name:
                    return {"day": row["day"], "person": person, "town": town}
        return None

    def _incident_followups(self, target, day):
        """Join private truth and public events solely for the local observer.

        Accusations and meals in the same period can have other explanations.
        Never write these joins back into the state used for model turns.
        """
        incidents = self._rows(
            "SELECT day,text,data FROM events WHERE speaker=? AND kind='truth' AND day<=? ORDER BY day",
            (target, day))
        if not incidents:
            return {}
        rows = self._rows("SELECT day,kind,text,data FROM events WHERE kind IN ('work','accusation','verdict') "
                          "AND day BETWEEN ? AND ? ORDER BY id", (incidents[0]["day"],day))
        by_day = {}
        for row in rows:
            by_day.setdefault(row["day"], []).append(row)
        result = {}
        for incident in incidents:
            info = json.loads(incident["data"])
            if not info or "victim" not in info:
                continue
            when = incident["day"]
            linked = [{"day":when, "outcome":incident["text"]}]
            for d in range(when, min(day, when+5)+1):
                for row in by_day.get(d, ()):
                    if row["kind"] == "work":
                        if d != when:
                            continue
                        for report in json.loads(row["data"]):
                            if report["name"] == info["victim"] or (info["victim"] == "Common store" and report["hunger_harm"]):
                                linked.append({"day":d, "outcome":DayReport(**report).text(), "inferred":True})
                    elif d > when and (json.loads(row["data"]) or [None])[0] == target:
                        linked.append({"day":d,"outcome":row["text"],"inferred":True})
            result[f"theft:{when}:{target}"] = linked
        return result

    def psychology(self, saved, target):
        s = (saved or {}).get("society", {})
        minds = s.get("minds", {})
        m = minds.get(target)
        if not m:
            row = self.db.execute("SELECT archive FROM lives WHERE name = ? AND archive IS NOT NULL ORDER BY day DESC LIMIT 1",
                                  (target,)).fetchone()
            if not row:
                return None
            m = unpack(row[0])
        timeline = [{"day":day, **unpack(sample)} for day, sample in self.db.execute(
            "SELECT day,sample FROM lives WHERE name=? ORDER BY day", (target,))]
        peers = {n:dict(mood=v["emotions"], faction=v["faction"], opinion=v["bonds"].get(target),
                        reputation=v["reputation"].get(target)) for n,v in minds.items() if not v.get("ended")}
        return dict(mind=m, timeline=timeline, peers=peers, lineage=saved.get("lineage", {}),
                    observer_links=self._incident_followups(target, saved["day"]),
                    community={k:v for k,v in s.items() if k not in NOT_IN_COMMUNITY},
                    facts=self._rows("SELECT day,speaker,text FROM events WHERE kind='truth' AND day<=? ORDER BY day DESC",
                                     (saved["day"],)))

    def biography(self, name: str) -> dict | None:
        """Full profile of any living, deceased, or banished resident across all days."""
        target = name.strip()
        if not target:
            return None
        saved_row = self.db.execute("SELECT town FROM state").fetchone()
        today_row = self.day()
        saved = read_town(saved_row["town"]) if saved_row else None
        latest = today_row["town"] if today_row else saved
        if not latest:
            return None

        status, ended_day, cause = "living", None, ""
        person = next((p for p in latest.get("people", ()) if p["name"] == target), None)
        story = ""
        if saved:
            saved_person = next((p for p in saved.get("people", ()) if p["name"] == target), None)
            if saved_person:
                story = saved_person.get("story", "")

        snapshot_town = latest
        snapshot_day = latest.get("day", self.last_day())
        if person is None:
            dead_entry = next((d for d in latest.get("dead", ()) if d[0] == target), None)
            if not dead_entry and saved:
                dead_entry = next((d for d in saved.get("dead", ()) if d[0] == target), None)
            gone_entry = next((g for g in latest.get("gone", ()) if g[0] == target), None)
            if not gone_entry and saved:
                gone_entry = next((g for g in saved.get("gone", ()) if g[0] == target), None)
            if dead_entry:
                status, ended_day, cause = "dead", dead_entry[2], dead_entry[3]
                found = self._last_snapshot_of(target, ended_day - 1) or self._last_snapshot_of(target)
                if found:
                    person, snapshot_town, snapshot_day = found["person"], found["town"], found["day"]
                else:
                    person = {"name": target, "job": dead_entry[1], "arrived": 0, "instructions": [],
                              "items": {}, "start_items": {}, "health": 0, "shelter": False,
                              "ties": {}, "notes": [], "partner": "", "thefts": 0}
            elif gone_entry:
                status, ended_day = "banished", gone_entry[1]
                found = self._last_snapshot_of(target, ended_day) or self._last_snapshot_of(target)
                if found:
                    person, snapshot_town, snapshot_day = found["person"], found["town"], found["day"]
                else:
                    person = {"name": target, "job": "", "arrived": 0, "instructions": [],
                              "items": {}, "start_items": {}, "health": 0, "shelter": False,
                              "ties": {}, "notes": [], "partner": "", "thefts": 0}
            else:
                return None

        diaries = self._rows("SELECT day, at, text FROM events WHERE speaker = ? AND kind = 'diary' ORDER BY day DESC, id DESC", (target,))
        edits = self._rows("SELECT day, at, text FROM events WHERE speaker = ? AND kind = 'agents_file' ORDER BY day ASC, id ASC", (target,))
        votes_raw = self._rows("SELECT day, at, text, data FROM events WHERE speaker = ? AND kind = 'vote' ORDER BY day DESC, id DESC", (target,))
        votes = [{**v, "data": json.loads(v["data"])} for v in votes_raw]

        counts = dict(self.db.execute(
            "SELECT kind, COUNT(*) FROM events WHERE speaker = ? GROUP BY kind", (target,)
        ).fetchall())
        laws_authored = self.db.execute(
            "SELECT COUNT(*) FROM events WHERE kind = 'law' AND json_extract(data, '$.author') = ?", (target,)
        ).fetchone()[0]

        name_re = re.compile(rf"\b{re.escape(target)}\b")
        milestone_kinds = ("proposal", "accusation", "defiance", "order", "serving", "truth", "whisper",
                           "feeling", "trade", "refusal", "dice", "arrival", "death", "home", "birth",
                           "trial", "verdict", "law", "election", "recall")
        placeholders = ",".join("?" for _ in milestone_kinds)
        like = f"%{_escape_like(target)}%"
        raw_moments = self._rows(
            f"SELECT id, day, at, kind, speaker, text, data, private FROM events "
            f"WHERE kind IN ({placeholders}) AND (speaker = ? OR text LIKE ? ESCAPE '\\') "
            "ORDER BY id DESC LIMIT 200",
            [*milestone_kinds, target, like],
        )
        moments = [{**m, "data": json.loads(m["data"])} for m in raw_moments
                   if m["speaker"] == target or name_re.search(m["text"])][:120]

        children = [c for c in snapshot_town.get("children", ()) if target in c.get("parents", ())]
        return {
            "name": target,
            "psychology": self.psychology(saved, target),
            "status": status,
            "ended_day": ended_day,
            "cause": cause,
            "snapshot_day": snapshot_day,
            "current_day": self.last_day(),
            "person": person,
            "story": story,
            "children": children,
            "law": snapshot_town.get("law", {}),
            "stats": {
                "speeches": counts.get("speech", 0),
                "proposals": counts.get("proposal", 0),
                "laws_passed": laws_authored,
                "votes": len(votes),
                "diaries": len(diaries),
                "edits": len(edits),
                "whispers": counts.get("whisper", 0),
                "accusations": counts.get("accusation", 0),
                "thefts": person.get("thefts", 0),
            },
            "diaries": diaries,
            "edits": edits,
            "votes": votes,
            "moments": moments,
        }
