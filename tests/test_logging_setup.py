import contextlib
import io
import logging
import os
import shutil
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

from Settings import Settings
from infrastructure.logging_setup import setupLogging


class LogLevelSettingTests(unittest.TestCase):
    def loadLogLevel(self, value):
        env = {"FETCH_LIMIT_SINGLE_SOURCE": "10"}
        if value is not None:
            env["LOG_LEVEL"] = value
        with patch.dict(os.environ, env, clear=False):
            if value is None:
                os.environ.pop("LOG_LEVEL", None)
            return Settings()

    def test_valid_level_is_used_case_insensitively(self):
        settings = self.loadLogLevel("warning")

        self.assertEqual(settings.logLevel, "WARNING")
        self.assertIsNone(settings.invalidLogLevel)

    def test_unset_level_defaults_to_info(self):
        settings = self.loadLogLevel(None)

        self.assertEqual(settings.logLevel, "INFO")
        self.assertIsNone(settings.invalidLogLevel)

    def test_invalid_level_falls_back_to_info_and_keeps_raw_value(self):
        settings = self.loadLogLevel("VERBOSE")

        self.assertEqual(settings.logLevel, "INFO")
        self.assertEqual(settings.invalidLogLevel, "VERBOSE")


class SetupLoggingTests(unittest.TestCase):
    def setUp(self):
        self.logDir = tempfile.mkdtemp()

    def tearDown(self):
        root = logging.getLogger()
        for handler in list(root.handlers):
            handler.close()
            root.removeHandler(handler)
        shutil.rmtree(self.logDir, ignore_errors=True)

    def test_writes_daily_file_and_filters_below_level(self):
        with contextlib.redirect_stderr(io.StringIO()):
            setupLogging("WARNING", self.logDir)

        logging.getLogger("test.logging").info("hidden info line")
        logging.getLogger("test.logging").warning("visible warning line")

        logFile = os.path.join(self.logDir, f"{date.today().isoformat()}.log")
        with open(logFile, encoding="utf-8") as file:
            content = file.read()
        self.assertIn("visible warning line", content)
        self.assertNotIn("hidden info line", content)


if __name__ == "__main__":
    unittest.main()
