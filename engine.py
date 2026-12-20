#!/usr/bin/env python3
"""Quote follow-up engine: chase a quote until the customer answers, then stop.

Rules only. No model, no key, no network. The engine decides what to send and when;
something else does the sending. Every send carries an idempotency key so a retry or a
restart cannot send the same step twice, and an approval or a decline stops the chase
before the next step is even considered.

The two failures this is built to make impossible, both seen in the wild:
  1. the double send, where a retry or a restart repeats yesterday's message
  2. the chase that continues after the customer already said yes
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone

STEPS = [
    # (name, delay from quote creation, channel)
    ("nudge_sms", timedelta(days=1), "sms"),
    ("followup_email", timedelta(days=3), "email"),
    ("call_task", timedelta(days=7), "task"),
]
CLOSED = {"approved", "declined", "expired"}


@dataclass
class Quote:
    quote_id: str
    amount: float
    created_at: datetime
    status: str = "open"            # open | approved | declined | expired
    sent: dict = field(default_factory=dict)   # step name -> ISO timestamp

    def key(self, step: str) -> str:
        return f"{self.quote_id}:{step}"


class Engine:
    def __init__(self, threshold: float = 1500.0, steps=STEPS):
        self.threshold = threshold
        self.steps = steps
        self.quotes: dict[str, Quote] = {}
        self.log: list[dict] = []

    # ---- state ----
    def add(self, quote_id: str, amount: float, created_at: datetime) -> Quote:
        q = Quote(quote_id, amount, created_at)
        self.quotes[quote_id] = q
        return q

    def set_status(self, quote_id: str, status: str) -> None:
        if status not in {"open", "approved", "declined", "expired"}:
            raise ValueError(f"unknown status {status}")
        self.quotes[quote_id].status = status

    def save(self, path: str) -> None:
        with open(path, "w") as f:
            json.dump({
                "threshold": self.threshold,
                "quotes": [asdict(q) | {"created_at": q.created_at.isoformat()} for q in self.quotes.values()],
                "log": self.log,
            }, f, indent=1, default=str)

    @classmethod
    def load(cls, path: str) -> "Engine":
        with open(path) as f:
            d = json.load(f)
        e = cls(threshold=d["threshold"])
        for q in d["quotes"]:
            e.quotes[q["quote_id"]] = Quote(
                q["quote_id"], q["amount"], datetime.fromisoformat(q["created_at"]),
                q["status"], q.get("sent", {}),
            )
        e.log = d.get("log", [])
        return e

    # ---- the decision ----
    def due(self, now: datetime) -> list[dict]:
        """What to send at `now`. Pure: it does not record anything."""
        out = []
        for q in self.quotes.values():
            if q.status in CLOSED or q.amount < self.threshold:
                continue
            for name, delay, channel in self.steps:
                if name in q.sent:
                    continue
                if now >= q.created_at + delay:
                    out.append({"quote_id": q.quote_id, "step": name, "channel": channel,
                                "key": q.key(name), "amount": q.amount})
                    break   # one step at a time, in order
        return out

    def tick(self, now: datetime) -> list[dict]:
        """Decide and record. Safe to call repeatedly: a recorded step never repeats."""
        actions = []
        for a in self.due(now):
            q = self.quotes[a["quote_id"]]
            if q.status in CLOSED or a["step"] in q.sent:
                continue          # re-check after any change during this tick
            if any(x["key"] == a["key"] for x in self.log):
                continue          # idempotency guard across restarts
            q.sent[a["step"]] = now.isoformat()
            a["sent_at"] = now.isoformat()
            self.log.append(a)
            actions.append(a)
        return actions

    # ---- what the operator sees ----
    def state(self) -> list[dict]:
        rows = []
        for q in self.quotes.values():
            nxt = None
            if q.status == "open" and q.amount >= self.threshold:
                for name, delay, _ in self.steps:
                    if name not in q.sent:
                        nxt = {"step": name, "due": (q.created_at + delay).isoformat()}
                        break
            rows.append({"quote_id": q.quote_id, "amount": q.amount, "status": q.status,
                         "sent": sorted(q.sent), "next": nxt})
        return rows
