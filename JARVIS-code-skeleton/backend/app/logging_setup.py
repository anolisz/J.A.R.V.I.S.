import logging

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging() -> None:
    """Make the application's own loggers (jarvis.*) visible next to uvicorn's.

    uvicorn only configures its own loggers, so without this every INFO message from the
    chat path would be dropped. Idempotent. Conversation text is never logged anywhere.
    """
    logger = logging.getLogger("jarvis")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT, "%H:%M:%S"))
        logger.addHandler(handler)
        logger.propagate = False
