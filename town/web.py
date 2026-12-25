"""The page and its small API. Answers only to this computer."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from town import sudden

PAGE = Path(__file__).parent.parent / "page"
FILES = {"/": ("desk.html", "text/html"), "/classic": ("index.html","text/html"),
         "/desk.css": ("desk.css","text/css"),"/desk.js": ("desk.js","text/javascript"),
         "/art.js": ("art.js","text/javascript"), "/style.css": ("style.css", "text/css"), "/app.js": ("app.js", "text/javascript"),
         "/chart.js": ("chart.js", "text/javascript"), "/graph.js": ("graph.js", "text/javascript"),
         "/mind.js": ("mind.js", "text/javascript"),
         "/favicon.svg": ("favicon.svg", "image/svg+xml")}
MAX_BODY = 10_000
SAFETY = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                               "font-src https://fonts.gstatic.com; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store",
}


def _number(query: dict, name: str) -> int | None:
    text = query.get(name, [""])[0]
    return int(text) if text.isascii() and text.isdigit() and len(text) < 12 else None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, *_):
        """Keep the terminal quiet; the page asks for news every second."""

    def _send(self, code: int, body: bytes, kind: str):
        self.send_response(code)
        for name, value in {**SAFETY, "Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(body))}.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code=200):
        self._send(code, json.dumps(data).encode(), "application/json")

    def _refuse(self, code, message):
        self.close_connection = True
        self._json({"error": message}, code)

    def _is_from_here(self) -> bool:
        """Blocks other websites from reading or steering the town through your browser."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or origin in {f"http://{h}" for h in hosts})

    def do_GET(self):
        if not self._is_from_here():
            return self._refuse(403, "Open this page from this computer.")
        url = urlparse(self.path)
        if url.path in FILES:
            name, kind = FILES[url.path]
            return self._send(200, (PAGE / name).read_bytes(), kind)
        read = {"/api/view":self._view, "/api/live": self._live, "/api/day": self._day, "/api/progress": self._progress,
                "/api/recap": self._recap, "/api/laws": self._laws, "/api/search": self._search,
                "/api/person": self._person}.get(url.path)
        if read is None:
            return self._refuse(404, "There is nothing here.")
        record = self.server.open_record()
        try:
            result = read(record, parse_qs(url.query, keep_blank_values=True))
        finally:
            record.close()
        return self._json(result) if result is not None else self._refuse(404, "Not found.")

    def _view(self,record,query):
        from town.observer import read
        return read(record,query)

    def _live(self, record, _):
        return {"status": self.server.loop.status, "paused": record.is_paused(), "last_day": record.last_day(), "finished_day": record.finished_day(),
                "file": record.path.name,
                "monitor":self.server.loop.diagnostics(),
                "view_only": False, "phone": self.server.phone.link() if self.server.phone else None,
                "bytes":sum(p.stat().st_size for p in (record.path, Path(str(record.path)+"-wal")) if p.exists()),
                "model": self.server.loop.model_label,
                "backup": self.server.loop.backup,
                "news_version": record.news_version(),
                "waiting": record.waiting_notices(),
                "sudden": {"buttons": sudden.buttons(), "waiting": [row["event"] for row in record.waiting_sudden()]}}

    def _day(self, record, query):
        day = record.day(_number(query, "day"))
        return day and {**day, "first_event": record.first_event(day["day"]),
                        "events": record.events_of(day["day"], _number(query, "after") or 0)}

    def _progress(self, record, _):
        return {"history": record.history(), "highlights": record.highlights(), "headlines": record.headlines(),
                "past": record.past_townsfolk(), "laws": record.laws(), "roster": record.roster()}

    def _recap(self, record, query):
        return record.recap(_number(query, "since") or 0)

    def _laws(self, record, _):
        return record.laws()

    def _search(self, record, query):
        text = query.get("q", [""])[0][:200]
        kind = query.get("kind", [""])[0][:40]
        speaker = query.get("speaker", [""])[0][:80]
        scope = query.get("scope", ["all"])[0][:20]
        limit = _number(query, "limit") or 120
        return record.search(text, kind=kind, speaker=speaker, scope=scope, limit=limit)

    def _person(self, record, query):
        name = query.get("name", [""])[0][:80]
        return record.biography(name)

    def _reject_post(self, code, message, size):
        # Closing a socket with unread input can reset the response on Windows.
        # Send the error first and discard at most a small, bounded request.
        self._refuse(code, message)
        if 0 < size <= 4 * MAX_BODY:
            self.connection.settimeout(0.5)
            try:
                self.rfile.read(size)
            except OSError:
                pass

    def do_POST(self):
        length = self.headers.get("Content-Length", "")
        size = int(length) if length.isascii() and length.isdigit() and len(length) <= 10 else -1
        if not self._is_from_here():
            return self._reject_post(403, "Only this page can do that.", size)
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._reject_post(415, "Send JSON.", size)
        if not 0 <= size <= MAX_BODY:
            return self._reject_post(413, "That is too long.", size)
        try:
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Send a JSON object.")
            record = self.server.open_record()
            try:
                return self._act(record, body)
            finally:
                record.close()
        except ValueError as error:
            return self._refuse(400, str(error))

    def _act(self, record, body):
        path = urlparse(self.path).path
        if path == "/api/announce" and isinstance(body.get("text"), str):
            record.post_notice(body["text"])
        elif path == "/api/sudden" and isinstance(body.get("event"), str):
            (record.cancel_sudden if body.get("cancel") is True else record.post_sudden)(body["event"])
        elif path == "/api/pause" and isinstance(body.get("paused"), bool):
            self.server.loop.control(record, {"mode":"pause" if body["paused"] else "resume"})
        elif path == "/api/control":
            self.server.loop.control(record,body)
        else:
            return self._refuse(404, "There is no such action.")
        return self._json({"ok": True})


class TownServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, loop, open_record, address="127.0.0.1", handler=Handler):
        super().__init__((address, port), handler)
        self.loop, self.open_record = loop, open_record
        self.phone = None       # the PhoneServer, if there is one
