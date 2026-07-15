# entrypoint.py
"""
Container entrypoint: seed → analytics thread → simulator main loop.

Execution order matters:
  1. seed()    — idempotent; skips tables that already have rows so re-starts
                 are safe.  Must complete before the simulator starts so the
                 entity pools (servers, users, developers) exist.
  2. analytics — started as a daemon thread so it dies automatically when
                 main() exits.  Uses its own DB connection because psycopg2
                 connections are not thread-safe.
  3. main()    — runs the tick loop in the foreground; blocks until
                 KeyboardInterrupt or container shutdown.
"""
import threading

from db.connection import get_connection
from seed.seed import run as seed
from main import main
from analytics.engine import run as run_analytics


def _start_analytics() -> None:
    """Target for the analytics daemon thread."""
    conn = get_connection()
    run_analytics(conn)


seed()

analytics_thread = threading.Thread(target=_start_analytics, daemon=True, name="analytics")
analytics_thread.start()

main()
