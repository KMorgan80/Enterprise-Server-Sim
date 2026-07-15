# api/database.py
"""
Connection pool for the FastAPI backend.

Uses a ThreadedConnectionPool so concurrent requests can each borrow a
connection without blocking each other.  The `Db` context manager handles
borrow/return and rolls back on any unhandled exception so a failing request
never leaves a transaction open.
"""
import os
import psycopg2
from psycopg2 import pool
from dotenv import load_dotenv

load_dotenv()

_pool: pool.ThreadedConnectionPool | None = None


def _get_pool() -> pool.ThreadedConnectionPool:
    """Lazy-initialise the connection pool (once per process)."""
    global _pool
    if _pool is None:
        _pool = pool.ThreadedConnectionPool(
            minconn=2,
            maxconn=10,
            dbname=os.getenv("POSTGRES_DB"),
            user=os.getenv("POSTGRES_USER"),
            password=os.getenv("POSTGRES_PASSWORD"),
            host=os.getenv("POSTGRES_HOST"),
            port=os.getenv("POSTGRES_PORT"),
        )
    return _pool


def get_conn():
    return _get_pool().getconn()


def put_conn(conn) -> None:
    _get_pool().putconn(conn)


class Db:
    """
    Context manager that borrows a connection from the pool for one request.

    Usage::

        with Db() as conn:
            with conn.cursor() as cur:
                cur.execute(...)
            conn.commit()   # explicit commit for writes
        # connection is returned to pool here
    """

    def __enter__(self):
        self.conn = get_conn()
        return self.conn

    def __exit__(self, exc_type, *_):
        if exc_type:
            self.conn.rollback()
        put_conn(self.conn)
