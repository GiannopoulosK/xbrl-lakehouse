class EcbError(Exception):
    """Base class for ECB Data Portal errors. url is the document concerned, when
    known."""

    def __init__(self, *, message: str, url: str | None = None) -> None:
        super().__init__(message)
        self.url = url


class EcbNoDataError(EcbError):
    """The request succeeded but holds no rates: a year that has not started.
    The portal answers such a request with an empty 200 (or a 404)."""


class EcbRequestError(EcbError):
    """Any other failure: a 5xx or a 429 once retries are used up, a 403, or a
    network error."""
