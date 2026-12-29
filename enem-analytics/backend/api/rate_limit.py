"""Limitador de taxa por processo com janela móvel."""

from collections import OrderedDict, deque
import threading
import time

from fastapi import Request


def client_ip(request: Request) -> str:
    if request.client is None:
        return "unknown"
    return request.client.host or "unknown"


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
