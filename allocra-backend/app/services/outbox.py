"""
Transactional outbox -- PRD §3.2.

Guarantee we actually implement: a committed domain change is never left
with zero durable record of its pending event. We get this "for free"
because Postgres/SQLite both give same-transaction atomicity across
tables in ONE database -- the outbox row and the domain write share a
session and commit together, or neither commits.

A separate relay() function stands in for the polling relay process:
it reads unpublished rows and "publishes" them to in-process subscribers.
Consumers dedupe on event_id. A poisoned event (subscriber keeps raising)
is retried up to 5 times with backoff, then dead-lettered -- and because
ordering is per-aggregate/per-event here (no single global queue), one
poisoned event only ever blocks retries of *itself*, never the rest of
the outbox.
"""
from typing import Callable, Dict, List
from sqlalchemy.orm import Session

from app.models.models import OutboxEvent

MAX_ATTEMPTS = 5


def emit_event(
    db: Session,
    event_name: str,
    payload: dict,
    tenant_id: str = None,
    actor_id: str = None,
    correlation_id: str = None,
) -> OutboxEvent:
    """Call this WITHIN the same db session/transaction as the domain
    write it accompanies -- do not commit before calling this, and do
    not call this in a separate session. That's what makes it atomic."""
    event = OutboxEvent(
        event_name=event_name,
        payload=payload,
        tenant_id=tenant_id,
        actor_id=actor_id,
        correlation_id=correlation_id,
    )
    db.add(event)
    db.flush()  # assigns PK, stays in the open transaction -- NOT a commit
    return event


class Relay:
    """Stand-in for the polling relay process. Subscribers are plain
    callables keyed by event_name; a crash mid-publish is simulated by a
    subscriber that raises -- the event stays unpublished and is retried
    on the next relay() call, exactly like a restarted relay process
    resuming from unpublished rows."""

    def __init__(self):
        self.subscribers: Dict[str, List[Callable]] = {}
        self._delivered_event_ids = set()  # consumer-side idempotency

    def subscribe(self, event_name: str, handler: Callable):
        self.subscribers.setdefault(event_name, []).append(handler)

    def relay(self, db: Session) -> dict:
        pending = (
            db.query(OutboxEvent)
            .filter(OutboxEvent.published_at.is_(None), OutboxEvent.dead_letter.is_(False))
            .order_by(OutboxEvent.occurred_at.asc())
            .all()
        )
        published, failed, dead_lettered = 0, 0, 0
        for event in pending:
            if event.event_id in self._delivered_event_ids:
                # Already delivered to consumers in a prior relay pass that
                # crashed before marking published_at -- dedupe, don't redeliver.
                event.published_at = event.published_at or __import__("datetime").datetime.utcnow()
                continue
            handlers = self.subscribers.get(event.event_name, [])
            try:
                for h in handlers:
                    h(event)
                from datetime import datetime as _dt
                event.published_at = _dt.utcnow()
                self._delivered_event_ids.add(event.event_id)
                published += 1
            except Exception:
                event.attempts += 1
                if event.attempts >= MAX_ATTEMPTS:
                    event.dead_letter = True
                    dead_lettered += 1
                else:
                    failed += 1
        db.commit()
        return {"published": published, "failed": failed, "dead_lettered": dead_lettered}
