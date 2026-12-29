
import json
import logging
import os
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import database


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    stream=sys.stdout
)

logger = logging.getLogger("devops-task-board")

ROOT = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        logger.info("%s %s", self.address_string(), fmt % args)

    def send_bytes(
        self,
        code,
        body,
        content_type="application/json; charset=utf-8"
    ):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def respond(self, code, obj):
        self.send_bytes(code, json.dumps(obj).encode("utf-8"))

    def read_json(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))

            if not 0 < size <= 4096:
                return None

            obj = json.loads(self.rfile.read(size))

            return obj if isinstance(obj, dict) else None

        except (ValueError, json.JSONDecodeError):
            return None

    def database_error(self):
        logger.error("Database operation failed")

        return self.respond(
            503,
            {"error": "Database temporarily unavailable"}
        )

    def do_GET(self):
        path = urlparse(self.path).path

        # Liveness: checks whether the application is running.
        if path == "/healthcheck":
            return self.respond(
                200,
                {
                    "status": "healthy",
                    "timestamp": datetime.now(
                        timezone.utc
                    ).isoformat()
                }
            )

        # Readiness: checks whether the database is reachable.
        if path == "/readyz":
            ready = database.check_db()

            return self.respond(
                200 if ready else 503,
                {
                    "status": "ready" if ready else "not ready",
                    "timestamp": datetime.now(
                        timezone.utc
                    ).isoformat()
                }
            )

        # Retrieve tasks from PostgreSQL.
        if path == "/api/tasks":
            try:
                tasks = database.get_tasks()

                return self.respond(200, {"tasks": tasks})

            except psycopg.Error:
                return self.database_error()

        # Serve the existing frontend files.
        files = {
            "/": (
                "index.html",
                "text/html; charset=utf-8"
            ),
            "/static/styles.css": (
                "static/styles.css",
                "text/css; charset=utf-8"
            ),
            "/static/app.js": (
                "static/app.js",
                "application/javascript; charset=utf-8"
            ),
            "/static/images/logo.svg": (
                "static/images/logo.svg",
                "image/svg+xml"
            ),
            "/static/images/empty-state.svg": (
                "static/images/empty-state.svg",
                "image/svg+xml"
            )
        }

        if path not in files:
            return self.respond(404, {"error": "Not found"})

        filename, content_type = files[path]

        return self.send_bytes(
            200,
            (ROOT / filename).read_bytes(),
            content_type
        )

    def do_POST(self):
        if urlparse(self.path).path != "/api/tasks":
            return self.respond(404, {"error": "Not found"})

        obj = self.read_json()
        title = obj.get("title") if obj else None

        if (
            not isinstance(title, str)
            or not title.strip()
            or len(title.strip()) > 120
        ):
            return self.respond(
                400,
                {"error": "Title must contain 1–120 characters"}
            )

        try:
            task = database.create_task(title.strip())

            logger.info("Created task id=%s", task["id"])

            return self.respond(201, task)

        except psycopg.Error:
            return self.database_error()

    def do_PATCH(self):
        path = urlparse(self.path).path

        if not path.startswith("/api/tasks/"):
            return self.respond(404, {"error": "Not found"})

        try:
            task_id = int(path.rsplit("/", 1)[-1])
        except ValueError:
            return self.respond(404, {"error": "Not found"})

        obj = self.read_json()

        if not obj or not isinstance(obj.get("done"), bool):
            return self.respond(
                400,
                {"error": "done must be boolean"}
            )

        try:
            task = database.update_task(task_id, obj["done"])

            if task is None:
                return self.respond(
                    404,
                    {"error": "Task not found"}
                )

            return self.respond(200, task)

        except psycopg.Error:
            return self.database_error()

    def do_DELETE(self):
        path = urlparse(self.path).path

        if not path.startswith("/api/tasks/"):
            return self.respond(404, {"error": "Not found"})

        try:
            task_id = int(path.rsplit("/", 1)[-1])
        except ValueError:
            return self.respond(404, {"error": "Not found"})

        try:
            deleted = database.delete_task(task_id)

            if not deleted:
                return self.respond(
                    404,
                    {"error": "Task not found"}
                )

            logger.info("Deleted task id=%s", task_id)

            return self.respond(200, {"deleted": task_id})

        except psycopg.Error:
            return self.database_error()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))

    database.init_db()

    server = ThreadingHTTPServer(
        ("0.0.0.0", port),
        Handler
    )

    logger.info(
        "DevOps Task Board listening on port %s",
        port
    )

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
