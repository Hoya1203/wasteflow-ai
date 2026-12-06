from __future__ import annotations

from app.ledger import GENESIS, digest, payload, verify
from app.models import Ledger


def test_one_entry_per_line_plus_a_seal(banquet):
    assert len(banquet.ledger.entries) == 15
    assert banquet.ledger.entries[-1].kind == "plan.seal"
    assert banquet.ledger.entries[-1].item_id == "PLAN"


def test_chain_starts_at_genesis_and_links(banquet):
    entries = banquet.ledger.entries
    assert entries[0].prev_hash == GENESIS
    for prev, cur in zip(entries, entries[1:], strict=False):
        assert cur.prev_hash == prev.hash
    assert banquet.ledger.root == entries[-1].hash


def test_chain_verifies(banquet):
    assert verify(banquet.ledger) is True


def test_changing_a_kilogram_breaks_the_chain(banquet):
    tampered = banquet.ledger.model_copy(deep=True)
    tampered.entries[0].qty_kg = 99.0
    assert verify(tampered) is False


def test_changing_a_destination_breaks_the_chain(banquet):
    tampered = banquet.ledger.model_copy(deep=True)
    tampered.entries[4].destination = "COMPOST"
    assert verify(tampered) is False


def test_dropping_an_entry_breaks_the_chain(banquet):
    tampered = Ledger(entries=banquet.ledger.entries[:-1], root=banquet.ledger.root)
    assert verify(tampered) is False


def test_payload_is_human_readable_and_canonical():
    body = payload(3, "disposition", "chicken-curry", "DONATE", 9.2,
                   "gwangalli-community-kitchen", "2026-12-06T21:10:00+09:00")
    assert body == ("3|disposition|chicken-curry|DONATE|9.200|"
                    "gwangalli-community-kitchen|2026-12-06T21:10:00+09:00")


def test_digest_is_sha256_of_prev_pipe_body():
    body = "1|disposition|a|DONATE|1.000|r|t"
    assert digest(GENESIS, body) == __import__("hashlib").sha256(
        f"{GENESIS}|{body}".encode()).hexdigest()


def test_root_is_reproducible(engine):
    a = engine.plan("gwangalli-banquet")
    b = engine.plan("gwangalli-banquet")
    assert a.ledger.root == b.ledger.root
    assert len(a.ledger.root) == 64
