"""Known unavailable upstream sources, distinct from application failures."""


import math
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def retry_after_seconds(value, default):
    """Accept delta seconds and HTTP dates; never shorten an upstream pause."""
    if not value:
        return default
    try:
        seconds = float(value)
        if math.isfinite(seconds) and seconds >= 0:
            return seconds
    except ValueError:
        pass
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return max(0, (date - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return default


class SourceDegraded(RuntimeError):
    """Raised only at an upstream request boundary for an identified refusal."""

    def __init__(self, message, *, group=None):
        super().__init__(message)
        self.group = group
