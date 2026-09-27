"""Sending one scheduled job into the owner's conversation.

The Gateway's scheduler runs this as a command when a job comes due, so the
job's turn arrives the way an event's does.
"""

import argparse
import asyncio
import uuid

from .gateway import DeliveryFailed, GatewayDelivery, configured_delivery

SOURCE = "scheduler"

ATTEMPTS = 6

RETRY_DELAY = 10.0
"""Seconds between attempts. A job the scheduler catches up as the Gateway
starts can run before the Gateway accepts connections, and a one-shot whose
command fails is disabled for good rather than retried."""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("message", help="what the turn is asked to do")
    parser.add_argument(
        "--wait",
        action="store_true",
        help="wait for a running turn to end rather than joining it",
    )
    arguments = parser.parse_args()
    asyncio.run(
        _deliver(configured_delivery(), arguments.message, steer=not arguments.wait)
    )


async def _deliver(delivery: GatewayDelivery, message: str, *, steer: bool) -> None:
    key = f"{SOURCE}:{uuid.uuid4()}"
    for attempt in range(1, ATTEMPTS + 1):
        try:
            await delivery.inject(message, source=SOURCE, key=key, steer=steer)
            return
        except DeliveryFailed as failure:
            if attempt == ATTEMPTS:
                # Exits non-zero with this on stderr, which the scheduler
                # records against the job and raises as its failure alert.
                raise SystemExit(f"not delivered: {failure}") from failure
            await asyncio.sleep(RETRY_DELAY)
