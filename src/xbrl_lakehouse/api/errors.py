class ApiError(Exception):
    """Base class for errors the API turns into a response."""


class UnknownCompanyError(ApiError):
    """No company in Gold has this ID."""


class UnknownFactError(ApiError):
    """No value in Gold has this ID."""
