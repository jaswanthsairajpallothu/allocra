"""
Proves the atomicity guarantee (§3.2), not just that emit_event runs:
a domain write and its outbox row commit together or not at all, and
the relay is idempotent + dead-letters poison events without blocking
unrelated ones.
"""
import pytest

from app.models.models import OutboxEvent, User
from app.services.outbox import emit_event, Relay


def test_outbox_row_rolls_back_with_domain_write_on_failure(db_session):
    db_session.add(User(id="u1", email="a@a.com", name="A"))
    emit_event(db_session, "user.signed_up", {"user_id": "u1"}, actor_id="u1")
    # Simulate a failure AFTER both writes are staged but BEFORE commit --
    # rollback must remove both, proving they share one transaction.
    db_session.rollback()

    assert db_session.query(User).count() == 0
    assert db_session.query(OutboxEvent).count() == 0


def test_outbox_row_persists_alongside_domain_write_on_commit(db_session):
    db_session.add(User(id="u1", email="a@a.com", name="A"))
    emit_event(db_session, "user.signed_up", {"user_id": "u1"}, actor_id="u1")
    db_session.commit()

    assert db_session.query(User).count() == 1
    assert db_session.query(OutboxEvent).count() == 1
    assert db_session.query(OutboxEvent).first().published_at is None  # not yet relayed


def test_relay_publishes_and_dedupes_on_event_id(db_session):
    db_session.add(User(id="u1", email="a@a.com", name="A"))
    emit_event(db_session, "user.signed_up", {"user_id": "u1"}, actor_id="u1")
    db_session.commit()

    calls = []
    relay = Relay()
    relay.subscribe("user.signed_up", lambda e: calls.append(e.event_id))

    stats = relay.relay(db_session)
    assert stats["published"] == 1
    assert len(calls) == 1

    # Second relay pass over the same (now-published) row must not redeliver.
    stats2 = relay.relay(db_session)
    assert stats2["published"] == 0
    assert len(calls) == 1


def test_poisoned_event_dead_letters_after_max_attempts_without_blocking_others(db_session):
    db_session.add(User(id="u1", email="a@a.com", name="A"))
    db_session.add(User(id="u2", email="b@b.com", name="B"))
    emit_event(db_session, "poison.event", {}, actor_id="u1")
    emit_event(db_session, "healthy.event", {}, actor_id="u2")
    db_session.commit()

    relay = Relay()
    relay.subscribe("poison.event", lambda e: (_ for _ in ()).throw(RuntimeError("boom")))
    healthy_calls = []
    relay.subscribe("healthy.event", lambda e: healthy_calls.append(e.event_id))

    for _ in range(6):  # exceed MAX_ATTEMPTS
        relay.relay(db_session)

    poison_row = db_session.query(OutboxEvent).filter_by(event_name="poison.event").first()
    healthy_row = db_session.query(OutboxEvent).filter_by(event_name="healthy.event").first()

    assert poison_row.dead_letter is True
    assert healthy_row.published_at is not None  # unaffected by the poisoned sibling
    assert len(healthy_calls) == 1
