class DatabricksError(Exception):
    """Base class for errors raised by DatabricksClient itself, not the SDK."""


class DatabricksResponseError(DatabricksError):
    """The workspace answered, but not with what the call needs."""
