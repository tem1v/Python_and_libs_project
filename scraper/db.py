"""DB connection helpers for background scraping/scheduling."""
from django.db import close_old_connections, connections


def close_idle_connections() -> None:
    """Close stale connections, but never inside an active transaction.

    Django's close_old_connections() marks the connection as unusable even when
    called inside atomic() (e.g. pytest-django tests or ATOMIC_REQUESTS),
    which breaks all subsequent queries in that block.
    """
    if any(conn.in_atomic_block for conn in connections.all()):
        return
    close_old_connections()
