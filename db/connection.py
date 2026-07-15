# db/connection.py
"""
Thin wrappers around psycopg2 for the simulator's DB access pattern.

All writes go through execute_query / execute_many / execute_returning so that
commit/rollback is always handled in one place.  Never call conn.commit() or
conn.rollback() directly in generator or analytics code.
"""
import psycopg2
import time
import logging
from config import DB_CONFIG

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def get_connection(retries=5, delay=5):
    """
    Returns a live psycopg2 connection, retrying on OperationalError.

    The retry loop exists purely for Docker startup: the simulator container
    can reach this code before TimescaleDB has finished initialising.
    Raises the last OperationalError if every attempt fails.
    """
    for attempt in range(retries):
        try:
            conn = psycopg2.connect(**DB_CONFIG)
            logger.info("Database connection established.")
            return conn
        except psycopg2.OperationalError as e:
            logger.warning(f"Connection attempt {attempt + 1}/{retries} failed: {e}")
            if attempt < retries - 1:           # still have attempts left
                logger.info(f"Retrying in {delay} seconds...")
                time.sleep(delay)
            else:
                logger.error("All connection attempts failed.")
                raise


def execute_query(conn, query, params=None):
    """
    Executes a single DML statement and commits.

    Always pass user-controlled values through `params` — never interpolate
    them into the query string.  Rolls back and re-raises on any error.
    """
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, params)
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Query failed, rolling back: {e}")
        raise


def execute_returning(conn, query, params=None):
    """
    Executes an INSERT … RETURNING query and returns the first column of the
    first result row (typically a generated serial ID).

    Used by sessions.py to get the new session ID back in one round-trip.
    """
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, params)
            result = cursor.fetchone()
        conn.commit()
        return result[0] if result else None
    except Exception as e:
        conn.rollback()
        logger.error(f"Query failed, rolling back: {e}")
        raise


def execute_many(conn, query, params_list):
    """
    Bulk-inserts a list of row tuples using executemany.

    All rows are sent in a single transaction; if any row fails the entire
    batch is rolled back.
    """
    try:
        with conn.cursor() as cursor:
            cursor.executemany(query, params_list)
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Batch insert failed, rolling back: {e}")
        raise
