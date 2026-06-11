"""
RQ Worker startup script.

Connects to Redis using REDIS_URL from application settings, then starts
an RQ worker that processes jobs from the 'default' queue.

Usage (from the backend/ directory):
    python -m workers.worker

Ensure the virtual environment is activated and Redis is running before
starting the worker. On failure to connect to Redis, RQ will exit with
a clear ConnectionRefusedError — do not suppress it.
"""

import logging
import sys

from redis import Redis
from rq import Worker, Queue

# Import from the backend package root — run from backend/ directory
from config.settings import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("rq.worker")


def main() -> None:
    settings = get_settings()

    logger.info("Connecting to Redis at %s", settings.REDIS_URL)
    try:
        redis_conn = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=5)
        redis_conn.ping()
    except Exception as exc:
        logger.error("Cannot connect to Redis: %s", exc)
        logger.error(
            "Ensure Redis is running: docker start b2b-redis  (or your Redis service)"
        )
        sys.exit(1)

    logger.info("Redis connected. Starting worker on queue: default")
    queues = [Queue("default", connection=redis_conn)]
    worker = Worker(queues, connection=redis_conn)
    
    # Under Windows, starting the scheduler inside the worker process raises multiprocessing pickling errors
    # due to spawn vs fork behavior. We disable scheduler on Windows since we do not use scheduled cron jobs.
    import platform
    is_windows = platform.system() == "Windows"
    worker.work(with_scheduler=not is_windows)


if __name__ == "__main__":
    main()
