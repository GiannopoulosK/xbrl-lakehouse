import logging
from collections.abc import Iterable


class Logs:
    """Logging for the command-line entry points: one format, INFO by default."""

    FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    # Libraries that log every request at INFO. Shown only with --verbose.
    CHATTY = ("httpx", "py4j")

    @staticmethod
    def configure(*, verbose: bool = False, chatty: Iterable[str] = CHATTY) -> None:
        """Log to stderr at INFO, or DEBUG when verbose. Does nothing to a root
        logger that already has handlers (a notebook, or pytest)."""
        logging.basicConfig(
            level=logging.DEBUG if verbose else logging.INFO, format=Logs.FORMAT
        )
        for name in chatty:
            logging.getLogger(name).setLevel(
                logging.DEBUG if verbose else logging.WARNING
            )
