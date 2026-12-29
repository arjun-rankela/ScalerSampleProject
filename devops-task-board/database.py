
import os
import time
import logging

import psycopg
from psycopg.rows import dict_row

logger = logging.getLogger("devops-task-board")


def get_connection():
    return psycopg.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=os.environ.get("DB_NAME", "taskboard"),
        user=os.environ.get("DB_USER", "taskadmin"),
        password=os.environ["DB_PASSWORD"],
        sslmode=os.environ.get("DB_SSLMODE", "require"),
        connect_timeout=5,
        row_factory=dict_row
    )


def init_db():
    for attempt in range(1, 11):
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT pg_advisory_xact_lock(10001)"
                    )

                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS tasks (
                            id INTEGER GENERATED ALWAYS AS IDENTITY
                                PRIMARY KEY,
                            title VARCHAR(120) NOT NULL,
                            done BOOLEAN NOT NULL DEFAULT FALSE
                        )
                    """)

            logger.info("Database initialized successfully")
            return

        except psycopg.OperationalError:
            logger.warning(
                "Database connection failed. Attempt %s/10",
                attempt
            )

            if attempt == 10:
                raise

            time.sleep(5)


def check_db():
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")

        return True

    except (psycopg.Error, KeyError, ValueError):
        return False


def get_tasks():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, title, done
                FROM tasks
                ORDER BY id
            """)

            return cur.fetchall()


def create_task(title):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO tasks (title)
                VALUES (%s)
                RETURNING id, title, done
            """, (title,))

            return cur.fetchone()


def update_task(task_id, done):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE tasks
                SET done = %s
                WHERE id = %s
                RETURNING id, title, done
            """, (done, task_id))

            return cur.fetchone()


def delete_task(task_id):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                DELETE FROM tasks
                WHERE id = %s
                RETURNING id
            """, (task_id,))

            return cur.fetchone() is not None
