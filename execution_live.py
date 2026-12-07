"""Bounded telemetry from actual simulation events (not a replay)."""
from collections import deque
from threading import RLock
from time import monotonic

class Execution:
    def __init__(self):
        self.lock=RLock();self.events=deque(maxlen=240);self.sequence=0
        self.started=monotonic();self.total=0;self.completed=0;self.changes=0;self.calculated=0;self.current=None
    def emit(self,kind,**payload):
        with self.lock:
            self.sequence+=1
            if kind=='plan':self.total=payload['total']
            if kind=='operation_start':self.current=dict(payload)
            if kind=='operation_done':self.completed=payload['step']
            if kind=='cell':self.changes+=1
            if kind=='calculated':self.calculated+=1
            event={'seq':self.sequence,'kind':kind,'elapsed_ms':int((monotonic()-self.started)*1000),**payload}
            self.events.append(event)
    def snapshot(self):
        with self.lock:
            return {'total':self.total,'completed':self.completed,'changes':self.changes,'calculated':self.calculated,
                    'current':self.current,'sequence':self.sequence,'events':list(self.events),
                    'elapsed_ms':int((monotonic()-self.started)*1000)}
