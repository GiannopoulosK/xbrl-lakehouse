class SecError(Exception):
    """Base class for SEC EDGAR errors."""


class SecAccessDeniedError(SecError):
    """HTTP 403. The SEC blocks requests without a valid User-Agent, or over the rate limit."""


class SecNotFoundError(SecError):
    """HTTP 404. For example, a CIK with no XBRL data has no Company Facts file."""


class SecRequestError(SecError):
    """Any other failure: a 5xx or a 429 once retries are used up, a network error,
    or a response that could not be read (bad encoding, too many redirects)."""


class SecResponseError(SecError):
    """The response arrived but is not in the expected shape."""
