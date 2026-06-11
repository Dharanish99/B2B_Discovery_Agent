"""
RQ test job.

A minimal job function used to verify that:
  1. Redis is reachable from the backend
  2. The RQ worker is running and processing the default queue
  3. End-to-end job enqueue → process flow works correctly

To trigger: GET /api/v1/health/enqueue-test (requires DEBUG=true)
"""

import logging

logger = logging.getLogger(__name__)


def run_test_job() -> dict:
    """
    A no-op job used for infrastructure validation.

    Prints a confirmation message and returns a status dict.
    The worker terminal should display "test job executed" when this runs.

    Returns:
        dict: {"status": "ok", "message": "test job executed"}
    """
    message = "test job executed"
    print(message)
    logger.info(message)
    return {"status": "ok", "message": message}
