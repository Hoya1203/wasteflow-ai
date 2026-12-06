"""A hash-chained receipt log.

Each disposition is sealed with a SHA-256 hash over the previous hash and a
canonical, human-readable payload. Change any kilogram in any row and every
hash after it changes; that is what lets a kitchen hand an auditor a diversion
claim they can check without trusting the software that printed it.
"""

from __future__ import annotations

import hashlib

from .impact import q
from .models import Decision, Ledger, LedgerEntry

GENESIS = "0" * 64


def payload(seq: int, kind: str, item_id: str, destination: str, qty_kg: float,
            recipient_id: str, ts: str) -> str:
    return (f"{seq}|{kind}|{item_id}|{destination}|{q(qty_kg, 3):.3f}|"
            f"{recipient_id or '-'}|{ts}")


def digest(prev_hash: str, body: str) -> str:
    return hashlib.sha256(f"{prev_hash}|{body}".encode()).hexdigest()


def build(decisions: list[Decision], ts: str) -> Ledger:
    entries: list[LedgerEntry] = []
    prev = GENESIS
    for d in decisions:
        seq = len(entries) + 1
        body = payload(seq, "disposition", d.item_id, d.destination, d.qty_kg,
                       d.recipient_id or "", ts)
        h = digest(prev, body)
        entries.append(LedgerEntry(
            seq=seq, kind="disposition", item_id=d.item_id, destination=d.destination,
            qty_kg=q(d.qty_kg, 3), recipient_id=d.recipient_id or "", payload_hash=body,
            prev_hash=prev, hash=h, ts=ts,
        ))
        prev = h

    total = q(sum(d.qty_kg for d in decisions), 3)
    seq = len(entries) + 1
    body = payload(seq, "plan.seal", "PLAN", "SEAL", total, "", ts)
    h = digest(prev, body)
    entries.append(LedgerEntry(
        seq=seq, kind="plan.seal", item_id="PLAN", destination="SEAL", qty_kg=total,
        recipient_id="", payload_hash=body, prev_hash=prev, hash=h, ts=ts,
    ))
    return Ledger(entries=entries, root=h, verified=True)


def verify(ledger: Ledger) -> bool:
    prev = GENESIS
    for entry in ledger.entries:
        body = payload(entry.seq, entry.kind, entry.item_id, entry.destination,
                       entry.qty_kg, entry.recipient_id, entry.ts)
        if body != entry.payload_hash or entry.prev_hash != prev:
            return False
        if digest(prev, body) != entry.hash:
            return False
        prev = entry.hash
    return prev == ledger.root
