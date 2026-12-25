"""A copy of the page for phones on your own network. Off unless the town is started with --phone.

Anyone on the same network can look, post announcements and set off sudden events. Everything else that could change the town is refused.
It is plain http, so use it only on a network you trust."""
import ipaddress
import socket
import threading
from urllib.parse import urlparse

from town.web import Handler, TownServer

MOST_CONNECTIONS = 32       # so a busy or hostile phone can never use up what the town itself needs
SECONDS_TO_ASK = 5
MOST_WAITING = 10           # announcements the town has not read yet


def is_home(address: str) -> bool:
    try:
        return ipaddress.IPv4Address(address).is_private
    except ValueError:
        return False


def home_address() -> str:
    """This computer's address on the local network, or nothing if it has none. Sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            address = probe.getsockname()[0]
        except OSError:
            return ""
    return address if is_home(address) else ""


class PhoneHandler(Handler):
    timeout = SECONDS_TO_ASK

    def _is_from_here(self) -> bool:
        """The page must be opened by its number. A website that points its own name at this computer is refused."""
        host, _, port = self.headers.get("Host", "").partition(":")
        origin = self.headers.get("Origin")
        return (is_home(host) and port == str(self.server.server_address[1]) and
                (origin is None or origin == f"http://{host}:{port}"))

    def do_GET(self):
        if urlparse(self.path).path == "/classic":       # it has buttons that a phone may not use
            return self._refuse(404, "There is nothing here.")
        return super().do_GET()

    def _act(self, record, body):
        path = urlparse(self.path).path
        if path not in ("/api/announce", "/api/sudden"):
            return self._refuse(403, "From a phone you can only look, post announcements and set off events.")
        if path == "/api/announce" and len(record.waiting_notices()) >= MOST_WAITING:
            return self._refuse(429, "Too many announcements are waiting. Try again after the town has read them.")
        return super()._act(record, body)

    def _live(self, record, query):
        return {**super()._live(record, query), "view_only": True, "phone": None}


class PhoneServer(TownServer):
    def __init__(self, port, loop, open_record, address=""):
        self.slots = threading.BoundedSemaphore(MOST_CONNECTIONS)
        super().__init__(port, loop, open_record, address, PhoneHandler)

    def verify_request(self, request, client_address):
        return is_home(client_address[0])

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def link(self) -> str:
        address = home_address()
        return f"http://{address}:{self.server_address[1]}" if address else ""
