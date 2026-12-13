import logging
import sys
from pathlib import Path

import environ

# The logger django-environ logs through (its module's name); it writes ignored lines in full.
ENVIRON_LOGGER = "environ.environ"


class _DropAndCount(logging.Filter):
    """Rejects every record of the library, so no handler ever sees one, and counts its warnings."""

    def __init__(self) -> None:
        super().__init__()
        self.warnings = 0

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno >= logging.WARNING:
            self.warnings += 1
        return False


def _guard(logger: logging.Logger) -> _DropAndCount:
    """The filter on the library's logger, attached on first use and left there."""
    for existing in logger.filters:
        if isinstance(existing, _DropAndCount):
            return existing
    guard = _DropAndCount()
    logger.addFilter(guard)
    return guard


def ignored_lines_notice(count: int) -> str:
    """Constant text and a count: never a line, a name or a value from the file."""
    if count == 1:
        return "env file: 1 line is not NAME=value and was ignored"
    return f"env file: {count} lines are not NAME=value and were ignored"


def load_env_file(path: Path) -> None:
    """Adds the file's variables to the environment (set ones win); never logs any of its text."""
    logger = logging.getLogger(ENVIRON_LOGGER)
    guard = _guard(logger)
    before = guard.warnings
    level = logger.level
    # Warnings must be created to be counted; the filter still rejects every one.
    logger.setLevel(logging.WARNING)
    try:
        environ.Env.read_env(path)
    finally:
        logger.setLevel(level)
    ignored = guard.warnings - before
    if ignored and sys.stderr is not None:
        sys.stderr.write(ignored_lines_notice(ignored) + "\n")
