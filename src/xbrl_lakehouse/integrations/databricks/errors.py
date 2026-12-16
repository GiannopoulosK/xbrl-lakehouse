class DatabricksError(Exception):
    """Base class for errors raised by DatabricksClient itself, not the SDK."""


class DatabricksResponseError(DatabricksError):
    """The workspace answered, but not with what the call needs."""


class DatabricksSqlError(DatabricksError):
    """A SQL statement failed, was cancelled or was closed before it finished."""
