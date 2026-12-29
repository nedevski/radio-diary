"""Who a request comes from, and how often they may do something."""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address, ip_network

type Network = IPv4Network | IPv6Network

# Where a reverse proxy can be: this computer, Docker's networks or the home network.
PROXIES: tuple[Network, ...] = tuple(
    ip_network(network)
    for network in (
        "127.0.0.0/8",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::1/128",
        "fc00::/7",
    )
)

MAX_ENTRIES = 10_000


def parse_address(text: str) -> IPv4Address | IPv6Address | None:
    try:
        address = ip_address(text.strip())
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def may_be_proxy(address: IPv4Address | IPv6Address) -> bool:
    return any(address in network for network in PROXIES)


def visitor(peer: str, forwarded_for: str) -> str:
    """The address a request comes from. An IPv6 network counts as one visitor.

    Each proxy adds the address it was called from to the end of X-Forwarded-For. Anything
    before the first address on the internet could be made up by the visitor.
    """
    address = parse_address(peer)
    if address is None:
        return peer
    for hop in reversed(forwarded_for.split(",")):
        if not may_be_proxy(address) or (earlier := parse_address(hop)) is None:
            break
        address = earlier
    if isinstance(address, IPv6Address):
        return str(ip_network((address, 64), strict=False))
    return str(address)


class Limiter:
    """Allows a number of actions per visitor in a period. Only used on the event loop."""

    def __init__(self, allowed: int, seconds: int):
        self.allowed = allowed
        self.seconds = seconds
        self._counts: dict[str, tuple[int, float]] = {}  # visitor: (count, end of the period)

    def allow(self, who: str) -> bool:
        """Count an action, and tell whether it is still allowed."""
        now = time.monotonic()
        count, ends = self._counts.get(who, (0, 0.0))
        if ends <= now:
            self._make_room(now)
            count, ends = 0, now + self.seconds
        self._counts[who] = (count + 1, ends)
        return count < self.allowed

    def _make_room(self, now: float) -> None:
        if len(self._counts) < MAX_ENTRIES:
            return
        self._counts = {who: entry for who, entry in self._counts.items() if entry[1] > now}
        while len(self._counts) >= MAX_ENTRIES:
            del self._counts[next(iter(self._counts))]


class LoginLock:
    """Stops all logins for a while after a number of wrong ones in a row, whoever sent them."""

    def __init__(self, allowed: int, seconds: int):
        self.allowed = allowed
        self.seconds = seconds
        self._wrong = 0
        self._ends = 0.0

    def is_locked(self) -> bool:
        return self._ends > time.monotonic()

    def wrong(self) -> bool:
        """Count a wrong login, and tell whether it started a lock."""
        self._wrong += 1
        if self._wrong < self.allowed:
            return False
        self._wrong = 0
        self._ends = time.monotonic() + self.seconds
        return True

    def right(self) -> None:
        self._wrong = 0


class Turns:
    """Requests with the same name wait for each other. Only used on the event loop."""

    def __init__(self) -> None:
        self._locks: dict[str, tuple[asyncio.Lock, int]] = {}  # name: (lock, requests)

    @asynccontextmanager
    async def take(self, name: str) -> AsyncIterator[None]:
        lock, requests = self._locks.get(name) or (asyncio.Lock(), 0)
        self._locks[name] = (lock, requests + 1)
        try:
            async with lock:
                yield
        finally:
            _, requests = self._locks.pop(name)
            if requests > 1:
                self._locks[name] = (lock, requests - 1)
