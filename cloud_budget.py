"""Per-process demo limits. Provider free-plan limits still apply across restarts."""
from collections import deque
from threading import Lock
from time import monotonic

_recent = {'groq': deque(), 'azure': deque()}
_lock = Lock()

def reserve(service, units=1):
    minute, day = {'groq': (8, 80), 'azure': (6, 14)}[service]
    with _lock:
        now = monotonic()
        calls = _recent[service]
        while calls and now - calls[0] >= 86400:
            calls.popleft()
        if len(calls)+units > day or sum(now-t < 60 for t in calls)+units > minute:
            raise OSError('Demo usage limit reached')
        calls.extend([now]*units)
