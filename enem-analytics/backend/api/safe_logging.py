import logging


def log_failure(
    logger: logging.Logger,
    operation: str,
    exc: Exception,
) -> None:
    logger.exception(
        "%s [%s]",
        operation,
        type(exc).__name__,
        exc_info=False,
    )
