from .messages import UserError


class NotFound(Exception):
    pass


class Conflict(UserError):
    """The request doesn't fit the current state."""
