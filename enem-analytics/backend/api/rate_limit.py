"""Limitador de taxa por processo com janela móvel."""

from collections import OrderedDict, deque
import ipaddress
import os
import threading
import time

from fastapi import Request

_DEFAULT_TRUSTED_PROXY_CIDRS = (
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "fc00::/7",
)


def _trusted_proxy_networks() -> tuple:
    raw = os.getenv("TRUSTED_PROXY_CIDRS")
    if raw is None or not raw.strip():
        entries = _DEFAULT_TRUSTED_PROXY_CIDRS
    else:
        value = raw.strip()
        if value.lower() == "none":
            return ()
        entries = tuple(part.strip() for part in value.split(",") if part.strip())

    networks = []
    for entry in entries:
        try:
            networks.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            continue
    return tuple(networks)


def _is_trusted_proxy(address, networks: tuple) -> bool:
    return any(
        address.version == network.version and address in network
        for network in networks
    )


def client_ip(request: Request) -> str:
    if request.client is None:
        return "unknown"

    peer = (request.client.host or "").strip()
    if not peer:
        return "unknown"

    try:
        peer_addr = ipaddress.ip_address(peer)
    except ValueError:
        return peer

    networks = _trusted_proxy_networks()
    if not _is_trusted_proxy(peer_addr, networks):
        return str(peer_addr)

    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded.strip():
        return str(peer_addr)

    for item in reversed(forwarded.split(",")):
        candidate = item.strip()
        if not candidate:
            return str(peer_addr)
        try:
            hop_addr = ipaddress.ip_address(candidate)
        except ValueError:
            return str(peer_addr)
        if _is_trusted_proxy(hop_addr, networks):
            continue
        return str(hop_addr)

    return str(peer_addr)


class SlidingWindowLimiter:
    def __init__(
        self,
        *,
        limit: int,
        window_seconds: float,
        max_clients: int = 4096,
        clock=time.monotonic,
    ):
        self._limit = limit
        self._window_seconds = window_seconds
        self._max_clients = max_clients
        self._clock = clock
        self._entries: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def _prune_expired(self, now: float) -> None:
        while self._entries:
            client, timestamps = next(iter(self._entries.items()))
            if now - timestamps[-1] < self._window_seconds:
                break
            self._entries.pop(client, None)

    def is_limited(self, client: str) -> bool:
        with self._lock:
            now = self._clock()
            self._prune_expired(now)

            timestamps = self._entries.get(client)
            if timestamps is None:
                if len(self._entries) >= self._max_clients:
                    return True
                timestamps = deque()
                self._entries[client] = timestamps
            else:
                while timestamps and now - timestamps[0] >= self._window_seconds:
                    timestamps.popleft()

            if len(timestamps) >= self._limit:
                return True

            timestamps.append(now)
            self._entries.move_to_end(client)
            return False

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
