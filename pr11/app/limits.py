import math
import os
import threading
from collections import defaultdict,deque
from time import monotonic

class RateLimited(Exception):
    def __init__(self,retry_after):
        super().__init__("Ліміт створення чернеток вичерпано.")
        self.retry_after=retry_after

_lock=threading.Lock()
_windows=defaultdict(deque)

def settings():
    return {"per_minute":max(1,int(os.getenv("RATE_LIMIT_PER_MINUTE","10")))}

def acquire(client):
    if not isinstance(client,str) or not client or len(client)>100: raise ValueError("Некоректний клієнт.")
    now=monotonic()
    with _lock:
        for key in list(_windows):
            bucket=_windows[key]
            while bucket and now-bucket[0]>=60: bucket.popleft()
            if not bucket: del _windows[key]
        bucket=_windows[client]
        if len(bucket)>=settings()["per_minute"]:
            raise RateLimited(max(1,math.ceil(60-(now-bucket[0]))))
        bucket.append(now)
