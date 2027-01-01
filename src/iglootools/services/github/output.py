"""Word what GitHub's API reports, for the CLI modules to print."""

import math
from datetime import datetime, timedelta, tzinfo


def format_reset(
    reset_at: datetime,
    *,
    now: datetime,
    timezone: tzinfo | None = None,
) -> str:
    """
    Return when a rate limit ends, as `15:02 (in 24 min)`.

    In *timezone*, this computer's by default: the reader compares it with a clock.
    """
    minutes = max(math.ceil((reset_at - now) / timedelta(minutes=1)), 1)
    return f"{reset_at.astimezone(timezone):%H:%M} (in {minutes} min)"
