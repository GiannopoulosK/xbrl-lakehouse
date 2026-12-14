class SecError(Exception):
    """Base class for SEC EDGAR errors."""


class SecAccessDeniedError(SecError):
    """HTTP 403. The SEC blocks requests without a valid User-Agent, or over the rate limit."""


class SecNotFoundError(SecError):
    """HTTP 404. For example, a CIK with no XBRL data has no Company Facts file."""


class SecRequestError(SecError):
    """Any other failure once retries are used up: a 5xx, a 429 or a network error."""


class SecResponseError(SecError):
    """The response arrived but is not in the expected shape."""
