class XbrlFilingsError(Exception):
    """Base class for filings.xbrl.org errors. url is the document concerned, when
    known."""

    def __init__(self, *, message: str, url: str | None = None) -> None:
        super().__init__(message)
        self.url = url


class XbrlFilingsNotFoundError(XbrlFilingsError):
    """HTTP 404. A year with no filings has no index file."""


class XbrlFilingsRequestError(XbrlFilingsError):
    """Any other failure: a 5xx or a 429 once retries are used up, a 403, a network
    error, or a response that could not be read."""


class XbrlFilingsResponseError(XbrlFilingsError):
    """The response arrived but is not in the expected shape."""
