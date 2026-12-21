"""Drives orders through their lifecycle. Safe to run several workers at once."""
import logging
import threading
from collections.abc import Callable
from datetime import datetime, timezone

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import CommerceSettings
from app.services.orders import advance_due_orders

logger = logging.getLogger("twiggy.simulator")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def run_once(session_factory: Callable[[], Session], settings: CommerceSettings,
             now: datetime | None = None, batch_size: int = 100) -> int:
    """One tick: each due order advances at most one state."""
    with session_factory() as session:
        return advance_due_orders(session, now=now or utc_now(), settings=settings,
                                  limit=batch_size)


def run_forever(session_factory: Callable[[], Session], settings: CommerceSettings,
                stop: threading.Event | None = None) -> None:
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            advanced = run_once(session_factory, settings)
            if advanced:
                logger.info("Advanced %d order(s)", advanced)
        except SQLAlchemyError as exc:  # Keep running through a database restart.
            logger.error("Simulator tick failed: %s", type(exc).__name__)
        stop.wait(settings.order_simulator_poll_seconds)
