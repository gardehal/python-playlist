import logging
import os
from datetime import date
from typing import Optional


def setupLogging(logLevel: str, logDirPath: Optional[str] = None, invalidLogLevel: Optional[str] = None) -> None:
    handlers = [logging.StreamHandler()]
    if logDirPath:
        os.makedirs(logDirPath, exist_ok=True)
        logFile = os.path.join(logDirPath, f"{date.today().isoformat()}.log")
        handlers.append(logging.FileHandler(logFile, encoding="utf-8"))

    logging.basicConfig(
        level=logLevel,
        format="%(asctime)s %(levelname)s %(name)s.%(funcName)s - %(message)s",
        handlers=handlers,
        force=True,
    )
    if invalidLogLevel:
        logging.getLogger(__name__).warning("Invalid LOG_LEVEL %r, using INFO.", invalidLogLevel)
