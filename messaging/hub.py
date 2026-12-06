"""Delivers cheers to connected browsers. In memory only: nothing is written to disk or logged.

A cheer for someone who isn't connected waits in memory until they next connect, is
delivered once, and is then dropped. A server restart drops waiting cheers.
"""
import asyncio
import threading
from collections import defaultdict

MAX_WAITING_PER_USER = 20

_lock = threading.Lock()
_listeners: dict[int, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = defaultdict(list)
_waiting: dict[int, list[dict]] = defaultdict(list)


def connect(user_id: int) -> asyncio.Queue:
    """Call from the SSE endpoint (inside the event loop). Hands over any waiting cheers."""
    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    with _lock:
        _listeners[user_id].append((loop, queue))
        for cheer in _waiting.pop(user_id, []):
            queue.put_nowait(cheer)
    return queue


def disconnect(user_id: int, queue: asyncio.Queue) -> None:
    with _lock:
        _listeners[user_id] = [(lp, q) for lp, q in _listeners[user_id] if q is not queue]
        if not _listeners[user_id]:
            del _listeners[user_id]


def deliver(user_id: int, cheer: dict) -> bool:
    """Send to every open tab of the user. Returns True if delivered now, False if it waits."""
    with _lock:
        targets = list(_listeners.get(user_id, []))
        if not targets:
            waiting = _waiting[user_id]
            waiting.append(cheer)
            del waiting[:-MAX_WAITING_PER_USER]
            return False
    for loop, queue in targets:
        loop.call_soon_threadsafe(queue.put_nowait, cheer)
    return True


def clear_all() -> None:
    """Tests only."""
    with _lock:
        _listeners.clear()
        _waiting.clear()
