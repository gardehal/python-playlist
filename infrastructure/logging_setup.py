import logging
import os
from datetime import date
from typing import Optional


def logFileName() -> str:
    """Name of the file log for the current month, e.g. 2026-12.log."""
    return f"{date.today():%Y-%m}.log"


def setupLogging(logLevel: str, logDirPath: Optional[str] = None, invalidLogLevel: Optional[str] = None) -> None:
    handlers = [logging.StreamHandler()]
    if logDirPath:
        os.makedirs(logDirPath, exist_ok=True)
        logFile = os.path.join(logDirPath, logFileName())
        handlers.append(logging.FileHandler(logFile, encoding="utf-8"))

    logging.basicConfig(
        level=logLevel,
        format="%(asctime)s %(levelname)s %(name)s.%(funcName)s - %(message)s",
        handlers=handlers,
        force=True,
    )
    if invalidLogLevel:
        logging.getLogger(__name__).warning("Invalid LOG_LEVEL %r, using INFO.", invalidLogLevel)
