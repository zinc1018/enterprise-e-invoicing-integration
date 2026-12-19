"""Delivery failures require different operator responses."""


class AcknowledgementLost(TimeoutError):
    """The receiver may already have the message. Retry using the same key."""


class ReceiverConflict(ValueError):
    """The same key refers to different content. Investigate before retrying."""
